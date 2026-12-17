"""Check the local outputs of interaction.cjs, including transformed pixels."""
import base64
import json
import sys
from pathlib import Path
from io import BytesIO
from xml.etree import ElementTree as ET
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scientific_figure import export, project_image
from scientific_figure.core import read

folder=Path(sys.argv[1])
project=json.loads((folder/'final.json').read_text())
img,meta=read(project_image(project),project['panels'][0]['image'])
proc=project['processing']
assert np.allclose(proc['rotation_matrix'],meta['rotation_matrix'])
assert proc['crop']==meta['crop_px']
assert proc['interpolation']==meta['interpolation']=='bicubic'
doc=ET.parse(folder/'final.svg')
layer=doc.find(".//{*}g[@id='layer-gel']")
assert layer.get('{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}insensitive')=='true'
assert len(doc.findall('.//{*}image'))==1
data=layer.find('.//{*}image').get('{http://www.w3.org/1999/xlink}href')
rgb=Image.open(BytesIO(base64.b64decode(data.split(',')[1]))).convert('RGB')
assert np.array_equal(np.array(rgb),img)
labels=[a.text for a in doc.findall('.//{*}text')]
for o in project['scene']['items']:
    if 'text' in o:
        assert o['text'] in labels
assert np.array_equal(np.array(Image.open(folder/'final.png')),np.array(Image.open(BytesIO(export(project,'png')))))
assert (folder/'final.pdf').read_bytes().startswith(b'%PDF')
print('PASS matrix, crop, locked SVG, all labels, exact embedded pixels, PNG identical replay, PDF header')

