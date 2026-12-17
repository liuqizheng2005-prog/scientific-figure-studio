"""Replay a source-checked gel annotation project without running detection."""
from copy import deepcopy
import hashlib
from importlib.metadata import version
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import sys
import warnings

import matplotlib as mpl

mpl.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.ft2font import FT2Font

from gel_coordinates import raw_rectangle, transforms
from gel_layout import paint, plan, prepare_image


COORDINATE_SPACES = {
    "origin": "upper-left, x right, y down",
    "raw": "decoded original image pixel edges",
    "oriented": "image pixel edges after clockwise rotation, before crop",
    "crop": "oriented image pixel edges relative to the crop upper-left",
    "canvas": "physical points from the final page upper-left",
    "annotations": "oriented",
}


def keyed(item, allowed, subject):
    if not isinstance(item, dict) or set(item) - set(allowed):
        raise ValueError(f"Unknown {subject} settings")
    return item


def nonblank(value, key):
    if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
        raise ValueError(f"{key} requires non-empty single-line text")
    return value.strip()


def number(value, key, minimum):
    if type(value) not in (int, float) or not isfinite(value) or value < minimum:
        raise ValueError(f"{key} must be at least {minimum}")
    return value


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def metadata_sources(inputs):
    return [{"path": str(path), "sha256": hashlib.sha256(data).hexdigest()} for path, data in inputs.items()]


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def settings(config, styles):
    keyed(config, ("schema_version", "data_kind", "panels", "appearance", "layout", "export", "coordinates"), "project")
    if config.get("schema_version") != 1 or type(config.get("schema_version")) is not int:
        raise ValueError("Gel project schema_version must be 1")
    if config.get("data_kind") not in ("simulated", "experimental"):
        raise ValueError("Set data_kind to simulated or experimental")
    if config.get("coordinates", COORDINATE_SPACES) != COORDINATE_SPACES:
        raise ValueError("Annotation coordinates must use the oriented image before crop")
    config["coordinates"] = COORDINATE_SPACES
    appearance = keyed(config.get("appearance", {}), ("style", "font", "colors", "padding_pt"), "appearance")
    style = appearance.get("style", "dark-premium")
    if not isinstance(style, str) or style not in styles:
        raise ValueError("Unknown gel style")
    colors = keyed(appearance.get("colors", {}), ("canvas", "text", "secondary", "guide", "guide_on_gel", "groups"),
                   "appearance.colors")
    for key, value in colors.items():
        candidates = value if key == "groups" else [value]
        if not isinstance(candidates, list) or any(not isinstance(c, str) for c in candidates):
            raise ValueError("Colors require Matplotlib color strings; groups is an array")
        for color in candidates:
            if to_rgba(color)[3] != 1:
                raise ValueError("Gel palette colors must be opaque")
    theme = dict(styles[style], **colors)
    theme["padding_pt"] = number(appearance.get("padding_pt", theme["padding_pt"]), "padding_pt", 4)
    font = nonblank(appearance.get("font", "Arial"), "font")
    layout = keyed(config.get("layout", {}), ("columns", "panel_gap_pt", "margin_pt", "size_inches"), "layout")
    columns = layout.get("columns", 1)
    if type(columns) is not int or columns < 1:
        raise ValueError("columns must be a positive integer")
    gap = number(layout.get("panel_gap_pt", 12), "panel_gap_pt", 0)
    margin = number(layout.get("margin_pt", 0), "margin_pt", 0)
    size = layout.get("size_inches")
    if size is not None:
        if not isinstance(size, list) or len(size) != 2:
            raise ValueError("size_inches is [width, height]")
        size = [number(value, "size_inches", 0.1) for value in size]
    export = keyed(config.get("export", {}), ("formats", "dpi"), "export")
    formats = export.get("formats", ["png", "svg", "pdf"])
    if (not isinstance(formats, list) or not formats or any(fmt not in ("png", "svg", "pdf") for fmt in formats)
            or len(set(formats)) != len(formats)):
        raise ValueError("Choose distinct export formats from png, svg and pdf")
    dpi = export.get("dpi", 600)
    if type(dpi) is not int or dpi < 1:
        raise ValueError("dpi must be a positive integer")
    config["appearance"] = dict(style=style, font=font, colors=colors, padding_pt=theme["padding_pt"])
    config["layout"] = dict(columns=columns, panel_gap_pt=gap, margin_pt=margin, size_inches=size)
    config["export"] = dict(formats=formats, dpi=dpi)
    return theme


