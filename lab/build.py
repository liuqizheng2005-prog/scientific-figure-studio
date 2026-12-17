"""Build the bilingual Lab Edition from explicitly reviewed files only."""
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    '': 'Quick_Start.ipynb requirements.txt studio.py',
    'assets': 'colorblind-safe.mplstyle prism-classic.mplstyle presentation.mplstyle publication.mplstyle gel-styles.json',
    'examples': 'example.json simulated.png simulate.py',
    'scientific_figure': '__init__.py alignment.py core.py localize.py marker.py',
    'scripts': 'environment.py figure.py gel.py gel_coordinates.py gel_layout.py gel_preview.py gel_workflow.py plot.py svg_layers.py run',
    'web': 'app.js i18n.js icons.js layout.js messages.js objects.js project.js sheet.js straighten.js index.html style.css',
}
NAME = 'Scientific-Figure-Studio-0.1.4-Lab-Edition'


def build(folder):
    folder = folder.resolve()
    if folder.is_relative_to(ROOT):
        raise ValueError('Choose an existing folder outside the repository.')
    target = folder / (NAME + '.zip')
    with ZipFile(target, 'x') as archive:
        def add(path, content):
            item = ZipInfo(NAME + '/' + path)
            item.create_system = 3
            item.external_attr = (0o100755 if path in ('Start_Mac.command', 'Program/scripts/run') else 0o100644) << 16
            archive.writestr(item, content, compress_type=ZIP_DEFLATED)

        def read(path):
            src = ROOT / path
            if src.is_symlink() or not src.resolve().is_relative_to(ROOT):
                raise ValueError(path)
            return src.read_bytes()

        add('Start_Mac.command', read('lab/Start_Mac.command').replace(b'\r\n', b'\n'))
        add('Start_Windows.bat', read('lab/Start_Windows.bat').replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
        add('README.txt', read('lab/README.md'))
        add('Program/launch.py', read('lab/launch.py'))
        add('Examples/simulated.png', read('examples/simulated.png'))
        marker = dict(name='Practice ladder · 8 bands', model='SIM-8', maker='Simulated',
                      bp=[5000, 4000, 3000, 2000, 1500, 750, 500, 250],
                      source='Scientific Figure Studio simulation', note='For simulated gels only')
        add('Examples/Practice.markers.json', json.dumps(dict(version=1, markers=[marker]), indent=2))
        for guide, lang in [('User_Guide.html', 'en-US'), ('使用说明.html', 'zh-CN')]:
            add(guide, read('docs/' + guide).replace(b'"guide/', b'"Program/guide/'))
            for screen in ['editor', 'marker', 'sheet', 'expected', 'unit']:
                image = f'guide/{lang}-{screen}.png'
                add('Program/' + image, read('docs/' + image))
        for directory, names in FILES.items():
            for filename in names.split():
                relative = (Path(directory) / filename).as_posix()
                add('Program/' + relative, read(relative))
    print(target)


if __name__ == '__main__':
    build(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT.parent)
