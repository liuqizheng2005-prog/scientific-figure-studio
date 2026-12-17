"""Propose observable gel coordinates for manual review."""
from importlib.metadata import version
from pathlib import Path
import shutil
import sys

import matplotlib as mpl

mpl.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.signal import find_peaks, peak_widths

from gel_coordinates import apply, inverse, transforms
from gel_layout import prepare_image
from gel_workflow import write_json


def analysis_plane(rgb):
    luminance = rgb @ np.array([.299, .587, .114])
    return .55 * luminance + .45 * rgb[:, :, 1]


def components(response):
    height, width = response.shape
    local = response - ndi.gaussian_filter(response, 9)
    cutoff = max(9, float(np.percentile(local, 98.8)) * .58)
    mask = ndi.binary_closing(local > cutoff, structure=np.ones((2, 3)))
    labels, _ = ndi.label(mask)
    boxes = []
    for s in ndi.find_objects(labels):
        if s is None:
            continue
        y, x = s
        w, h = x.stop - x.start, y.stop - y.start
        if 4 <= w <= width * .32 and 2 <= h <= height * .13 and w >= 1.30 * h:
            boxes.append((x.start, y.start, x.stop, y.stop))
    return boxes


def collect_lanes(boxes):
    lanes = []
    for box in sorted(boxes, key=lambda b: (b[0] + b[2]) / 2):
        center = (box[0] + box[2]) / 2
        if lanes:
            neighbors = lanes[-1]
            center0 = np.median([(a + c) / 2 for a, _, c, _ in neighbors])
            width0 = np.median([c - a for a, _, c, _ in neighbors])
            if abs(center - center0) <= .60 * max(width0, box[2] - box[0]):
                neighbors.append(box)
                continue
        lanes.append([box])
    return lanes