def source_panels(config_path, config, inputs):
    panels = config.get("panels")
    if not isinstance(panels, list) or not panels:
        raise ValueError("Provide one or more gel panels")
    prepared = []
    ids = set()
    for panel in panels:
        keyed(panel, ("id", "source", "source_label", "title", "image", "lanes", "expected",
                      "ladder_ticks", "groups", "well_rows"), "panel")
        name = nonblank(panel.get("id"), "panel id")
        if name in ids:
            raise ValueError("Panel IDs must be unique")
        ids.add(name)
        src = keyed(panel.get("source"), ("path", "sha256"), "panel.source")
        source_path = (config_path.parent / nonblank(src.get("path"), "source path")).resolve(strict=True)
        if source_path not in inputs:
            inputs[source_path] = source_path.read_bytes()
        source = inputs[source_path]
        digest = hashlib.sha256(source).hexdigest()
        if "sha256" in src and src["sha256"] != digest:
            raise ValueError(f"Panel {name} source SHA-256 mismatch")
        panel["source"] = dict(path=str(source_path), sha256=digest)
        if "source_label" in panel:
            nonblank(panel["source_label"], "source label")
        image_options = panel.get("image", {})
        pixels, geom = prepare_image(source, image_options)
        panel["image"] = dict(image_options, rotate_clockwise=geom["rotate_clockwise"],
                              crop=geom["crop_px"], display=geom["display"],
                              levels=geom["display_input_levels"])
        transform = transforms(geom["source_size_px"], geom["rotate_clockwise"], geom["crop_px"], None)
        region = raw_rectangle(transform, geom["crop_px"])
        if any(old["source"]["sha256"] == digest and overlaps(region, old_region)
               for old, _, old_region in prepared):
            raise ValueError("Panels from one source must use non-overlapping image regions")
        # Keep the prepared pixels for layout. Row-specific clipping must still
        # be measured on each row if a display transform clipped any samples.
        prepared.append((panel, (source, pixels, geom), region))
    return prepared


def sections(panel):
    base = {k: panel[k] for k in ("title", "image", "lanes", "groups", "expected", "ladder_ticks") if k in panel}
    if "well_rows" not in panel:
        return [(None, base)]
    if set(base) - {"title", "image"}:
        raise ValueError("For well_rows, supply lanes and annotations inside each row")
    rows = panel["well_rows"]
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("well_rows requires at least two adjacent row regions")
    x0, y0, x1, y1 = base["image"]["crop"]
    items, seen = [], set()
    for row in rows:
        keyed(row, ("id", "y", "title", "lanes", "groups", "expected", "ladder_ticks"), "well row")
        name = nonblank(row.get("id"), "well row id")
        if name in seen:
            raise ValueError("Well row IDs must be distinct within a panel")
        seen.add(name)
        ys = row.get("y")
        if (not isinstance(ys, list) or len(ys) != 2 or any(type(value) is not int for value in ys)
                or ys[0] != y0 or not y0 < ys[1] <= y1):
            raise ValueError("Well row regions must partition the crop in ascending y without gaps or overlaps")
        row_config = {k: v for k, v in row.items() if k not in ("id", "y")}
        row_config.setdefault("title", panel.get("title", ""))
        row_config["image"] = dict(base["image"], crop=[x0, y0, x1, ys[1]])
        items.append((name, row_config))
        y0 = ys[1]
    if y0 != y1:
        raise ValueError("Well rows must cover the full height of the panel crop")
    return items


def arrangement(panel_plans, layout):
    columns = min(layout["columns"], len(panel_plans))
    gap = layout["panel_gap_pt"]
    margin = layout["margin_pt"]
    widths = [0] * columns
    height_rows = []
    shapes = []
    for i, plans in enumerate(panel_plans):
        w = max(p[-1]["page_w"] for _, p in plans)
        h = sum(p[-1]["page_h"] for _, p in plans) + gap * (len(plans) - 1)
        widths[i % columns] = max(widths[i % columns], w)
        if i % columns == 0:
            height_rows.append(0)
        height_rows[-1] = max(height_rows[-1], h)
        shapes.append((w, h))
    content_w = sum(widths) + gap * (columns - 1)
    content_h = sum(height_rows) + gap * (len(height_rows) - 1)
    page_w, page_h = content_w + 2 * margin, content_h + 2 * margin
    if layout["size_inches"] is not None:
        width, height = (x * 72 for x in layout["size_inches"])
        if width + .001 < page_w or height + .001 < page_h:
            raise ValueError("The requested canvas is too small for the assembled panels")
        page_w, page_h = width, height
    origins = []
    for i, (w, _) in enumerate(shapes):
        r, c = divmod(i, columns)
        origins.append(((page_w - content_w) / 2 + sum(widths[:c]) + c * gap + (widths[c] - w) / 2,
                        (page_h - content_h) / 2 + sum(height_rows[:r]) + r * gap, w))
    return (page_w / 72, page_h / 72), origins


