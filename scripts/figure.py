"""Command line for scientific-figure."""
import argparse
from contextlib import contextmanager
import csv
import hashlib
import importlib.metadata
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
import shutil
import sys
import warnings
from xml.etree import ElementTree

from environment import TOOLS, probe


ROOT = Path(__file__).resolve().parents[1]
STYLES = ("publication", "prism-classic", "colorblind-safe", "presentation")
GEL_STYLES = ("dark-premium", "publication", "lab-report", "presentation")
FORMATS = ("svg", "pdf", "png")
VERSION = "1.0.4"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Repeated JSON key: {key}")
        result[key] = value
    return result


def read_config(data):
    def invalid(value):
        raise ValueError(f"Invalid JSON numeric constant: {value}")

    result = json.loads(data, object_pairs_hook=unique_keys, parse_constant=invalid)
    if not isinstance(result, dict):
        raise ValueError("Configuration must be a JSON object")
    return result


@contextmanager
def fresh_output(target):
    target.mkdir(exist_ok=False)
    try:
        yield target
    except BaseException:
        shutil.rmtree(target)
        raise


def save_exports(output, formats, fig, dpi, stem="figure", *, gel):
    svg = None
    for fmt in formats:
        path = output / f"{stem}.{fmt}"
        if fmt == "svg":
            from svg_layers import save_svg
            svg = save_svg(fig, path, dpi, gel)
        else:
            fig.savefig(path, dpi=dpi)
    return svg


def verify_exports(output, formats, fig, dpi, stem="figure", mode="fast", svg_result=None):
    from PIL import Image

    report = {}
    if "svg" in formats:
        svg, layers = svg_result or (ElementTree.parse(output / f"{stem}.svg"), [])
        texts = svg.findall(".//{http://www.w3.org/2000/svg}text")
        if not texts or not any(node.text for node in texts):
            raise ValueError("SVG has no editable text")
        report["svg"] = dict(editable_text_elements=len(texts), layers=layers)
        if mode != "fast":
            images = svg.findall(".//{http://www.w3.org/2000/svg}image")
            if any(not node.get("{http://www.w3.org/1999/xlink}href", "").startswith("data:image/") for node in images):
                raise ValueError("SVG has external raster references")
            report["svg"]["embedded_images"] = len(images)
    if "pdf" in formats:
        payload = (output / f"{stem}.pdf").read_bytes()
        embedded = len(re.findall(rb"/FontFile2\s+\d+\s+0\s+R", payload))
        if not payload.startswith(b"%PDF-") or not embedded:
            raise ValueError("PDF TrueType font embedding check failed")
        report["pdf"] = dict(embedded_truetype_font_descriptors=embedded)
    if "png" in formats:
        path = output / f"{stem}.png"
        with Image.open(path) as image:
            metadata_dpi = image.info.get("dpi", (0, 0))
            expected = tuple(dim * dpi for dim in fig.get_size_inches())
            if not all(abs(a - b) <= 1 for a, b in zip(image.size, expected)) or not all(
                abs(value - dpi) < 0.1 for value in metadata_dpi
            ):
                raise ValueError("PNG dimensions or dpi differ from requested values")
            report["png"] = dict(pixels=image.size, dpi=metadata_dpi)
            image.verify()
        if mode != "fast":
            with Image.open(path) as decoded:
                decoded.load()
            report["png"]["decoded"] = True
    if mode == "publication":
        from matplotlib.text import Text
        sizes = [item.get_fontsize() for item in fig.findobj(Text)
                 if item.get_visible() and item.get_text().strip()]
        report["publication"] = dict(page_mm=[round(v * 25.4, 2) for v in fig.get_size_inches()],
                                     min_text_artist_pt=min(sizes, default=None),
                                     manual_review="Check journal limits, font substitution, content and final files")

    return report


