"""Read-only Studio analysis. All filtering is confined to measurement arrays."""
import base64
from io import BytesIO
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.signal import find_peaks, peak_widths

from gel_preview import analysis_plane, detect, peak_profile, components, edge_proposal
from .core import read, number
from .marker import measure


def plane(rgb):
    # Suppress chromatic background on yellow-green fluorescence photographs.
    p = analysis_plane(rgb)
    if np.median(rgb[::8, ::8, 1]) > 95:
        p = .7*p + .55*(rgb[:, :, 1]-rgb[:, :, 2])
    return p


def tilt(plane,valid=None):
    """Vote for long straight edges in each of two perpendicular directions."""
    sm = ndi.gaussian_filter(plane, 1.2)
    yy, xx = np.gradient(sm)
    slopes = np.arange(-15, 15.01, .2)
    scores = []
    for a, b in ((yy, xx), (xx, -yy)):
        choose = (abs(a) > max(1.2, np.percentile(abs(a), 96))) & (abs(b)<abs(a)*.6)
        if valid is not None:
            choose &= valid
        y, x = np.nonzero(choose)
        if len(x)<120:
            continue
        weights = np.clip(abs(a[choose]), 0, 24)
        if a is xx:
            x, y = -y, x
        x, y = x-x.mean(), y-y.mean()
        scale = sum(sm.shape)
        def power(deg):
            v=y+x*np.tan(np.radians(deg))
            h=np.bincount((v+scale).astype(int),weights=weights,minlength=2*scale)
            high=ndi.gaussian_filter1d(h,1.1)-ndi.gaussian_filter1d(h,6)
            return np.sum(high**2)
        score=ndi.gaussian_filter1d([power(v) for v in slopes],1.2)
        scores.append(score/(np.mean(score)+1e-6))
    if not scores:
        return None, 0.
    s=np.mean(scores,axis=0)
    i=int(s.argmax())
    confidence=float(s[i]/max(.0001,np.median(s)))
    if confidence<1.17 or i in (0,len(s)-1):
        return None, round(confidence,2)
    near=s[i-1:i+2]
    delta=.5*(near[0]-near[2])/min(-1e-8,near[0]-2*near[1]+near[2])
    return round(float(slopes[i]+delta*.2),1),round(confidence,2)


def boundaries(rgb, plane, boxes):
    """Keep individual edge votes, supplement with the main color component."""
    h,w=plane.shape
    edge=edge_proposal(rgb,boxes)
    border=np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]])
    dist=np.linalg.norm(rgb-np.median(border,axis=0),axis=2)
    labels,n=ndi.label(ndi.binary_closing(dist>max(18,np.percentile(dist,75)*.48),iterations=3))
    if n:
        sizes=np.bincount(labels.ravel())[1:]
        if sizes.max()>.12*w*h:
            sy,sx=ndi.find_objects(labels)[int(sizes.argmax())]
            for i,val in enumerate([sx.start,sy.start,sx.stop,sy.stop]):
                if .025 < val/(w,h)[i%2] < .975:
                    if edge[i] is None or (i<2 and val<edge[i]) or (i>=2 and val>edge[i]):
                        edge[i]=val
    # A proposal must extend beyond detected signal and the putative wells.
    if boxes:
        for i in range(4):
            if edge[i] is not None:
                op=min if i<2 else max
                edge[i]=op(edge[i],op(b[i] for b in boxes))
    return edge


