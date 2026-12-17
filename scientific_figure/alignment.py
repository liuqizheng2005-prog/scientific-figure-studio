"""Independent rigid alignment references. Only reads an analysis copy."""
import numpy as np
from scipy import ndimage as nd
from PIL import Image
from gel_coordinates import inverse
from .core import read
from .localize import plane, tilt
from .marker import measure


def line_fit(points, vertical, tolerance, minimum, span):
    """Median pair slopes, perpendicular outlier rejection and weighted TLS."""
    if len(points)<minimum:
        return None
    data=np.asarray(points,float)
    u,v=data[:,int(vertical)],data[:,int(not vertical)]
    i,j=np.triu_indices(len(data),1)
    pair=abs(u[i]-u[j])>span*.24
    if not pair.any():
        return None
    slope=np.median((v[i]-v[j])[pair]/(u[i]-u[j])[pair])
    if abs(slope)>.29:
        return None
    offset=v-u*slope
    good=abs(offset-np.median(offset))<=tolerance
    if good.sum()<minimum or good.mean()<.55 or np.ptp(u[good])<span:
        return None
    uv=np.c_[u,v][good]
    weights=data[good,2]
    center=np.average(uv,axis=0,weights=weights)
    direction=np.linalg.eigh(((uv-center)*weights[:,None]).T@(uv-center))[1][:,-1]
    slope=direction[1]/direction[0] if abs(direction[0])>1e-8 else 1.
    angle=np.degrees(np.arctan(slope))*(1 if vertical else -1)
    err=float(np.median(abs(uv[:,1]-center[1]-slope*(uv[:,0]-center[0]))))
    if abs(angle)>15 or err>tolerance*.63:
        return None
    ends=np.array([uv[:,0].min(),uv[:,0].max()])
    line=np.c_[ends,center[1]+slope*(ends-center[0])]
    if vertical:
        line=line[:,::-1]
    return dict(angle=round(float(angle),2),lines=[line.tolist()],count=int(good.sum()),
                level='high' if good.sum()>=5 and err<tolerance*.35 and weights.mean()>.5 else 'medium',
                points=data[good,:2].tolist())


def track(p, lane, seed):
    h,w=p.shape
    x=float(lane['x'])
    width=np.clip(float(lane['width']),4,w*.35)
    center=lane.get('y',h/2)
    ticks=[t for t in lane['ticks'] if 0<=t['y']<h]
    if len(ticks)<4:
        a,b=max(0,int(x-width*.34)),min(w,int(x+width*.34)+1)
        if b<=a:
            return None
        ticks=measure(p[:,a:b],width,max(4,width*.18,h*.006))[0]
    points=[]
    for tick in ticks[:150]:
        y=tick['y']
        # The prior only sets the search window. Every X below is measured.
        cx=tick.get('x',x+(y-center)*np.tan(np.radians(seed)))
        lo,hi=max(0,int(cx-.78*width)),min(w,int(cx+.78*width)+1)
        if hi-lo<width*.8:
            continue
        def row(at):
            r=max(1,int(width*.034))
            return np.mean(p[max(0,int(at)-r):min(h,int(at)+r+1),lo:hi],axis=0)
        profile=row(y)
        baseline=np.percentile(profile,12)
        response=nd.gaussian_filter1d(profile-baseline,max(1,width*.035))
        maximum=np.percentile(response,94)
        if maximum<5:
            continue
        regions,n=nd.label(response>maximum*.36)
        candidates=[]
        for a, in nd.find_objects(regions):
            size=a.stop-a.start
            if size<.18*width or size>1.28*width or a.start==0 or a.stop==hi-lo:
                continue
            mid=np.average(np.arange(a.start,a.stop)+lo+.5,weights=response[a])
            if abs(mid-cx)<.53*width:
                candidates.append((abs(mid-cx),mid,a))
        if not candidates:
            continue
        _,mid,a=min(candidates)
        weight=1. if tick.get('verified') or tick.get('bp') else .72
        if tick.get('confidence')=='low' or tick.get('flags') or np.mean(profile[a]>=252)>.18:
            weight*=.28
        # Reject a vertical stripe without a distinct local band.
        neighbours=[row(y+s*width*.26)[a].mean() for s in (-1,1) if 0<=y+s*width*.26<h]
        if not neighbours or profile[a].mean()-min(neighbours)<max(2,maximum*.06):
            weight*=.25
        points.append([mid,y,weight])
    result=line_fit(points,True,max(1.7,width*.10),4,h*.12)
    if result:
        result['manual']=bool(not lane.get('pendingMarker') and any(t.get('verified') or t.get('bp') for t in ticks))
    return result


def outline(p, valid):
    fits=[]
    for vertical in [False,True]:
        z=p.T if vertical else p
        grad=np.abs(nd.gaussian_filter1d(z,1.6,axis=0,order=1))
        grad[~(valid.T if vertical else valid)]=0
        h,w=z.shape
        for sign in [1,-1]:
            points=[]
            for x in np.linspace(.15*w,.85*w,48,dtype=int):
                col=grad[::sign,x][:max(2,int(h*.24))]
                y=int(col.argmax())
                if col[y]>2.5:
                    xy=[x+.5,(y+.5 if sign==1 else h-y-.5)]
                    points.append((xy[::-1] if vertical else xy)+[1])
            fit=line_fit(points,vertical,max(2.5,h*.007),22,w*.38)
            if fit:
                fits.append(fit)
    return fits