def prepare_layout(fig, panel, prepared_source, section_list, theme, size, simulated, composite):
    source, pixels, geom = prepared_source
    descriptions = []
    for row_id, annotations in section_list:
        names = [panel["id"]]
        if row_id:
            names.append(row_id)
        if composite:
            names.append(panel.get("source_label", Path(panel["source"]["path"]).name))
        descriptions.append((row_id, annotations, " · ".join(names) if composite else ""))
    plans = []
    for row_id, annotations, caption in descriptions:
        prepared = (pixels, geom)
        if row_id is not None:
            crop = annotations["image"]["crop"]
            if geom["clipped_channel_samples_below"] or geom["clipped_channel_samples_above"]:
                prepared = None  # preserve exact row-level counts
            else:
                start = crop[1] - geom["crop_px"][1]
                height = crop[3] - crop[1]
                prepared = (pixels[start:start + height], dict(geom, crop_px=crop, height_px=height))
        plans.append((row_id, plan(fig, source, annotations, theme, size, simulated, caption, prepared=prepared)))
    if len(plans) == 1:
        return plans

    # Rows from the same source use a common horizontal origin and pixel scale.
    shared = max(p[-1]["scale"] for _, p in plans)
    for i, (row_id, annotations, caption) in enumerate(descriptions):
        if plans[i][1][-1]["scale"] != shared:
            plans[i] = (row_id, plan(fig, source, annotations, theme, None, simulated, caption, shared_scale=shared,
                                     prepared=plans[i][1][:2]))
    panel_width = plans[0][1][1]["width_px"] * shared
    layouts = [p[-1] for _, p in plans]
    left = max(layout["left"] for layout in layouts)
    right = max(layout["page_w"] - layout["left"] - panel_width for layout in layouts)
    for layout in layouts:
        layout.update(left=left, page_w=left + panel_width + right)
    return plans