def profile(p, width, sensitivity=1., distance=None):
    sigma=max(.9,len(p)/800,min(6,width*.039))
    bg=max(5,5*sigma,min(50,width*.26))
    signal=np.mean(p,axis=1)
    smooth, local, peaks, props=peak_profile(signal,sigma,bg,sensitivity,
                                              distance or max(4,round(width*.18),round(len(p)*.006)))
    widths=peak_widths(local,peaks,rel_height=.5)[0] if len(peaks) else []
    prom=props['prominences']
    keep=prom>=max(6,len(p)/310)/sensitivity
    # A step at a gel boundary lacks a falling shoulder on one side.
    radius=max(3,round(width*.32))
    before=np.maximum(0,peaks-radius)
    after=np.minimum(len(smooth)-1,peaks+radius)
    lows=ndi.minimum_filter1d(smooth,max(3,radius))
    keep &= smooth[peaks]-np.maximum(lows[(before+peaks)//2],lows[(after+peaks)//2]) > np.maximum(3/sensitivity,prom*.23)
    return smooth, peaks[keep], np.asarray(widths)[keep], prom[keep]


def lane_profile(raw, options):
    """Only the requested strip is measured. No global candidate search."""
    x0,y0,x1,y1=options['crop']
    x=number(options['x'],x0,x1)
    width=number(options['width'],1,x1-x0)
    half=width*.34
    box=options.get('roi') or [max(x0,int(x-half)),y0,min(x1,int(x+half)+1),y1]
    a,b,c,d=box
    if not all(type(i)==int for i in box) or not (x0<=a<c<=x1 and y0<=b<d<=y1 and d-b>=8):
        raise ValueError('检测区域超出画面或过短')
    start=max(x0,min(a,int(x-width*1.6)))
    end=min(x1,max(c,int(np.ceil(x+width*1.6))))
    # The larger strip provides context for the visual handles only.
    pixels,_=read(raw,dict(crop=[start,y0,end,y1],rotate_clockwise=options['rotation']),roi_only=True)
    roi=pixels[b-y0:d-y0,a-start:c-start,:3]
    effective_width=width if (a,c)==(max(x0,int(x-half)),min(x1,int(x+half)+1)) else (c-a)/.68
    peaks,filtered,curves,sigma=measure(plane(roi.astype(float)),effective_width,
          number(options['distance'],1,10000),number(options['sensitivity'],.2,5),
          options.get('mode','balanced'),number(options.get('smoothing',0),0,40),roi.max(axis=2)>=254)
    # Unfiltered mean of native RGB samples, separate from the analysis channel.
    curves['raw']=roi.mean(axis=(1,2))
    if len(peaks)>150:
        raise ValueError('峰数过多，请增大峰间距或降低灵敏度')
    for p in peaks+filtered:
        p['y']=round(p['y']+b,2)
    pad=max(4,round(width*.55))
    reliable=[p for p in peaks if p['confidence']=='high']
    suggested=[a,max(b,int(reliable[0]['y'])-pad),c,min(d,int(reliable[-1]['y'])+pad)] if len(reliable)>=3 else box
    im=Image.fromarray(pixels)
    im.thumbnail((600,2600))
    buf=BytesIO()
    im.save(buf,'PNG',compress_level=1)
    # Include each actual peak and its native sample coordinate when downsampling.
    idx=np.unique(np.r_[np.linspace(0,d-b-1,min(2400,d-b)).astype(int),
                      np.array([int(p['y']-b) for p in peaks+filtered],dtype=int)])
    return dict(positions=[p['y'] for p in peaks], peaks=peaks,filtered=filtered,
                broad=[p['width']>width*.45 for p in peaks],sigma=sigma,
                curves={k:v[idx].round(3).tolist() for k,v in curves.items()},
                ys=(idx+b+.5).tolist(),roi=box,suggested=suggested,bounds=[start,y0,end,y1],
                preview='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode())


def spaced(candidates,n,w):
    """Score grids against observed centers; no inference of lane identity."""
    if n==1:
        return [max(candidates,key=lambda c:c[2])[0] if candidates else w/2]
    xs=np.array([c[0] for c in candidates])
    best=(-1,None)
    strong=sorted(candidates,key=lambda c:-c[2])[:36]
    weights=np.array([c[2] for c in candidates])
    for a in strong:
        for b in strong:
            step=(b[0]-a[0])/(n-1)
            if step<w/n*.26:
                continue
            delta=(xs-a[0])/step
            match=(np.abs(delta-delta.round())<.23)&(delta>=-.2)&(delta<=n-.8)
            score=len(set(delta[match].round()))+.14*weights[match].sum()
            if score>best[0]:
                best=(score,np.linspace(a[0],b[0],n))
    grid=best[1] if best[1] is not None else (np.arange(n)+.5)*w/n
    return grid.tolist()


def analyse_gel(pixels,count=None,spec=None,meta=None):
    h,w=pixels.shape[:2]
    if count and not 1<=count<=120:
        raise ValueError('泳道数请填 1–120')
    if spec and (len(spec)>150 or any(type(n)!=int or n<1 for n in spec) or
                 any(a<=b for a,b in zip(spec,spec[1:]))):
        raise ValueError('请核对 Marker 规格')
    _,orientation,_,_,_,coarse,_,flags=detect(pixels,0,filter_edges=False)
    ratio=min(1.,1100/max(w,h))
    sub=Image.fromarray(pixels[:,:,:3]).resize((max(2,round(w*ratio)),max(2,round(h*ratio))),Image.Resampling.BOX)
    rgb=np.asarray(sub,dtype=float)
    p=plane(rgb)
    H,W=p.shape
    rx,ry=w/W,h/H
    valid=None
    if meta and meta['rotate_clockwise']%90:
        # Exclude padded corners analytically, without changing any measurement pixels.
        from gel_coordinates import inverse
        a,b,c,d,e,f=inverse(meta['rotation_matrix'])
        x0,y0=meta['crop_px'][:2]
        sw,sh=meta['source_size_px']
        yy,xx=np.ogrid[:H,:W]
        xx,yy=x0+(xx+.5)*rx,y0+(yy+.5)*ry
        u,v=a*xx+b*yy+c,d*xx+e*yy+f
        pad=6*max(rx,ry)
        valid=(u>pad)&(u<sw-pad)&(v>pad)&(v<sh-pad)
    angle,confidence=tilt(p,valid)
    boxes=components(p)
    edges=boundaries(rgb,p,boxes)
    local=p-ndi.gaussian_filter(p,(10,7))
    proj=ndi.gaussian_filter1d(np.maximum(0,local).max(axis=0),2)
    widths=[b[2]-b[0] for b in boxes if b[2]-b[0]>8]
    typical=np.median(widths) if widths else W/18
    typical=float(np.clip(typical,W/100,W/6))
    # Faint dark wells can support a lane even in the absence of an amplicon.
    upper=local[:max(2,int(.25*H))]
    upper=upper-np.median(upper,axis=1,keepdims=True)
    wells=ndi.gaussian_filter1d(np.maximum(0,-upper.min(axis=0)),max(1,typical*.12))
    well_x=find_peaks(wells,prominence=max(4,np.percentile(wells,95)*.38),
                      distance=max(3,typical*.85))[0]
    px=find_peaks(proj,prominence=max(6,np.percentile(proj,92)*.12),
                  distance=max(4,typical*.84))[0]
    # Aligned dark wells form a row. Require repeated horizontal support.
    row=ndi.gaussian_filter1d(-local[:len(upper)],max(1,typical*.16),axis=1)
    centers=[]
    for idx in np.argsort(np.std(row,axis=1))[::-1]:
        found=find_peaks(row[idx],height=4,prominence=5,distance=max(3,typical*.85))[0]
        if len(found)>=4 and len(found)>len(centers) and np.std(np.diff(found))<.18*np.mean(np.diff(found)):
            centers=found
            well_y=idx
    if len(centers):
        well_x=centers
        if edges[1] is not None:
            edges[1]=min(edges[1],max(0,int(well_y-typical*.3)))
    base=[]
    for lane in coarse:
        a,b=lane['oriented_span_px']
        if (b-a)/rx < max(3,.55*typical):
            continue
        base.append((lane['oriented_x_px']/rx,(b-a)/rx,2+min(6,len(lane['bands']))))
    for x in px:
        if not any(abs(a-x)<.73*max(b,typical) for a,b,_ in base):
            base.append((float(x),typical,1))
    # Require support from repeated spacing for dark wells in automatic mode.
    if len(well_x)>=3:
        pitch=float(np.median(np.diff(well_x)))
        for x in well_x:
            if not any(abs(a-x)<.6*max(b,typical) for a,b,_ in base):
                if count or (len(well_x)>=4 and np.sum(abs(abs(well_x-x)-pitch)<.2*pitch)>=1):
                    base.append((float(x),typical,.6))
    accepted=[]
    for a in sorted(base,key=lambda a:-a[2]):
        if not any(abs(a[0]-b[0])<max(typical*.85,.7*max(a[1],b[1])) for b in accepted):
            accepted.append(a)
    base=sorted(accepted[:120])
    markers=[]
    grid=spaced(base,count,W) if count else [b[0] for b in base]
    span=np.median(np.diff(grid)) if len(grid)>1 else W
    # Use the observed slope to center a slanted lane at mid-height.
    # This adjusts annotation candidates only. No distortion of the gel.
    slope=np.tan(np.radians(angle or 0))
    centers_xy=np.array([((a+c)/2,(b+d)/2) for a,b,c,d in boxes]).reshape(-1,2)
    for expected in grid:
        nearest=min(base,key=lambda b:abs(b[0]-expected),default=(expected,typical,0))
        if abs(nearest[0]-expected)>.23*span:
            nearest=(expected,typical,0)
        cx,width,weight=nearest
        width=max(3,min(width,span*.85))
        # Sub-pixel refinement by local horizontal signal centroid.
        a,b=max(0,int(cx-width*.62)),min(W,int(cx+width*.62+1))
        weights=np.maximum(0,proj[a:b]-np.percentile(proj,18))
        if weight>=1 and weights.sum()>10:
            offset=np.average(np.arange(a,b)+.5,weights=weights)-cx
            cx+=np.clip(offset,-.16*width,.16*width)
        if .8<abs(angle or 0)<12 and weight>1 and len(centers_xy):
            points=centers_xy[np.abs(centers_xy[:,0]-cx)<.45*width]
            if len(points):
                mid=np.median(points[:,0]-(points[:,1]-H/2)*slope)
                cx+=np.clip(mid-cx,-.18*width,.18*width)
        x=float(cx*rx)
        ww=float(width*rx)
        lo,hi=max(0,int(x-ww*.33)),min(w,round(x+ww*.33)+1)
        # Native y resolution; bound the per-row sample count on large phone photos.
        roi=pixels[:,lo:hi:max(1,(hi-lo)//48),:3].astype(float)
        v=plane(roi)
        smooth,peaks,ws,prom=profile(v,ww)
        bands=[dict(oriented_y_px=float(q+.5),flags=['broad'] if width0>.58*ww else [])
               for q,width0 in zip(peaks,ws)]
        if len(peaks)<1 and not count and weight<.9 and len(centers)<4:
            continue
        lane=dict(id='L'+str(len(markers)+1),oriented_x_px=round(x,2),
                  oriented_span_px=[round(x-ww/2,2),round(x+ww/2,2)],bands=bands,
                  confidence='low' if len(peaks)<2 or weight<1 else 'candidate',
                  possible_marker=False)
        # Score compact sequences, ignoring isolated highlights and gel edges.
        left=max(0,int(cx-max(typical,width)*1.6))
        right=min(W,int(cx+max(typical,width)*1.6)+1)
        background=np.percentile(p[:,left:right],25,axis=1)
        excess=smooth[peaks]-background[np.minimum(H-1,(peaks/ry).astype(int))]
        strong=(prom>max(8,.15*max(prom,default=0))) & (np.array(ws)<ww*.94) & (excess>max(12,.21*max(excess,default=0)))
        lane['support']=int(sum(strong))
        peaks,ws,prom=peaks[strong],ws[strong],prom[strong]
        if len(peaks)>=5:
            seq=max(np.split(np.arange(len(peaks)),np.where(np.diff(peaks)>.15*h)[0]+1),key=len)
            peaks,ws,prom=peaks[seq],ws[seq],prom[seq]
        if len(peaks)>=5:
            gaps=np.diff(peaks)
            coverage=float(np.ptp(peaks)/h)
            consistency=np.std(gaps)/np.mean(gaps)
            sharp=np.mean((np.array(ws)<ww*.68)&(prom>9))
            score=(min(1,len(peaks)/8)*.28+min(1,coverage/.37)*.27+
                   .2*max(0,1-consistency/1.4)+.25*sharp)
            # Optional size distribution is only a soft prior, never a bp assignment.
            if spec and len(spec)>1:
                ratio=min(len(spec),len(peaks))/max(len(spec),len(peaks))
                if len(spec)==len(peaks):
                    ratio*=abs(np.corrcoef(peaks,np.log(spec))[0,1])
                score=.92*score+.08*ratio
            lane['sequence']=len(peaks)
            lane['ladder_score']=round(float(score),3)
            lane['possible_marker']=bool(score>.63 and coverage>.105 and sharp>.35 and consistency<1.05)
        markers.append(lane)
    if markers:
        median=np.median([l['support'] for l in markers])
        noise=np.median([len(m['bands']) for m in markers])
        for l in markers:
            # In busy images, a short sequence must also have strong shape evidence.
            if noise>=7 and l.get('sequence',0)<=noise and l.get('ladder_score',0)<.77:
                l['possible_marker']=False
            if l['support']<=median and l.get('ladder_score',0)<.8 and len(markers)>3:
                l['possible_marker']=False
        if not count:
            markers=regularize(markers,typical*rx)
    # Refine only provisional ladders, not every sample column.
    for lane in markers:
        if lane['possible_marker']:
            x=lane['oriented_x_px']
            width=np.ptp(lane['oriented_span_px'])
            strip=pixels[:,max(0,int(x-width*.34)):int(x+width*.34)+1,:3]
            peaks,_,_,_=measure(plane(strip.astype(float)),width,max(4,round(width*.18),round(h*.006)))
            lane['bands']=[dict(oriented_y_px=p['y'],flags=p['flags'],confidence=p['confidence']) for p in peaks[:150]]
    return dict(orientation=orientation if orientation!=180 else None,
                edges=[round(i*(rx if j%2==0 else ry)) if i is not None else None for j,i in enumerate(edges)],
                lanes=markers,flags=sorted(flags),tilt=angle,tilt_score=confidence)


def regularize(lanes,width):
    """Prefer a supported pitch between two strong ladders. Never add lanes."""
    def x(l):
        return l['oriented_x_px']
    ladders=[l for l in lanes if l['possible_marker']]
    if len(ladders)<2:
        return lanes
    a,b=ladders[0],ladders[-1]
    gap=x(b)-x(a)
    if gap<width*3:
        return lanes
    best=0
    chosen=None
    for n in range(3,min(120,int(gap/(width*.7))+1)):
        pitch=gap/n
        picked={}
        for l in lanes:
            u=(x(l)-x(a))/pitch
            i=round(u)
            err=abs(i-u)
            if err>.34:
                continue
            rank=1-err*1.45+.05*min(4,l['support'])
            if i not in picked or rank>picked[i][0]:
                picked[i]=(rank,l)
        inner=[r for i,(r,l) in picked.items() if 0<=i<=n]
        if len(inner)<(n+1)*.6 or len(inner)<.60*sum(x(a)<=x(l)<=x(b) for l in lanes):
            continue
        score=sum(inner)-.24*n
        if score>best:
            best=score
            chosen=[l for i,(r,l) in sorted(picked.items()) if 0<=i<=n or (l['support']>=2 and (i+1 if i<0 else i-1) in picked)]
    if chosen and len(chosen)>=.71*sum(x(a)<=x(l)<=x(b) for l in lanes):
        # Off-grid ladders remain addressable, even with irregular loading.
        return [l for l in lanes if l in chosen or l['possible_marker']]
    return lanes