def verify_layout(fig, gel_labels):
    from matplotlib.text import Text

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    hidden = set()
    for axes in fig.axes:
        for axis in (axes.xaxis, axes.yaxis):
            left, right = sorted(axis.get_view_interval())
            for ticks in (axis.get_major_ticks(), axis.get_minor_ticks()):
                for tick in ticks:
                    if not axes.axison or not axis.get_visible() or not left <= tick.get_loc() <= right:
                        hidden.update((tick.label1, tick.label2))
    boxes = [(text.get_text(), text.get_window_extent(renderer))
             for text in fig.findobj(Text)
             if text not in hidden and text.get_visible() and text.get_text().strip()]
    tolerance = 2
    for label, box in boxes:
        if (box.x0 < -tolerance or box.y0 < -tolerance or
                box.x1 > fig.bbox.width + tolerance or box.y1 > fig.bbox.height + tolerance):
            raise ValueError(f"Text extends beyond figure: {label!r}. Increase --size or shorten labels.")
    extents = [(text.get_text(), text.get_window_extent(renderer)) for text in gel_labels]
    titles = [(text.get_text(), text.get_window_extent(renderer)) for text in fig.texts if text not in gel_labels and text.get_text()]
    for i, (label, box) in enumerate(extents):
        for other, bounds in [*extents[:i], *titles]:
            if box.overlaps(bounds):
                raise ValueError(f"Gel annotation labels overlap: {other!r} and {label!r}. Increase --size or shorten labels.")
    return len(boxes)


def render(args, output, source, config, styles, gel_theme=None):
    import matplotlib as mpl
    mpl.use("Agg")
    from matplotlib import font_manager, pyplot as plt
    from matplotlib.ft2font import FT2Font

    font = font_manager.FontProperties(family=[args.font])
    try:
        resolved = font_manager.findfont(font, fallback_to_default=False)
    except ValueError:
        resolved = font_manager.findfont(font_manager.FontProperties(family=["DejaVu Sans"]))
    actual = FT2Font(resolved).family_name

    mpl.rcdefaults()
    for style in styles:
        mpl.style.use(mpl.rc_params_from_file(style, fail_on_error=True, use_default_template=False))
    canvas = gel_theme["canvas"] if gel_theme else "white"
    mpl.rcParams.update({
        "font.family": [actual], "figure.facecolor": canvas, "axes.facecolor": canvas,
        "savefig.facecolor": canvas, "savefig.transparent": False, "savefig.bbox": None,
        "svg.fonttype": "none", "pdf.fonttype": 42, "pdf.use14corefonts": False,
        "text.usetex": False, "text.parse_math": False,
    })
    fig = plt.figure(figsize=args.size, layout="none" if gel_theme else "constrained")
    try:
        with warnings.catch_warnings(record=True) as emitted:
            warnings.simplefilter("always")
            if args.command == "plot":
                from plot import build
                details, tables = build(fig, source, config)
                labels = []
            elif gel_theme:
                from gel_layout import build
                details, labels = build(fig, source, config, gel_theme, args.size, args.data_kind == "simulated")
                tables = {}
            else:
                from gel import build
                details, labels = build(fig, source, config)
                tables = {}
            if not gel_theme:
                gel_title = config.get("title", "").strip() if args.command == "gel" else ""
                if args.data_kind == "simulated":
                    heading = "\n".join(filter(None, ("SIMULATED DATA", gel_title)))
                    fig.suptitle(heading, fontsize="small", weight="bold")
                elif gel_title:
                    fig.suptitle(gel_title)
            text_count = verify_layout(fig, labels)
            svg = save_exports(output, args.formats, fig, args.dpi, gel=args.command == "gel")

        warnings_log = list(dict.fromkeys(str(item.message) for item in emitted))
        bad = [message for message in warnings_log
               if re.search(r"Glyph .*missing|constrained_layout not applied", message, re.I)]
        if bad:
            raise ValueError(f"Rendering failed: {bad[0]}. Check --font, labels, or --size.")
        qa = verify_exports(output, args.formats, fig, args.dpi, mode=args.mode, svg_result=svg)
        qa["text_in_canvas"] = text_count
        qa["gel_labels_checked_for_overlap"] = len(labels)
        font_info = dict(requested=args.font, actual=actual, path=resolved,
                         fallback=actual.casefold() != args.font.casefold())
        appearance = dict(font=font_info, font_size=mpl.rcParams["font.size"],
                          palette=mpl.rcParams["axes.prop_cycle"].by_key()["color"],
                          axes_linewidth=mpl.rcParams["axes.linewidth"])
        if gel_theme:
            appearance.update(gel_style=gel_theme, font_size=details["font_sizes_pt"]["lane"],
                              palette=gel_theme["groups"], axes_linewidth=gel_theme["line_pt"])
        return details, tables, qa, appearance, warnings_log, fig.get_size_inches().tolist()
    finally:
        plt.close(fig)