def well_row(p,valid,seed):
    # Search for a repeated row of dark wells, never level sample bands.
    h,w=p.shape
    dark=nd.gaussian_filter(p,(max(3,h*.014),2))-nd.gaussian_filter(p,1)
    dark[~valid]=0
    x=np.arange(w)
    best=None
    for angle in np.arange(seed-1,seed+1.01,.25):
        delta=(x-w/2)*np.tan(np.radians(angle))
        ys=np.arange(int(h*.045),int(h*.28))[:,None]-delta
        rows=nd.map_coordinates(dark,[ys,np.broadcast_to(x,ys.shape)],order=1)
        strength=np.maximum(rows,0).mean(axis=1)
        maxima=np.flatnonzero((strength==nd.maximum_filter1d(strength,11)) & (strength>1))
        for i in maxima[np.argsort(strength[maxima])[-10:]]:
            mask=rows[i]>max(4,np.percentile(rows[i],95)*.55)
            pts=[]
            for a, in nd.find_objects(nd.label(mask)[0]):
                if not w*.012<a.stop-a.start<w*.14:
                    continue
                xx=(a.start+a.stop)//2
                yy=round(ys[i,xx])
                if yy<4 or yy>=h-4:
                    continue
                vec=dark[yy-4:yy+5,xx]
                pts.append([xx+.5,yy-3.5+np.average(np.arange(9),weights=np.maximum(.01,vec)),1])
            if len(pts)<4:
                continue
            gaps=np.diff(np.asarray(pts)[:,0])
            if np.std(gaps)>.22*np.mean(gaps):
                continue
            fit=line_fit(pts,False,3,4,w*.28)
            if fit and (not best or fit['count']>best['count']):
                best=fit
    return best


def combine(fits):
    if not fits:
        return None
    angles=[f['angle'] for f in fits]
    return dict(angle=round(float(np.median(angles)),2),lines=sum((f['lines'] for f in fits),[]),
                count=sum(f['count'] for f in fits),level='low' if np.ptp(angles)>1.4 else
                'high' if any(f['level']=='high' for f in fits) else 'medium')


def references(raw, rotation, crop, lanes):
    arr,meta=read(raw,dict(rotate_clockwise=rotation,crop=crop))
    h,w=arr.shape[:2]
    scale=min(1.,900/max(h,w))
    rgb=np.asarray(Image.fromarray(arr[:,:,:3]).resize((round(w*scale),round(h*scale)),Image.Resampling.BOX),float)
    p=plane(rgb)
    y,x=np.indices(p.shape)
    a,b,c,d,e,f=inverse(meta['rotation_matrix'])
    x,y=(x+.5)/scale+crop[0],(y+.5)/scale+crop[1]
    sw,sh=meta['source_size_px']
    u,v=a*x+b*y+c,d*x+e*y+f
    pad=5/scale
    valid=(u>pad)&(u<sw-pad)&(v>pad)&(v<sh-pad)
    seed,score=tilt(p,valid)
    fits=outline(p,valid)
    wells=well_row(p,valid,seed or 0)
    for result in fits+([wells] if wells else []):
        result['lines']=(np.asarray(result['lines'])/scale).tolist()
        result.pop('points',None)
    tracks=[]
    for lane in lanes[:12]:
        cx=lane['x']-crop[0]
        if not 0<=cx<w:
            continue
        width=lane['width']
        start=max(0,int(cx-width-h*.28))
        stop=min(w,int(cx+width+h*.28)+1)
        local=dict(lane,x=cx-start,y=lane.get('y',(crop[1]+crop[3])/2)-crop[1])
        local['ticks']=[dict(t,y=t['y']-crop[1],**({'x':t['x']-crop[0]-start} if 'x' in t else {})) for t in lane['ticks']]
        fit=track(plane(arr[:,start:stop,:3].astype(float)),local,seed or 0)
        if fit:
            for pt in fit['lines'][0]+fit['points']:
                pt[0]+=start
            fit['id']=lane['id']
            tracks.append(fit)
    tracks.sort(key=lambda t:(t['manual'],t['level']=='high',t['count']),reverse=True)
    options={'edge':combine(fits),'wells':wells,'marker':tracks[0] if tracks else None,
             'dual':combine(tracks) if len(tracks)>=2 else None}
    if seed is not None:
        options['global']=dict(angle=seed,level='medium' if score>1.4 else 'low',lines=[],count=0)
    usable=[key for key in ('dual' if len(tracks)>1 else 'marker','wells','edge','global')
            if options.get(key) and options[key]['level']!='low']
    auto=combine([options[k] for k in usable])
    conflict=any(f and f['level']=='low' for f in [options['dual'],options['edge'],auto])
    if auto:
        if conflict:
            auto['level']='low'
        elif tracks and tracks[0]['manual']:
            auto['angle']=options[usable[0]]['angle']
        auto['sources']=usable
    options['auto']=auto
    return dict(options=options,conflict=conflict,tracks=tracks)
