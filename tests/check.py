"""Run with python tests/check.py [browser test result directory]."""
import base64
import hashlib
import json
import sys
from pathlib import Path
from io import BytesIO
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from scientific_figure import render_panel, export, inspect_image, project_image

source=root/'examples/simulated.png'
raw=source.read_bytes()
example=json.loads((root/'examples/example.json').read_text())
panel=example['panels'][0]
assert panel['source']['sha256']==hashlib.sha256(raw).hexdigest()
r=inspect_image(raw)
assert len(r['lanes'])==8
assert len(r['lanes'][0]['bands'])==8 and r['lanes'][0]['possible_marker']
assert not any('bp' in b for l in r['lanes'] for b in l['bands'])
print('PASS 8 signal lanes, 8 candidate bands, no inferred sizes')
for fmt in ('PNG','JPEG','TIFF'):
    buf=BytesIO()
    Image.open(source).resize((360,195)).save(buf,fmt)
    assert inspect_image(buf.getvalue(),90,[5,8,143,268],False)['meta']['width_px']==138
print('PASS PNG/JPEG/TIFF import and crop')
for style in ['dark-premium','presentation','lab-report','publication']:
    art=render_panel(raw,panel,data_kind='simulated',style=style,size_inches=(14,10))
    assert b'SIMULATED' in art
print('PASS API exports in four styles')
if len(sys.argv)>1:
    result=Path(sys.argv[1])
    p=json.loads((result/'result.json').read_text())
    assert project_image(p)==raw
    doc=ET.parse(result/'result.svg')
    locked=doc.find(".//{*}g[@id='layer-gel']")
    assert locked.get('{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}insensitive')=='true'
    assert len(doc.findall('.//{*}image'))==1
    photo=locked.find('.//{*}image').get('{http://www.w3.org/1999/xlink}href')
    assert photo.startswith('data:image/png;base64,')
    im=Image.open(BytesIO(base64.b64decode(photo.split(',')[1]))).convert('RGB')
    assert im.size==Image.open(source).size
    assert ImageChops.difference(im,Image.open(source).convert('RGB')).getbbox() is None
    text=[e.text for e in doc.findall('.//{*}text')]
    assert 'S2' in text and 'SIMULATED' in text
    assert (result/'result.pdf').read_bytes().startswith(b'%PDF')
    png=Image.open(result/'result.png')
    assert abs(png.info['dpi'][0]-600)<1
    replay=Image.open(BytesIO(export(p,'png')))
    assert png.size==replay.size and not ImageChops.difference(png.convert('RGB'),replay.convert('RGB')).getbbox()
    print('PASS embedded pixel identity, SVG lock, editable text, 600 dpi PNG replay and PDF header')
    p['panels'][0]['source']['sha256']='0'*64
    try:
        export(p,'svg')
    except ValueError:
        print('PASS rejected modified hash')
    else:
        raise AssertionError('Expected mismatch')
assert source.read_bytes()==raw