def compare_orientations(response):
    records, scores = [], {}
    for turn in (0, 90, 180, 270):
        rotated = np.rot90(response, -(turn // 90))
        boxes = components(rotated)
        lanes = collect_lanes(boxes)
        strongest = max(lanes, key=len, default=[])
        direction = 0
        if len(strongest) >= 4:
            centers = [(a + b) / 2 for _, a, _, b in strongest]
            span = max(centers) - min(centers)
            if span:
                density_bias = .5 - (np.median(centers) - min(centers)) / span
                # A dense cluster followed by separated bands is only a directional cue.
                direction = 4 * float(density_bias)
        score = len(boxes) + min(6, len(strongest)) / 2 + direction
        scores[turn] = score
        records.append(dict(clockwise=turn, horizontal_components=len(boxes),
                            directional_cue=round(direction, 3), score=round(score, 3)))
    order = sorted(scores, key=scores.get, reverse=True)
    best = order[0]
    if scores[best] < 4 or scores[best] - scores[order[1]] < .40:
        return None, 0 if best==180 else best, records
    return (None if best==180 else best), (0 if best==180 else best), records


def edge_proposal(rgb, boxes):
    height, width = rgb.shape[:2]
    central = [box for box in boxes if width * .12 < (box[0] + box[2]) / 2 < width * .88
               and height * .14 < (box[1] + box[3]) / 2 < height * .86]
    edges = []
    for axis, size in ((0, width), (1, height)):
        if axis == 0:
            strip = rgb[int(.17 * height):max(int(.17 * height) + 1, int(.72 * height))]
        else:
            strip = rgb[:, int(.20 * width):max(int(.20 * width) + 1, int(.86 * width))]
        projection = np.median(strip, axis=axis)
        chroma = projection - projection.mean(axis=1, keepdims=True)
        chroma_edge = ndi.gaussian_filter1d(chroma, 2, axis=0, order=1)
        rgb_edge = ndi.gaussian_filter1d(projection, 2, axis=0, order=1)
        strength = np.linalg.norm(chroma_edge, axis=1) + .20 * np.linalg.norm(rgb_edge, axis=1)
        low = min((box[0 if axis == 0 else 1] for box in central), default=size * .45)
        high = max((box[2 if axis == 0 else 3] for box in central), default=size * .55)
        safety = max(5, int(size * .04))
        intervals = ((max(3, int(size * .085)), min(int(size * .30), int(low) - safety)),
                     (max(int(size * .68), int(high) + safety), min(size - 3, int(.965 * size))))
        for start, stop in intervals:
            if stop <= start:
                edges.append(None)
                continue
            pos = int(np.argmax(strength[start:stop])) + start
            strength_floor = max(.85, float(np.median(strength) * 3))
            edges.append(pos if strength[pos] >= strength_floor else None)
    left, right, top, bottom = edges
    return [left, top, right, bottom]


def peak_profile(values, sigma=1, background=8, sensitivity=1, distance=4):
    smooth = ndi.gaussian_filter1d(values, sigma)
    profile = smooth - ndi.gaussian_filter1d(smooth, background)
    threshold=max(7, float(profile.max())*.17)/sensitivity
    peaks, props=find_peaks(profile, prominence=threshold, distance=distance)
    return smooth,profile,peaks,props


def line_profile(response, lane_boxes):
    _, w = response.shape
    spans = np.array([[a, c] for a, _, c, _ in lane_boxes])
    median_left, median_right = np.median(spans, axis=0)
    center = (median_left + median_right) / 2
    width = max(4, median_right - median_left)
    half = width * .35
    values = np.mean(response[:, max(0, int(center - half)):min(w, int(center + half) + 1)], axis=1)
    smooth,profile,peaks,properties=peak_profile(values)
    widths = peak_widths(profile, peaks, rel_height=.5)[0] if len(peaks) else []
    nearby = [(int(i), float(a), float(b)) for i, a, b in zip(peaks, properties["prominences"], widths)
              if any(y - 4 <= i <= end + 4 for _, y, _, end in lane_boxes)]
    baseline = float(np.median(smooth))
    high_signal = smooth > baseline + max(14, .46 * (float(smooth.max()) - baseline))
    broad = [(reg[0].start, reg[0].stop) for reg in ndi.find_objects(ndi.label(high_signal)[0])
             if reg is not None and reg[0].stop - reg[0].start > max(11, .90 * width)]
    return float(center), [float(median_left), float(median_right)], nearby, broad


def preview_figure(pixels, crop, edges, lanes, status, risks, destination, simulated):
    x0, y0, x1, y1 = crop
    h, w = pixels.shape[:2]
    scale = 6 / max(w, h)
    fig = plt.figure(figsize=(max(w * scale + 1.30, 5.4), h * scale + 1.48), facecolor="#191919")
    page_w, page_h = fig.get_size_inches()
    left = (page_w - w * scale) / 2 + .09
    ax = fig.add_axes((left / page_w, .70 / page_h, w * scale / page_w, h * scale / page_h))
    ax.imshow(pixels, extent=(x0, x1, y1, y0), interpolation="none")
    ax.xaxis.tick_top()
    ax.tick_params(colors="#DCE6E8", labelsize=7)
    ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))
    ax.yaxis.set_major_locator(MaxNLocator(8, integer=True))
    for spine in ax.spines.values():
        spine.set_color("#DCE6E8")
    heading = "SIMULATED DATA · Coordinate Preview" if simulated else "Coordinate Preview"
    fig.text(.5, 1 - .18 / page_h, heading, color="white", fontsize=13, weight="bold", ha="center")
    fig.text(.5, .31 / page_h, status, color="#E5D1AA", fontsize=7.5, ha="center", va="center")
    fig.text(.5, .12 / page_h, risks, color="#E5D1AA", fontsize=6.5, ha="center", va="center")
    full = edges["oriented_px"]
    if all(v is not None for v in full):
        ax.add_patch(Rectangle((full[0], full[1]), full[2] - full[0], full[3] - full[1],
                               fill=False, edgecolor="#FBD077", linestyle=":", linewidth=1.4))
    for lane in lanes:
        center, span = lane["oriented_x_px"], lane["oriented_span_px"]
        if not x0 <= center <= x1:
            continue
        color = "#91EBF4" if lane["possible_marker"] else "#EEE1AE"
        ax.axvline(center, color=color, linestyle="--", linewidth=.65, alpha=.85)
        label = lane["id"] + (" M?" if lane["possible_marker"] else "")
        ax.annotate(label, (center, y0 + .022 * h), ha="center", color="#111111", fontsize=7,
                    bbox={"facecolor": color, "edgecolor": "none", "pad": 1.4}, clip_on=True)
        for region in lane["diagnostic_regions"]:
            top, bottom = region["oriented_y_range_px"]
            if y0 <= top and bottom <= y1:
                ax.add_patch(Rectangle((span[0], top), span[1] - span[0], bottom - top,
                                       fill=False, linewidth=.8, linestyle=":", edgecolor="#FBD077"))
        last_label = -np.inf
        for band in lane["bands"]:
            y = band["oriented_y_px"]
            if y0 <= y <= y1:
                ax.plot(span, [y, y], color=color, alpha=.9, linewidth=.8)
                ax.plot([center], [y], "o", color=color, markersize=3.1,
                        markerfacecolor="none" if band["flags"] else color)
                if lane["possible_marker"] and y - last_label >= .021 * h and span[1] < x1:
                    ax.annotate(f"{band['id']} · {y:.0f}", (span[1], y), xytext=(3, 0),
                                textcoords="offset points", va="center", color=color, fontsize=6,
                                bbox={"facecolor": "#191919", "alpha": .75, "edgecolor": "none", "pad": .5},
                                clip_on=True)
                    last_label = y
    if not lanes:
        ax.text(.5, .96, "Review manually", transform=ax.transAxes, ha="center",
                bbox={"facecolor": "#E5D1AA", "edgecolor": "none", "pad": 3})
    ax.set(xlim=(x0, x1), ylim=(y1, y0))
    fig.savefig(destination, dpi=150)
    plt.close(fig)
    return [scale * 72, 0, left * 72, 0, scale * 72, (page_h - .70 - h * scale) * 72]