def run(args, api):
    config_path = args.config.expanduser().resolve(strict=True)
    target = args.output.expanduser()
    target = target.parent.resolve(strict=True) / target.name
    style_path = api.ROOT / "assets" / "gel-styles.json"
    inputs = {config_path: config_path.read_bytes(), style_path: style_path.read_bytes()}
    config = api.read_config(inputs[config_path])
    theme = settings(config, api.read_config(inputs[style_path]))
    if args.open_inkscape and "svg" not in config["export"]["formats"]:
        config["export"]["formats"].append("svg")
    prepared = source_panels(config_path, config, inputs)
    split = [sections(panel) for panel, _, _ in prepared]
    composite = sum(map(len, split)) > 1
    font = config["appearance"]["font"]
    try:
        resolved = font_manager.findfont(font_manager.FontProperties(family=[font]), fallback_to_default=False)
    except ValueError:
        resolved = font_manager.findfont(font_manager.FontProperties(family=["DejaVu Sans"]))
    actual_font = FT2Font(resolved).family_name
    display_size = config["layout"]["size_inches"]
    single_size = None
    if display_size and not composite:
        extra = 2 * config["layout"]["margin_pt"] / 72
        single_size = [x - extra for x in display_size]
    rc = {"font.family": [actual_font], "figure.facecolor": theme["canvas"], "axes.facecolor": theme["canvas"],
          "savefig.facecolor": theme["canvas"], "savefig.transparent": False, "svg.fonttype": "none", "pdf.fonttype": 42,
          "pdf.use14corefonts": False, "text.parse_math": False, "text.usetex": False}
    with api.fresh_output(target), mpl.rc_context(rc), warnings.catch_warnings(record=True) as emitted:
        warnings.simplefilter("always")
        fig = plt.figure(layout="none")
        try:
            panel_plans = [
                prepare_layout(fig, panel, source, section_list, theme, single_size,
                               config["data_kind"] == "simulated", composite)
                for (panel, source, _), section_list in zip(prepared, split)
            ]
            size, origins = arrangement(panel_plans, config["layout"])
            fig.set_size_inches(*size)
            geometry, labels = [], []
            for i, ((panel, _, _), plans, (left, top, w)) in enumerate(zip(prepared, panel_plans, origins), 1):
                for j, (row_id, section) in enumerate(plans, 1):
                    layout = section[-1]
                    origin = (left + (w - layout["page_w"]) / 2, top)
                    details, artists = paint(fig, section, theme, origin, f"panel-{i}-row-{j}", composite)
                    labels.extend(artists)
                    geom = transforms(details["source_size_px"], details["rotate_clockwise"],
                                      details["crop_px"], details["crop_to_canvas_pt"])
                    geometry.append(dict(panel=panel["id"], well_row=row_id, source=panel["source"],
                                         display=details, coordinates=geom,
                                         raw_rectangle_px=raw_rectangle(geom, details["crop_px"])))
                    top += layout["page_h"] + config["layout"]["panel_gap_pt"]
            label_count = api.verify_layout(fig, labels)
            export = config["export"]
            svg = api.save_exports(target, export["formats"], fig, export["dpi"], "annotated_gel", gel=True)
            qa = api.verify_exports(target, export["formats"], fig, export["dpi"], stem="annotated_gel", mode=args.mode, svg_result=svg)
            if args.mode != "fast" and "svg" in qa and qa["svg"]["embedded_images"] != len(geometry):
                raise ValueError("SVG image count differs from gel region count")
            if args.mode == "publication":
                qa["publication"]["native_ppi"] = [
                    round(72 / item["display"]["crop_to_canvas_pt"][0], 2) for item in geometry
                ]
        finally:
            plt.close(fig)

        messages = list(dict.fromkeys(str(item.message) for item in emitted))
        missing_glyphs = [message for message in messages if "Glyph " in message and "missing" in message]
        if missing_glyphs:
            raise ValueError(f"Choose a font that covers all annotation characters. {missing_glyphs[0]}")
        for path, data in inputs.items():
            if path.read_bytes() != data:
                raise ValueError(f"Input changed during export: {path}")
        saved = deepcopy(config)
        for panel in saved["panels"]:
            source = Path(panel["source"]["path"])
            if source.is_relative_to(target.parent):
                panel["source"]["path"] = os.path.relpath(source, target)
        write_json(target / "annotation_config.json", saved)
        provenance = target / "provenance"
        (provenance / "scripts").mkdir(parents=True)
        (provenance / "assets").mkdir()
        for name in ("run", "figure.py", "environment.py", "gel_workflow.py", "gel_coordinates.py", "gel_layout.py", "gel.py"):
            shutil.copy2(api.ROOT / "scripts" / name, provenance / "scripts" / name)
        if "svg" in export["formats"]:
            shutil.copy2(api.ROOT / "scripts" / "svg_layers.py", provenance / "scripts" / "svg_layers.py")
        (provenance / "assets" / "gel-styles.json").write_bytes(inputs[style_path])
        (provenance / "input-config.json").write_bytes(inputs[config_path])
        log = [
            "# Gel processing log", "", f"Scientific Figure {api.VERSION} · {config['data_kind']}", "",
            f"Canvas {size[0]:.3f} × {size[1]:.3f} inches. {theme['name']} and {actual_font}.",
            "The annotation layer was rendered from the saved coordinates. Candidate detection was not run.",
            "Expected product sizes are header annotations. Marker ticks use coordinates recorded in the JSON.",
            "",
        ]
        for section in geometry:
            d, src = section["display"], section["source"]
            title = " / ".join(filter(None, [section["panel"], section["well_row"]]))
            log.extend([
                f"## {title}", "", f"- Source `{src['path']}`",
                f"- SHA-256 `{src['sha256']}`",
                f"- Clockwise rotation {d['rotate_clockwise']}°. Oriented crop `{d['crop_px']}`.",
                f"- Display {d['display']}. Input levels {d['display_input_levels']}. "
                f"Clipped channel samples below/above {d['clipped_channel_samples_below']}/{d['clipped_channel_samples_above']}.",
                f"- Source-to-canvas transforms and output hashes are in `manifest.json`.", "",
            ])
        (target / "processing_log.md").write_text("\n".join(log) + "\n", encoding="utf-8")
        write_json(target / "manifest.json", {
            "version": api.VERSION, "mode": args.mode, "command": "gel-render", "data_kind": config["data_kind"],
            "python": sys.executable, "packages": {p: version(p) for p in ("matplotlib", "numpy", "Pillow")},
            "style": theme, "font": dict(requested=font, actual=actual_font, path=resolved),
            "size_inches": size, "sections": geometry, "sources": metadata_sources(inputs),
            "quality_checks": dict(qa, text_in_canvas=label_count, sections=len(geometry)),
            "warnings": messages,
            "files_sha256": {str(p.relative_to(target)): api.sha(p.read_bytes())
                             for p in sorted(target.rglob("*")) if p.is_file()},
        })
    print(target)
