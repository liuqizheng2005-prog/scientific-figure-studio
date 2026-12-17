"""Deterministic simulated fixture. Optional directory for browser checks."""
import hashlib
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scientific_figure import inspect_image
from scientific_figure.core import read
from scientific_figure.localize import lane_profile
from gel_coordinates import apply, inverse, rotation_frame

centers=np.arange(160,1130,120)
peaks=[182,236,310,390,476,565,648]


def fixture(tilt=0, soft=False):
    y,x=np.indices((800,1280))
    signal=14.+12*x/1280+10*np.sin(y/240)
    if not soft:
        signal[60:744,60:1220]+=28
    for i,a in enumerate(centers):
        mask=np.exp(-((x-a)/37)**8)
        signal-=mask*20*np.exp(-((y-109)/6)**2)
        bands=peaks if i in (0,8) else [] if i==3 else [285+i*36]
        for row in bands:
            signal+=(14 if i==5 else 137)*mask*np.exp(-((y-row)/7)**2)
        if i==8:
            signal+=70*mask*np.exp(-((y-peaks[0]-6)/8)**2)
    signal+=np.random.default_rng(41).normal(0,2,x.shape)
    im=Image.fromarray(np.clip(signal,0,255).astype('uint8')).convert('RGB')
    im=im.rotate(tilt,Image.Resampling.BICUBIC,expand=False,fillcolor=(12,12,12))
    stream=BytesIO()
    im.save(stream,'PNG')
    return stream.getvalue()


def report(result,truth):
    candidates=result['lanes']
    xs=[a['oriented_x_px'] for a in candidates]
    errors=[]
    for x in truth:
        nearest=min(xs,key=lambda a:abs(a-x),default=-100)
        if abs(nearest-x)<36:
            errors.append(abs(nearest-x))
            xs.remove(nearest)
    mark=[round(a['oriented_x_px']) for a in candidates if a['possible_marker']]
    print('FP',len(xs),'FN',len(truth)-len(errors),'MAE',round(np.mean(errors),2) if errors else None,'M',mark)
    return len(errors),mark


if __name__=='__main__':
    for t in [0,3,5,10]:
        raw=fixture(t)
        sha=hashlib.sha256(raw).hexdigest()
        r=inspect_image(raw)
        angle=r['tilt'] or 0
        print('true',t,'est',angle,'bounds',r['edges'])
        assert abs(t-angle)<=.3
        size,m=rotation_frame((1280,800),angle)
        crop=[20,20,size[0]-20,size[1]-20]
        true=centers+(size[0]-1280)/2-20
        for n in [None,len(centers)]:
            res=inspect_image(raw,angle,crop,True,n)
            hit,markers=report(res,true)
            assert abs(res['tilt'] or 0)<=.3
            if n:
                assert len(res['lanes'])==n==hit
            assert len(markers)==2 and max(abs(np.array(markers)-true[[0,-1]]))<10
        p=[160.5,383.5]
        assert np.allclose(p,apply(inverse(m),apply(m,p)))
        a,meta=read(raw,dict(rotate_clockwise=angle,crop=crop))
        b,_=read(raw,dict(rotate_clockwise=angle))
        assert np.array_equal(a,b[20:-20,20:-20])
        strip,_=read(raw,dict(rotate_clockwise=angle,crop=[125,35,219,701]),roi_only=True)
        assert np.abs(strip.astype(float)-b[35:701,125:219]).max()<=1
        assert hashlib.sha256(raw).hexdigest()==sha
        if len(sys.argv)>1:
            (Path(sys.argv[1])/('tilt%d.png'%t)).write_bytes(raw)
    print('indistinct border')
    report(inspect_image(fixture(soft=True)),centers)
    for cx in (160,1120):
        result=lane_profile(fixture(),dict(rotation=0,crop=[0,0,1280,800],x=cx,width=80,sensitivity=1,distance=22))
        print('ROI',cx,result['positions'])
        assert len(result['positions'])==7