def detect(original, rotate=None, *, filter_edges=True):
    h0, w0 = original.shape[:2]
    resize = min(1, 700 / max(h0, w0))
    small = (max(1, round(w0 * resize)), max(1, round(h0 * resize)))
    downsample = Image.fromarray(original[:, :, :3]).resize(small, Image.Resampling.BOX)
    small_rgb = np.asarray(downsample, dtype=float)
    response = analysis_plane(small_rgb)
    suggested, best, orientations = compare_orientations(response)
    rotation = rotate if rotate is not None else best
    oriented = np.rot90(original, -(rotation // 90))
    full_h, full_w = oriented.shape[:2]
    detected = np.rot90(response, -(rotation // 90))
    sy, sx = full_h / detected.shape[0], full_w / detected.shape[1]
    boxes = components(detected)
    edge_px = edge_proposal(np.rot90(small_rgb, -(rotation // 90)), boxes)
    edges = [round(value * (sx if i % 2 == 0 else sy)) if value is not None else None
             for i, value in enumerate(edge_px)]
    warnings = []
    if suggested is None:
        warnings.append("Orientation has low confidence. Review wells and set --rotate manually.")
    else:
        warnings.append("The rotation suggestion uses horizontal signal and band spacing cues. Verify the well side.")
    if any(x is None for x in edges):
        warnings.append("One or more gel edges are low confidence. Full-frame preview is retained unless a manual crop is supplied.")
    else:
        warnings.append("Dashed boundary is a gradient-based candidate. Verify every well and band before using it as a crop.")
    lanes = []
    for a, b in (((0, 2), (1, 3)) if filter_edges else ()):
        boxes = [box for box in boxes if (edge_px[a] is None or (box[a] + box[b]) / 2 >= edge_px[a])
                 and (edge_px[b] is None or (box[a] + box[b]) / 2 <= edge_px[b])]
    for lane_boxes in collect_lanes(boxes):
        x, span, peaks, broad = line_profile(detected, lane_boxes)
        if not peaks:
            continue
        full_span = [round(v * sx, 2) for v in span]
        bands = []
        for j, (y, prominence, width) in enumerate(peaks, 1):
            roi = oriented[max(0, int((y - width / 2) * sy)):min(full_h, int((y + width / 2 + 1) * sy)),
                           max(0, int(full_span[0])):min(full_w, round(full_span[1])), :3]
            flags = []
            if edges[1] is not None and (y + .5) * sy < edges[1] + .068 * ((edges[3] or full_h) - edges[1]):
                flags.append("possible_well_or_edge")
            if roi.size:
                if np.mean(np.max(roi, axis=2) >= 251) > .06:
                    flags.append("possible_saturation")
                spread = np.ptp(roi.astype("int16"), axis=2)
                if np.mean((np.mean(roi, axis=2) > 200) & (spread < 28)) > .18:
                    flags.append("possible_reflection_or_white_highlight")
            if width > max(7, (span[1] - span[0]) * .58) or any(
                abs(y - other[0]) <= (width + other[2]) / 2 + 2 for other in peaks if other[0] != y
            ):
                flags.append("possible_fusion_or_broad_band")
            bands.append(dict(id=f"B{j}", oriented_y_px=round((y + .5) * sy, 2),
                              confidence="low" if flags or prominence < 12 else "candidate", flags=flags))
        lanes.append(dict(id=f"L{len(lanes) + 1}", oriented_x_px=round(x * sx, 2), oriented_span_px=full_span,
                          confidence="low" if len(lane_boxes) < 2 or all(b["flags"] for b in bands) else "candidate",
                          possible_marker=False, bands=bands, diagnostic_regions=[
                              dict(oriented_y_range_px=[round(a * sy, 2), round(b * sy, 2)],
                                   flag="possible_fusion_or_broad_band") for a, b in broad
                          ]))
    # Rank potential Marker lanes by distinct detected peaks, without assigning identity.
    for lane in lanes:
        ys=[b['oriented_y_px'] for b in lane['bands'] if 'possible_well_or_edge' not in b['flags']]
        lane['possible_marker']=bool(len(ys)>=4 and np.ptp(ys)>=.18*full_h and
                                     np.std(np.diff(ys))<np.mean(np.diff(ys))*1.25)
    if not lanes:
        warnings.append("No reliable signal-based lane candidates were located.")
    all_flags = {flag for lane in lanes for band in lane["bands"] for flag in band["flags"]}
    all_flags.update(region["flag"] for lane in lanes for region in lane["diagnostic_regions"])
    if np.mean(np.max(original[:, :, :3], axis=2) >= 251) > .01:
        all_flags.add("possible_saturation")
    warnings.extend(sorted(all_flags))
    warnings.append("Empty wells can be missed. No lane identity, Marker model or bp value is inferred.")
    return oriented, suggested, rotation, orientations, edges, lanes, warnings, all_flags


def run(args, api):
    source_path = args.input.expanduser().resolve(strict=True)
    source = source_path.read_bytes()
    target = args.output.expanduser()
    target = target.parent.resolve(strict=True) / target.name
    original, geom0 = prepare_image(source, {})
    oriented, suggested, rotation, orientations, edges, lanes, warnings, all_flags = detect(original, args.rotate)
    full_h, full_w = oriented.shape[:2]
    crop = args.crop or [0, 0, full_w, full_h]
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= full_w and 0 <= y0 < y1 <= full_h):
        raise ValueError("Crop must be [left, top, right, bottom] inside the rotated image")
    pixels = oriented[y0:y1, x0:x1]
    with api.fresh_output(target):
        subtitle = f"Oriented image px | {rotation}° clockwise | Candidates only"
        if suggested is None and args.rotate is None:
            subtitle += " | Review orientation"
        risks = ", ".join(text for flag, text in (
            ("possible_saturation", "saturation"),
            ("possible_reflection_or_white_highlight", "reflection"),
            ("possible_fusion_or_broad_band", "fused/broad signal"),
            ("possible_well_or_edge", "well/edge"),
        ) if flag in all_flags)
        risk_text = f"Possible {risks} · Check flagged or hollow marks" if risks else "Verify wells, lane positions and boundaries"
        matrix = preview_figure(pixels, crop, {"oriented_px": edges}, lanes, subtitle, risk_text,
                                target / "coordinate_preview.png", args.data_kind == "simulated")
        if args.mode != "fast":
            with Image.open(target / "coordinate_preview.png") as preview:
                preview.load()
        geom = transforms(geom0["source_size_px"], rotation, crop, matrix)
        unrotate = inverse(geom["raw_to_oriented_px"])
        for lane in lanes:
            for band in lane["bands"]:
                point = [lane["oriented_x_px"], band["oriented_y_px"]]
                band["raw_xy_px"] = [round(v, 2) for v in apply(unrotate, point)]
                band["crop_xy_px"] = apply(geom["oriented_to_crop_px"], point)
                band["canvas_xy_pt"] = apply(geom["crop_to_canvas_pt"], band["crop_xy_px"])
        if source_path.read_bytes() != source:
            raise ValueError("Source changed during preview generation")
        write_json(target / "coordinate_candidates.json", {
            "version": api.VERSION, "mode": args.mode, "source": {"path": str(source_path), "sha256": api.sha(source)},
            "data_kind": args.data_kind or "unspecified",
            "status": "unreviewed_candidates", "rotation": {"suggested_clockwise": suggested,
                "preview_clockwise": rotation, "manual_override": args.rotate is not None, "scores": orientations},
            "preview_crop_px": crop, "coordinates": geom,
            "boundary_candidate": {"oriented_px": edges, "confidence": "low" if None in edges else "candidate"},
            "lanes": lanes, "warnings": warnings, "python": sys.executable,
            "packages": {p: version(p) for p in ("matplotlib", "numpy", "Pillow", "scipy")},
            "files_sha256": {"coordinate_preview.png": api.sha((target / "coordinate_preview.png").read_bytes())},
        })
        (target / "provenance").mkdir()
        for name in ("figure.py", "gel_preview.py", "gel_coordinates.py", "gel_layout.py", "gel.py", "gel_workflow.py",
                     "environment.py", "run"):
            shutil.copy2(api.ROOT / "scripts" / name, target / "provenance" / name)
    print(target)
