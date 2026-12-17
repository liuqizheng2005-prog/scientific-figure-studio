"""Check tests/objects.cjs outputs in a private directory, no fixture images committed."""
import base64
import json
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scientific_figure import export, project_image
from scientific_figure.core import read

folder = Path(sys.argv[1])


def load(name):
    return json.loads((folder / (name + '.json')).read_text())


def point(matrix, x, y):
    return np.reshape(matrix, (2, 3)) @ [x, y, 1]


def verify_anchors(before, after):
    assert project_image(before) == project_image(after)
    scene, proc = after['scene'], after['processing']
    objs = {o.get('oid'): o for o in scene['items']}
    original = before['editor']
    new = after['editor']
    assert new.get('objectStyles') == original.get('objectStyles')
    rots = [i for i in new['log'] if isinstance(i, dict) and i.get('operation') == 'rotate']
    ref = rots[-1].get('reference') or {}
    measured = {t['id']: t['points'] for t in ref.get('tracks', [])}
    old = np.eye(3)
    old[:2] = np.reshape(before['processing']['rotation_matrix'], (2, 3))
    matrix = np.reshape(proc['rotation_matrix'], (2, 3)) @ np.linalg.inv(old)
    for a, b in zip(original['lanes'], new['lanes'], strict=True):
        assert a['id'] == b['id'] and a['width'] == b['width']
        for t, u in zip(a['ticks'], b['ticks'], strict=True):
            assert (t['id'], t['bp']) == (u['id'], u['bp'])
            x = t.get('x', a['x'])
            if 'x' not in t:
                for px, py in measured.get(a['id'], []):
                    if abs(py + ref['crop'][1] - t['y']) < 1e-5:
                        x = px + ref['crop'][0]
            expected = point(matrix, x, t['y'])
            np.testing.assert_allclose([u['x'], u['y']], expected, atol=1e-6, rtol=0)
            at = point(proc['oriented_to_canvas_pt'], *expected)
            guide = objs['guide:' + t['id']]
            axis = 0 if new.get('horizontal') else 1
            assert abs(guide['points'][-1][axis] - at[axis]) < 1e-5
    for a, b in zip(original['notes'], new['notes'], strict=True):
        assert a['text'] == b['text']
        np.testing.assert_allclose(point(matrix, a['x'], a['y']), [b['x'], b['y']], atol=1e-6)


project = load('transformed')
for version in ['transformed', 'side']:
    verify_anchors(load('styled'), load(version))
for before, after in [('v012', 'dual'), ('original-project', 'private-after')]:
    if before == 'original-project' and not (folder / 'object-case.json').exists():
        continue
    if (folder / (before + '.json')).exists():
        verify_anchors(load(before), load(after))
print('PASS IDs, coordinates in original space, measured X, guide direction, notes, styles')
pixels, meta = read(project_image(project), project['panels'][0]['image'])
np.testing.assert_allclose(project['processing']['rotation_matrix'], meta['rotation_matrix'])
doc = ET.parse(folder / 'styled.svg')
layer = doc.find(".//{*}g[@id='layer-gel']")
assert layer.get('{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}insensitive') == 'true'
image, = doc.findall('.//{*}image')
uri = image.get('{http://www.w3.org/1999/xlink}href')
assert np.array_equal(np.array(Image.open(BytesIO(base64.b64decode(uri.split(',')[1]))).convert('RGB')), pixels)
labels = doc.findall('.//{*}text')
assert Counter(a.text for a in labels) == Counter(i['text'] for i in project['scene']['items'] if 'text' in i)
assert sum('#66e4ff' in a.get('style', '') for a in labels) == 6
title = next(a for a in labels if a.text == 'Sample A')
assert all(s in title.get('style') for s in ('Times New Roman', 'italic', '15px'))
assert any('#fc86cb' in p.get('style', '') and 'stroke-dasharray' in p.get('style', '') for p in doc.findall('.//{*}path'))
assert np.array_equal(np.array(Image.open(folder / 'styled.png')), np.array(Image.open(BytesIO(export(project, 'png')))))
assert (folder / 'styled.pdf').read_bytes().startswith(b'%PDF')
print('PASS locked SVG pixels, editable text, dash, font, six primers and PNG exact replay')