def write_tables(output, tables, kind):
    for name, rows in tables.items():
        with (output / name).open("x", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["data_kind", *rows[0]])
            writer.writeheader()
            writer.writerows(dict(data_kind=kind, **row) for row in rows)


def produce(args):
    if (args.size and not all(isfinite(value) and value > 0 for value in args.size)) or args.dpi < 1:
        raise ValueError("--size and --dpi must be positive")
    if len(args.formats) != len(set(args.formats)):
        raise ValueError("List each export format once")
    input_path, config_path = (p.expanduser().resolve(strict=True) for p in (args.input, args.config))
    gel_style = getattr(args, "gel_style", None)
    style_path = ROOT / "assets" / ("gel-styles.json" if gel_style else f"{args.style}.mplstyle")
    source, settings, style = (p.read_bytes() for p in (input_path, config_path, style_path))
    inputs = [(input_path, source), (config_path, settings), (style_path, style)]
    config = read_config(settings)
    gel_theme = read_config(style)[gel_style] if gel_style else None
    if args.style_file:
        override_path = args.style_file.expanduser().resolve(strict=True)
        inputs.append((override_path, override_path.read_bytes()))
    requested_output = args.output.expanduser()
    target = requested_output.parent.resolve(strict=True) / requested_output.name
    with fresh_output(target) as output:
        resources = output / "provenance"
        scripts = resources / "scripts"
        assets = resources / "assets"
        scripts.mkdir(parents=True)
        assets.mkdir()
        modules = ["run", "figure.py", "environment.py", f"{args.command}.py"]
        if "svg" in args.formats:
            modules.append("svg_layers.py")
        if gel_style:
            modules.append("gel_layout.py")
        for name in modules:
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        copied_style = assets / style_path.name
        copied_style.write_bytes(style)
        styles = [] if gel_style else [copied_style]
        if args.style_file:
            styles.append(resources / "style-override.mplstyle")
            styles[-1].write_bytes(inputs[-1][1])
        (resources / "config.json").write_bytes(settings)
        details, tables, qa, appearance, warnings_log, actual_size = render(
            args, output, source, config, styles, gel_theme
        )
        write_tables(output, tables, args.data_kind)
        for path, data in inputs:
            if sha(path.read_bytes()) != sha(data):
                raise ValueError(f"Input changed during the run: {path}")
        manifest = {
            "version": VERSION, "mode": args.mode, "data_kind": args.data_kind, "command": args.command,
            "cwd": str(Path.cwd()), "argv": sys.argv, "python": sys.executable,
            "python_version": sys.version.split()[0],
            "packages": {p: importlib.metadata.version(p) for p in ("matplotlib", "numpy", "scipy", "Pillow")},
            "sources": [dict(path=str(p), sha256=sha(data)) for p, data in inputs],
            "parameters": dict(config=config, style=gel_style or args.style, size_inches=actual_size,
                               formats=args.formats, dpi=args.dpi),
            "appearance": appearance, "analysis": details, "quality_checks": qa,
            "warnings": warnings_log,
            "files_sha256": {str(p.relative_to(output)): sha(p.read_bytes())
                             for p in sorted(output.rglob("*")) if p.is_file()},
        }
        if gel_style:
            manifest["parameters"].update(gel_style=gel_style, requested_size_inches=args.size)
        (output / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    print(target)


def open_svg(args):
    if not getattr(args, "open_inkscape", False):
        return
    import os
    import subprocess
    name = "annotated_gel.svg" if args.command == "gel-render" else "figure.svg"
    path = args.output.expanduser().resolve() / name
    exe = os.environ.get("SCIENTIFIC_FIGURE_INKSCAPE") or shutil.which("inkscape")
    cmd = [exe, str(path)] if exe else ["open", "-a", "Inkscape", str(path)]
    try:
        if not exe and sys.platform != "darwin":
            raise OSError("Inkscape not on PATH")
        if not exe:
            subprocess.run(cmd, check=True, capture_output=True)
        else:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"SVG saved at {path}. Could not launch Inkscape: {exc}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    env = commands.add_parser("env", help="report tool versions and availability")
    env.add_argument("--only", nargs="+", choices=TOOLS, default=TOOLS)
    project = commands.add_parser("gel-render", help="render a saved gel annotation project")
    project.add_argument("--config", type=Path, required=True)
    project.add_argument("--output", type=Path, required=True, help="fresh directory with existing parent")
    preview = commands.add_parser("gel-preview", help="propose gel coordinates for manual review")
    preview.add_argument("--input", type=Path, required=True)
    preview.add_argument("--output", type=Path, required=True, help="fresh directory with existing parent")
    preview.add_argument("--data-kind", choices=("experimental", "simulated"),
                         help="record input kind; simulations receive a visible label")
    preview.add_argument("--rotate", type=int, choices=(0, 90, 180, 270),
                         help="use this manual clockwise rotation in the preview")
    preview.add_argument("--crop", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                         help="use these manual bounds in the oriented image")
    for name, help_text in (("plot", "plot quantitative CSV"), ("gel", "annotate an existing gel")):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--input", type=Path, required=True)
        sub.add_argument("--config", type=Path, required=True)
        sub.add_argument("--output", type=Path, required=True, help="fresh directory with existing parent")
        sub.add_argument("--data-kind", choices=("experimental", "simulated"), required=True)
        if name == "gel":
            modes = sub.add_mutually_exclusive_group()
            modes.add_argument("--gel-style", choices=GEL_STYLES, help="independent gel style (default: dark-premium)")
            modes.add_argument("--style", choices=STYLES, help="use the legacy V1.0 gel layout for replay")
        else:
            sub.add_argument("--style", choices=STYLES, default="publication")
        sub.add_argument("--style-file", type=Path, help="optional Matplotlib style overrides")
        sub.add_argument("--formats", nargs="+", choices=FORMATS, default=FORMATS)
        sub.add_argument("--size", nargs=2, type=float, metavar=("WIDTH", "HEIGHT"),
                         help="figure size in inches (new gel layouts size from content by default)")
        sub.add_argument("--dpi", type=int, default=600)
        sub.add_argument("--font", default="Arial")

    for name in ("plot", "gel", "gel-render", "gel-preview"):
        commands.choices[name].add_argument("--mode", choices=("fast", "standard", "publication"),
                                           default="fast", help="review depth, independent of style and explicit exports")
    for name in ("plot", "gel", "gel-render"):
        commands.choices[name].add_argument("--open-inkscape", action="store_true",
            help="also export SVG if needed and open it in Inkscape after successful checks")
    args = parser.parse_args()
    if getattr(args, "open_inkscape", False) and hasattr(args, "formats") and "svg" not in args.formats:
        args.formats = [*args.formats, "svg"]
    if args.command == "env":
        report = {tool: probe(tool) for tool in args.only}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if all(entry["ok"] for entry in report.values()) else 1
    if args.command in ("gel-render", "gel-preview"):
        if args.command == "gel-render":
            from gel_workflow import run
        else:
            from gel_preview import run
        try:
            run(args, sys.modules[__name__])
            open_svg(args)
        except (OSError, ValueError, RuntimeError) as exc:
            parser.exit(2, f"scientific-figure: {exc}\n")
        return 0
    if args.command == "gel" and not (args.gel_style or args.style or args.style_file):
        args.gel_style = "dark-premium"
    if not getattr(args, "gel_style", None):
        args.style = args.style or "publication"
        args.size = args.size or (5.6, 3.8)
    try:
        produce(args)
        open_svg(args)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"scientific-figure: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
