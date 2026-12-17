"""Read-only source handling, candidate detection and vector-scene replay."""
import base64
import io
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from PIL import Image, ImageOps
from . import ROOT
from gel_preview import detect
from gel_layout import prepare_image
import figure
import matplotlib as mpl
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib import font_manager

VERSION = '0.1.4'
LOCK = Lock()
THEMES = json.loads((ROOT/'assets/gel-styles.json').read_text())
FONTS = {f.name for f in font_manager.fontManager.ttflist}
CJK = next((f for f in ['PingFang SC','Heiti TC','Microsoft YaHei','SimHei','Noto Sans CJK SC','Arial Unicode MS'] if f in FONTS), None)
DEMO = figure.sha((ROOT/'examples/simulated.png').read_bytes())


def read(raw, image=None, *, roi_only=False):
    if len(raw)>40*1024**2:
        raise ValueError('图片请小于 40 MB')
    with Image.open(io.BytesIO(raw),formats=('PNG','JPEG','TIFF')) as im:
        if im.width*im.height > 32000000 or min(im.size)<16 or getattr(im, "n_frames", 1)!=1:
            raise ValueError('请选择单帧图像，16 px 以上、3200 万像素以内')
        fmt, orient = im.format, im.getexif().get(274,1)
        data = raw
        if orient!=1 or im.mode in ('P','CMYK','1'):
            buf = io.BytesIO()
            norm = ImageOps.exif_transpose(im)
            if norm.mode in ('P','CMYK','1'):
                norm=norm.convert('RGBA' if norm.mode=='P' else 'RGB')
            norm.info.clear()
            norm.save(buf,'PNG',compress_level=1)
            data=buf.getvalue()
    arr, meta=prepare_image(data, image or {},roi_only=roi_only)
    meta.update(exif_orientation=orient, original_format=fmt, sha256=figure.sha(raw),
                simulated=figure.sha(raw)==DEMO)
    return arr,meta


def inspect_image(raw, rotation=0, crop=None, analyse=True, count=None, spec=None):
    options={'rotate_clockwise':rotation}
    if crop is not None:
        options['crop']=crop
    pixels, meta=read(raw,options)
    result={'meta':meta}
    if analyse:
        from .localize import analyse_gel
        result.update(analyse_gel(pixels,count,spec,meta))
    preview=Image.fromarray(pixels)
    preview.thumbnail((1800,1800))
    buf=io.BytesIO()
    preview.save(buf,'PNG',compress_level=1)
    result['preview']='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    return result


def project_image(project):
    raw=base64.b64decode(project['original'],validate=True)
    if figure.sha(raw)!=project['panels'][0]['source']['sha256']:
        raise ValueError('原图 SHA-256 校验失败')
    return raw


def number(n,lo=0,hi=2000):
    if type(n) not in (int,float) or not math.isfinite(n) or not lo<=n<=hi:
        raise ValueError('请检查尺寸和标注坐标')
    return n


def color(s):
    if not re.fullmatch('#[a-fA-F0-9]{6}',s):
        raise ValueError('颜色无效')
    return s


