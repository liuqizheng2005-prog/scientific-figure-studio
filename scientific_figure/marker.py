"""Single-lane measurements. No model of theoretical band count or bp."""
import numpy as np
from scipy import ndimage as nd
from scipy.signal import find_peaks

MODES = {'conservative': 1.55, 'balanced': 1., 'sensitive': .68}


def measure(signal, width, distance, sensitivity=1., mode='balanced', smoothing=0, saturated=None):
    """Return measured curves and candidate positions relative to ROI pixel edges."""
    # Sub-strips attenuate isolated hot pixels and provide independent support.
    height, cols = signal.shape
    segments = np.stack([np.mean(a, axis=1) for a in np.array_split(signal, min(7, cols), axis=1)])
    robust = np.median(segments, axis=0)
    sigma = smoothing or max(.8, min(width*.021, 4), height/1500)
    scale = MODES[mode]/sensitivity
    radius = max(7, min(height//3, round(width*1.1)))
    smooth = nd.gaussian_filter1d(robust, sigma)
    # A broad opening follows drift without subtracting the middle of a plateau.
    background = nd.grey_opening(smooth, size=2*radius+1)
    corrected = smooth - nd.gaussian_filter1d(background, max(1., radius*.16))
    residual = abs(robust-smooth)
    noise = 1.4826*nd.median_filter(residual, size=min(101, radius)|1)
    # Residual variation across individual columns prevents the ROI average
    # from making a small background ripple appear noise free.
    column_noise=np.median(abs(np.diff(signal,axis=0)),axis=1)/.954
    floor=nd.uniform_filter1d(column_noise,size=2*radius+1)
    peaks = []
    for k in (1., 2.6, 5.2):
        curve = corrected if k == 1 else nd.gaussian_filter1d(corrected, sigma*np.sqrt(k*k-1))
        indices, props = find_peaks(curve, prominence=1.2, width=.5)
        for i, q in enumerate(indices):
            span = float(props['widths'][i])
            prom = float(props['prominences'][i])
            left, right = props['left_ips'][i], props['right_ips'][i]
            # Use the complete peak interval, especially for flat or clipped maxima.
            a,b = int(left), min(height,int(right)+1)
            pad = max(3,int(span*.8))
            lo,hi = max(0,a-pad),min(height,b+pad)
            baseline = max(curve[lo:a+1].min(),curve[b-1:hi].min())
            mass = np.maximum(curve[a:b]-baseline,0)
            center = (left+right)/2 if span>width*.28 else float(q)
            if span>width*.28 and mass.sum()>0:
                # Only the connected summit; the half-height width can span
                # a second resolved peak across a shallow saddle.
                above=curve[a:b]>=curve[q]-prom*.22
                lower=np.flatnonzero(~above[:q-a])
                upper=np.flatnonzero(~above[q-a:])
                start=a+lower[-1]+1 if lower.size else a
                stop=q+upper[0] if upper.size else b
                center=float(np.average(np.arange(start,stop),weights=mass[start-a:stop-a]+1e-8))
            mid = round(center)
            local = max(.65, float(noise[lo:hi].mean()))
            # Require actual descents on either side, measured beyond the half-height
            # interval, not within a fixed fraction of the width of the lane.
            shoulders = np.maximum(np.percentile(segments[:,lo:a+1],62,axis=1),
                                   np.percentile(segments[:,b-1:hi],62,axis=1))
            evidence = np.percentile(segments[:,a:b],80,axis=1)-shoulders
            support = float(np.mean(evidence>max(1.8, .17*prom, 1.3*local)))
            limit = scale*max(5.,4.8*local,min(8.,3.1*floor[min(mid,height-2)]))
            reason = ''
            if prom<limit or mass.sum()<limit*max(1,span*.32):
                reason='局部对比不足'
            elif span<max(1.2,sigma*1.25) or span>width*2.6:
                reason='峰宽异常'
            elif support<(.65 if mode=='conservative' else .45):
                reason='横向支持不足或单侧边缘'
            elif curve[q]-baseline < .22*prom:
                reason='两侧回落不足'
            labels=[]
            if span>width*.45:
                labels.append('宽峰 · 注意融合')
            if saturated is not None and np.mean(saturated[a:b])>.1:
                labels.append('可能饱和')
            if np.count_nonzero(curve[a:b]>=curve[q]-.04*prom)>.65*(b-a) and span>5:
                labels.append('平顶')
            high=prom>=max(limit*1.55,8*local) and support>=.68
            peaks.append(dict(y=round(center+.5,2),width=round(span,2),
                              confidence='filtered' if reason else 'high' if high else 'low',
                              reason=reason, flags=labels, prominence=round(prom,2),
                              score=float(prom*(.5+support)/np.sqrt(k)), index=mid))

    accepted, dropped = [], []
    for peak in sorted(peaks,key=lambda p:(bool(p['reason']),-p['score'])):
        pos=peak['index']
        for other in accepted:
            delta=abs(other['y']-peak['y'])
            if delta<max(1.,.33*max(other['width'],peak['width'])):
                peak['reason']='重复尺度'
                break
            if delta<distance:
                peak['reason']='小于最小间距'
                break
            if delta<max(other['width'],peak['width'])*1.5:
                u,v=sorted([pos,other['index']])
                depth=min(corrected[u],corrected[v])-corrected[u:v+1].min()
                if depth<.20*min(peak['prominence'],other['prominence']):
                    peak['reason']='谷底不清晰'
                    if '可能融合' not in other['flags']:
                        other['flags'].append('可能融合')
                    break
        if peak['reason']:
            peak['confidence']='filtered'
            if peak['reason']!='重复尺度' and len(dropped)<100 and all(abs(peak['y']-p['y'])>=max(2,sigma) for p in dropped):
                dropped.append(peak)
        else:
            accepted.append(peak)
        peak.pop('score')
    for p in accepted+dropped:
        p.pop('index')
    return (sorted(accepted,key=lambda p:p['y']),dropped,
            dict(smooth=smooth,detected=corrected),float(sigma))
