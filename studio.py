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


# Map core diagnostics at the HTTP boundary. The CLI and detectors stay unchanged.
CODES = {
    '文件大小超出范围': 'file_size',
    '图片请小于 40 MB': 'image_size',
    '请选择单帧图像，16 px 以上、3200 万像素以内': 'image_shape',
    '原图 SHA-256 校验失败': 'hash_mismatch',
    '请检查尺寸和标注坐标': 'bad_dimensions',
    '颜色无效': 'bad_color',
    '不支持的格式或版本': 'bad_format',
    '请先复核泳道和 Marker 候选': 'review_required',
    '仅支持整图旋转与矩形裁剪': 'bad_transform',
    '图像长宽比例或边界无效': 'bad_aspect',
    '画布过大，请选择较低 dpi 或裁剪图像': 'oversize',
    '请检查项目数据': 'bad_project',
    '模拟图必须保留标识': 'simulation_required',
    '缺少模拟标识': 'simulation_missing',
    '字体不受支持': 'bad_font',
    '未知图层': 'bad_layer',
    '请使用短标签': 'bad_label',
    '对象字体不受支持': 'bad_face',
    '无效引导线': 'bad_guide',
    '线型不受支持': 'bad_line',
    '检测区域超出画面或过短': 'bad_roi',
    '峰数过多，请增大峰间距或降低灵敏度': 'many_peaks',
    '泳道数请填 1–120': 'bad_count',
    '请核对 Marker 规格': 'bad_ladder',
    '局部对比不足': 'contrast',
    '峰宽异常': 'width_outlier',
    '横向支持不足或单侧边缘': 'edge_signal',
    '两侧回落不足': 'shoulder',
    '宽峰 · 注意融合': 'wide_peak',
    '可能饱和': 'saturation',
    '平顶': 'flat_top',
    '重复尺度': 'duplicate_scale',
    '小于最小间距': 'near_peak',
    '谷底不清晰': 'shallow_dip',
    '可能融合': 'merged',
}


def peak_codes(result):
    for key in ('peaks', 'filtered'):
        for peak in result.get(key, []):
            peak['reason'] = CODES.get(peak['reason'], peak['reason'])
            peak['flags'] = [CODES.get(flag, flag) for flag in peak['flags']]
    return result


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
                    return self.send(peak_codes(lane_profile(raw, json.loads(q['options'][0]))))
                if path.path=='/export':
                    fmt=q['format'][0]
                    data=export(json.loads(raw),fmt)
                    return self.send(data,{'svg':'image/svg+xml','pdf':'application/pdf','png':'image/png'}[fmt])
                self.send_error(404)
            except (ConnectionError,BrokenPipeError):
                pass
            except Exception as exc:
                fallback = 'invalid_image' if path.path == '/inspect' else 'request_failed'
                code = CODES.get(str(exc), fallback)
                self.send({'code': code, 'error': str(exc)[:200]}, code=400)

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
