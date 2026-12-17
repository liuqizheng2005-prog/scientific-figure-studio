"""Loopback only. The browser retains the source. No uploaded files are served."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from threading import BoundedSemaphore, Timer
from urllib.parse import urlsplit, parse_qs
import webbrowser
import time

started = time.perf_counter()
from scientific_figure.core import ROOT, THEMES, inspect_image, export, VERSION

gate = BoundedSemaphore(2)
FILES = {'/':ROOT/'web/index.html', '/simulated.png':ROOT/'examples/simulated.png',
         '/example.json':ROOT/'examples/example.json'}
FILES.update({'/'+p.name:p for p in (ROOT/'web').iterdir() if p.suffix in ('.js','.css','.svg')})


class Local(BaseHTTPRequestHandler):
    def send(self, data, mime='application/json', code=200):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        host='127.0.0.1:'+str(self.server.server_port)
        return self.headers.get('Host')==host and self.headers.get('Origin','http://'+host)=='http://'+host

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path=urlsplit(self.path).path
        if path=='/settings':
            return self.send(dict(styles=THEMES,version=VERSION))
        f=FILES.get(path)
        if not f or not f.is_file():
            return self.send_error(404)
        self.send(f.read_bytes(),'text/javascript' if f.suffix=='.js' else mimetypes.guess_type(f.name)[0])

    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Studio')!='1':
            return self.send_error(403)
        start=time.perf_counter()
        path=urlsplit(self.path)
        q=parse_qs(path.query)
        with gate:
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=60*1024**2:
                    raise ValueError('文件大小超出范围')
                raw=self.rfile.read(n)
                if path.path=='/inspect':
                    result=inspect_image(raw,float(q.get('r',['0'])[0]),json.loads(q.get('crop',['null'])[0]),q.get('detect')!=['0'],int(q.get('count',[0])[0]),json.loads(q.get('spec',['null'])[0]))
                    result['ms']=round(1000*(time.perf_counter()-start))
                    return self.send(result)
                if path.path=='/alignment':
                    from base64 import b64decode
                    from scientific_figure.alignment import references
                    job=json.loads(raw)
                    return self.send(references(b64decode(job['original'],validate=True),
                                                job['rotation'],job['crop'],job['lanes']))
                if path.path=='/lane':
                    from scientific_figure.localize import lane_profile
                    return self.send(lane_profile(raw, json.loads(q['options'][0])))
                if path.path=='/export':
                    fmt=q['format'][0]
                    data=export(json.loads(raw),fmt)
                    return self.send(data,{'svg':'image/svg+xml','pdf':'application/pdf','png':'image/png'}[fmt])
                self.send_error(404)
            except (ConnectionError,BrokenPipeError):
                pass
            except Exception as exc:
                self.send({'error':str(exc)[:200] or '无法读取图像或项目，请确认格式'},code=400)

    def log_message(self,*args):
        pass


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--no-browser',action='store_true')
    args=ap.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Local) as server:
        url=f'http://127.0.0.1:{server.server_port}/'
        print(f'Scientific Figure Studio  {url}  ({time.perf_counter()-started:.2f}s)  Ctrl+C to stop',flush=True)
        if not args.no_browser:
            Timer(.25,webbrowser.open,args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
