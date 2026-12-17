"""Synthetic tilt tests, optional external photo and project in a private folder."""
import io
import json
import sys
from pathlib import Path
from PIL import Image
import numpy as np
from geometry import fixture, peaks
from scientific_figure.alignment import references


def sample(angle, single=False, soft=False, no_wells=False, quarter=False):
    im=Image.open(io.BytesIO(fixture(0,soft)))
    a=np.array(im)
    if no_wells:
        a[80:135]=a[78]
    if single:
        a[:,1060:1180]=a[:,1040:1041]
    a[170:195,110:210]=255
    im=Image.fromarray(a).rotate(angle,Image.Resampling.BICUBIC)
    if quarter:
        im=im.transpose(Image.Transpose.ROTATE_90)
    stream=io.BytesIO()
    im.save(stream,'PNG')
    lanes=[]
    for cx in ([160] if single else [160,1120]):
        c,s=np.cos(np.radians(angle)),np.sin(np.radians(angle))
        ys=[400-(cx-640)*s+(y-400)*c for y in peaks]
        lanes.append(dict(x=640+(cx-640)/c,id=str(cx),width=80,
                          ticks=[dict(y=y,verified=True) for y in ys]))
    return references(stream.getvalue(),90 if quarter else 0,[0,0,1280,800],lanes)


def report(label,result):
    print(label,{k:(v['angle'],v['level']) for k,v in result['options'].items() if v},
          'conflict' if result['conflict'] else '')


if __name__=='__main__':
    for n in [-10,-5,-3,-1,0,1,3,5,10]:
        r=sample(n)
        report(n,r)
        assert not r['conflict'] and len(r['tracks'])==2
        for key in ['dual','marker','auto']:
            assert abs(r['options'][key]['angle']-n)<.35, (key,n,r)
        if n:
            assert all(np.ptp(np.asarray(t['points'])[:,0])>1 for t in r['tracks'])
    for k in ['quarter','single','soft','no_wells']:
        r=sample(5,**{k:True})
        report(k,r)
        assert abs(r['options']['auto']['angle']-5)<.35
        if k=='single':
            assert r['options']['dual'] is None
        if k in ['soft','no_wells']:
            assert not r['options']['edge' if k=='soft' else 'wells']
    if len(sys.argv)>1:
        folder=Path(sys.argv[1])
        d=json.loads((folder/'private.json').read_text())['editor']
        r=references((folder/'trial.jpg').read_bytes(),d['rotation'],d['crop'],
                     [l for l in d['lanes'] if l['role']=='ladder'])
        report('photo',r)
        print('Reference inliers:',[t['count'] for t in r['tracks']])
