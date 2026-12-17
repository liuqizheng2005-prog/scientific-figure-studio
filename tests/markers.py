"""Run python tests/markers.py [external-directory]. No images are written."""
import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scientific_figure.localize import read, plane, profile, peak_profile, lane_profile
from scientific_figure.marker import measure


def synthetic(seed):
    y,x=np.indices((1420,69))
    rng=np.random.default_rng(seed)
    bg=30+12*np.sin(y/360)+x*.12+np.where(y<225,3*np.sin(y/10),0)
    p=bg+rng.normal(0,2.7,x.shape)
    p+=np.where(x<9,65*np.exp(-((y-140)/7)**2),0)
    # sharp, weak, broad, plateau, clipped, unresolved pair, strong, weak
    truth=[260,360,530,745,888,1038,1160,1300]
    for row,sigma,level in zip(truth,[4,6,40,34,16,15,6,17],[80,12,48,54,275,49,192,10]):
        p+=level*np.exp(-((y-row)/sigma)**(10 if row==745 else 2))
    p+=38*np.exp(-((y-1049)/12)**2)
    return np.clip(p,0,255),truth


def compare(p,truth,width,dist,tolerance):
    # The retained coarse profile() is the unchanged 0.1.1 detector.
    sigma=max(.9,len(p)/800,min(6,width*.039))
    bg=max(5,5*sigma,min(50,width*.26))
    for name,s in [('old-1',1),('old-3',3),('Balanced',0)]:
        def detect():
            if s:
                return profile(p,width,s,dist)[1]+.5
            return np.array([a['y'] for a in measure(p,width,dist,saturated=p>=254)[0]])
        candidates=detect()
        times=[]
        for _ in range(7):
            start=time.perf_counter()
            detect()
            times.append((time.perf_counter()-start)*1000)
        unmatched=list(candidates)
        errors=[]
        misses=[]
        for row in truth:
            q=min(unmatched,key=lambda v:abs(v-row),default=-999)
            if abs(q-row)<=tolerance:
                errors.append(abs(q-row))
                unmatched.remove(q)
            else:
                misses.append(row)
        print(name,'TP/FN/FP',len(errors),len(misses),len(unmatched),'MAE',round(np.mean(errors),2),
              'ms',round(np.median(times),2),'miss',misses,'extra',np.round(unmatched,1).tolist())
        if s:
            _,_,first,pr=peak_profile(p.mean(axis=1),sigma,bg,s,dist)
            above=first[pr['prominences']>=max(6,len(p)/310)/s]
            print('  lost after shoulder test',np.setdiff1d(above,candidates-.5).tolist())
        else:
            print('  positions',candidates.tolist())
    return candidates


if __name__=='__main__':
    p,truth=synthetic(11)
    peaks=compare(p,truth,100,20,16)
    assert all(np.min(abs(peaks-y))<16 for y in truth) and len(peaks)==len(truth)
    if len(sys.argv)>1:
        import json
        folder=Path(sys.argv[1])
        case=json.loads((folder/'marker-case.json').read_text(encoding='utf-8'))
        raw=(folder/'trial.jpg').read_bytes()
        args=case['options']
        arr,_=read(raw,dict(rotate_clockwise=args['rotation'],crop=case['strip']))
        measured=compare(plane(arr.astype(float)),case['reference'],args['width'],
                         args['distance'],case['tolerance'])
        assert np.allclose(measured,lane_profile(raw,args)['positions'])
        x1,y1,x2,y2=args['roi']=case['region']
        study=lane_profile(raw,args)
        assert all(y1<=v<y2 for v in study['positions']+study['ys'])
        left=case['strip'][0]
        region=arr[y1:y2,x1-left:x2-left,:3]
        assert np.allclose(study['curves']['raw'],region.mean(axis=(1,2)),atol=.001)
        print('restricted',study['positions'])