def export(project, fmt='svg'):
    """Return bytes. Replays the reviewed Studio snapshot without re-detecting."""
    if fmt not in ('png','svg','pdf') or project.get('studio_version') not in ('0.1.0', '0.1.1', '0.1.2', '0.1.3', VERSION):
        raise ValueError('不支持的格式或版本')
    if project.get('studio_version') in ('0.1.2', '0.1.3', VERSION):
        editor=project['editor']
        axis=int(bool(editor.get('horizontal')))
        x0,x1=editor['crop'][axis::2]
        if not editor['reviewed'] or any(l.get('pendingMarker') and x0<=l['y' if axis else 'x']<x1 for l in editor['lanes']):
            raise ValueError('请先复核泳道和 Marker 候选')
    raw=project_image(project)
    panel,=project['panels']
    opt=panel['image']
    if set(opt)-{'rotate_clockwise','crop'}:
        raise ValueError('仅支持整图旋转与矩形裁剪')
    pixels,meta=read(raw,opt)
    scene=project['scene']
    w=number(scene['w'],100,820)
    h=number(scene['h'],50,1800)
    left,top,width,height=[number(v) for v in scene['image']]
    if width<10 or left+width>w+.001 or top+height>h+.001 or abs(width*pixels.shape[0]/pixels.shape[1]-height)>.001:
        raise ValueError('图像长宽比例或边界无效')
    dpi=project['export']['dpi']
    if dpi not in (150,300,600) or w*h*(dpi/72)**2>55000000:
        raise ValueError('画布过大，请选择较低 dpi 或裁剪图像')
    items=scene['items']
    if len(items)>2500 or 'data_kind' not in project:
        raise ValueError('请检查项目数据')
    if meta['simulated'] and project['data_kind']!='simulated':
        raise ValueError('模拟图必须保留标识')
    if project['data_kind']=='simulated' and not any(o.get('role')=='title' and o.get('text')=='SIMULATED' for o in items):
        raise ValueError('缺少模拟标识')
    font=project['appearance']['font']
    fonts=('Arial','DejaVu Sans','Times New Roman','Helvetica','Verdana')
    if font not in fonts:
        raise ValueError('字体不受支持')
    family=[font if font in FONTS else 'DejaVu Sans']
    if CJK:
        family.append(CJK)
    with LOCK, TemporaryDirectory() as temp, mpl.rc_context({'svg.fonttype':'none','pdf.fonttype':42,
                    'font.family':family,'text.parse_math':False,'image.composite_image':False}):
        fig=plt.figure(figsize=(w/72,h/72),facecolor=color(scene['background']))
        try:
            ax=fig.add_axes((left/w,1-(top+height)/h,width/w,height/h))
            ax.set_axis_off()
            ax.imshow(pixels,interpolation='none',aspect='auto')
            for i,o in enumerate(items):
                role=o['role']
                if role not in ('guides','brackets','title','headers','marker','notes'):
                    raise ValueError('未知图层')
                gid=f'sf-{role}-{i}'
                ink=color(o['fill'])
                if 'text' in o:
                    text=o['text']
                    if len(text)>250 or '\n' in text:
                        raise ValueError('请使用短标签')
                    face=o.get('font',font)
                    if face not in fonts:
                        raise ValueError('对象字体不受支持')
                    families=[face if face in FONTS else 'DejaVu Sans']+([CJK] if CJK else [])
                    fig.text(number(o['x'],0,w)/w,1-number(o['y'],0,h)/h,text,
                             ha=o['align'],va='center',color=ink,weight='bold' if o['bold'] else 'normal',
                             fontsize=number(o['size'],1,70),family=families,
                             fontstyle='italic' if o.get('italic') else 'normal',gid=gid)
                else:
                    if len(o['points'])>8:
                        raise ValueError('无效引导线')
                    xs,ys=zip(*o['points'])
                    pattern=o.get('dash','solid')
                    if pattern not in ('solid','dotted','dashed'):
                        raise ValueError('线型不受支持')
                    fig.add_artist(Line2D([number(x,0,w)/w for x in xs],[1-number(y,0,h)/h for y in ys],
                                   linestyle=pattern,transform=fig.transFigure,solid_capstyle='butt',lw=number(o['lw'],.1,3),color=ink,gid=gid))
            out=Path(temp)
            result=figure.save_exports(out,[fmt],fig,dpi,'gel',gel=True)
            figure.verify_exports(out,[fmt],fig,dpi,'gel',svg_result=result)
            return (out/('gel.'+fmt)).read_bytes()
        finally:
            plt.close(fig)


def render_panel(raw, panel, *, data_kind, style="dark-premium", fmt="svg", dpi=600, size_inches=None):
    """Render a schema-1 panel with the original measured CLI layout, returning bytes."""
    from gel_layout import plan, paint
    if fmt not in ("png", "pdf", "svg") or style not in THEMES or data_kind not in ("simulated", "experimental"):
        raise ValueError("Check data_kind, format and style")
    if panel.get("well_rows"):
        raise ValueError("Use gel-render for multiple loading rows")
    expected = panel.get("source", {}).get("sha256")
    prepared = read(raw, panel.get("image", {}))
    if expected and expected != prepared[1]["sha256"]:
        raise ValueError("Source hash mismatch")
    if prepared[1]["simulated"] and data_kind != "simulated":
        raise ValueError("Simulation must be labeled")
    config = {k: v for k, v in panel.items() if k not in ("id", "source", "source_label")}
    theme = THEMES[style]
    with LOCK, TemporaryDirectory() as folder, mpl.rc_context({
        "svg.fonttype": "none", "pdf.fonttype": 42, "text.parse_math": False,
        "font.family": ["DejaVu Sans"] + ([CJK] if CJK else [])
    }):
        fig = plt.figure(facecolor=theme["canvas"])
        try:
            planned = plan(fig, raw, config, theme, size_inches, data_kind=="simulated", prepared=prepared)
            layout = planned[-1]
            fig.set_size_inches(layout["page_w"]/72, layout["page_h"]/72)
            _, labels = paint(fig, planned, theme)
            figure.verify_layout(fig, labels)
            folder = Path(folder)
            result = figure.save_exports(folder, [fmt], fig, dpi, "panel", gel=True)
            figure.verify_exports(folder, [fmt], fig, dpi, "panel", svg_result=result)
            return (folder/("panel."+fmt)).read_bytes()
        finally:
            plt.close(fig)
