**English** | [简体中文](README.zh-CN.md)

# Scientific Figure Studio

**v0.1.4 · Internationalization & UI Refinement**

Scientific Figure Studio is a local-first gel electrophoresis figure editor for life science labs. Annotate lanes, review DNA ladder bands and export reproducible figures from your browser. Images stay on your computer. No account or AI service is required.

[Download the latest release](https://github.com/liuqizheng2005-prog/scientific-figure-studio/releases/latest) · [Illustrated user guide](docs/User_Guide.html) · [Changelog](CHANGELOG.md) · [Report a bug](https://github.com/liuqizheng2005-prog/scientific-figure-studio/issues)

![English editor showing a simulated gel with two sample groups and controls](docs/guide/en-US-editor.png)

## Install Lab Edition

1. Open the latest release and choose the **Lab-Edition.zip** asset. Check the version shown on that page. The development version may be newer. The automatic source archives require manual setup.
2. Extract the entire ZIP into a writable folder. Double-click **Start_Mac.command** on macOS or **Start_Windows.bat** on Windows. If prompted, install [standard 64-bit CPython 3.11–3.14](https://www.python.org/downloads/) and double-click again.
3. Keep the startup window open. Setup downloads dependencies into a private environment on the first run, then opens the editor. Subsequent launches work offline with a complete environment.
4. Use the language menu at the top right to switch between English and Simplified Chinese. The choice is saved in the browser. Figure labels, experimental data and export layout stay unchanged.

Open `User_Guide.html` from the extracted ZIP for offline illustrated instructions. To exit, save your project and press Ctrl+C in the startup window.

## Make a practice figure

- **Import and align.** Start with the SIMULATED project or import `Examples/simulated.png`. Check orientation, use Straighten and Auto Crop if needed, and review the lane candidates. Lane Alignment supports a known count or two end lanes. Full detection replaces the lane list, so review it before entering sample details.
- **Review ladders.** Set the marker lane type, select a verified specification in DNA Ladder Library, then choose Detect & Match Bands. Adjust the detection region, correct missed or extra peaks and confirm visible sizes only. Keep uncertain sizes unknown. Review each ladder separately.
- **Enter sample details.** Paste spreadsheet columns into Lane Table. Use Fill Down, assign groups and color selected cells. Drag a lane annotation to move its attached labels and bracket together.
- **Style individual objects.** Choose from four figure styles. Click labels, brackets or leader lines to edit them. Shift-click similar objects to style several at once. Double-click Expected to rename it. Style or hide the bp heading independently while preserving its unit and values. Use Layers to restore hidden labels.
- **Save and export.** Save Project downloads a portable `.studio.json`. Export PNG, editable SVG or PDF for sharing. Text and lines remain editable in SVG, with the embedded gel layer locked in Inkscape. External SVG changes do not update Studio projects.

## Scientific integrity and privacy

Analysis uses a separate image copy. Rotation and cropping apply to the full image, and export uses the original source and recorded transform. Review the wells, empty lanes, weak signals, glare and fused bands against the source. Expected product sizes are user annotations. The editor cannot determine experimental outcomes.

The server listens only on 127.0.0.1. No telemetry or third-party image upload is required. Full Studio projects include original image bytes and metadata, SHA-256, measured positions, annotations and rendering settings. Treat them as sensitive data. Keep originals and project files outside this repository. Open only trusted projects.

Save explicitly before refreshing or leaving. Larger projects can exceed browser draft storage. Language, ladder libraries and experiment presets are specific to the browser profile and local port. Use DNA Ladder Library → Export JSON for backup. On shared machines, use a separate profile and clear site data after saving.

## Compatibility and limitations

- Single-panel, single-row, single-frame gels up to 40 MiB and 32 megapixels. No TIFF stacks or perspective warping. Dense headers may need shorter labels. Font substitution can change spacing across systems.
- Opens full Studio projects from v0.1.0 through v0.1.3. Save a separate copy when upgrading. A legacy configuration-only JSON needs its source image and may omit editor-specific styles. Keep the full project for replay.
- Tested on macOS with Microsoft Edge. Windows launchers are included but have not been tested on Windows hardware. Other browsers and operating systems remain unverified. Setup requires compatible package wheels.
- The bundled ladder and gel are simulated practice materials. Use a verified specification for your own ladder.

## Run from source

Use a supported Python version, create a virtual environment and install the four packages in `requirements.txt`. In the repository root on macOS or Linux, run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python studio.py
```

On Windows, use Command Prompt in the repository root.

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Start.bat
```

The source server defaults to http://127.0.0.1:8765/. Use `--port 8766` if needed. Lab Edition handles port conflicts automatically. With an empty output directory outside this checkout, `python lab/build.py ../` creates a new ZIP from an explicit file list and refuses to overwrite an existing archive.

[Quick_Start.ipynb](Quick_Start.ipynb) demonstrates the reusable Python core with simulated data. Jupyter and Inkscape are optional. The existing CLI supports additional layouts and statistical plots.

```python
import json
from pathlib import Path
from scientific_figure import inspect_image, render_panel, export

raw = Path("examples/simulated.png").read_bytes()
candidates = inspect_image(raw)
record = json.loads(Path("examples/example.json").read_text(encoding="utf-8"))
svg = render_panel(raw, record["panels"][0], data_kind="simulated")
# Use export(project, "pdf") to replay a full Studio project.
```

```sh
python scripts/figure.py gel-render --config examples/example.json --output demo-export
python scripts/figure.py gel-preview --input examples/simulated.png --data-kind simulated --output demo-preview
python scripts/figure.py plot --help
```

Use new output directories. For simulated checks run `python tests/check.py`, `python tests/geometry.py`, `python tests/markers.py` and `python tests/alignment.py`. With the local server running, Playwright and Edge installed, run `node tests/i18n.cjs <existing-output-folder>` outside normal editing. Use an empty folder outside the repository. Set `STUDIO_URL` if using a different port and optionally `OLD_STUDIO_URL` for a separate v0.1.3 server.

## Report a bug

Open a [GitHub issue](https://github.com/liuqizheng2005-prog/scientific-figure-studio/issues) with the Studio version, operating system, browser, reproduction steps and expected versus observed behavior. Reproduce with the simulated gel. Exclude real images, projects, private paths and unredacted logs.
