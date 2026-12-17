"""Overlay supplied gel annotations outside the original image area."""
from io import BytesIO
from math import isfinite

import numpy as np
from PIL import Image


def coordinate(item, key, limit):
    value = item.get(key)
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value < limit:
        raise ValueError(f"Gel coordinate {key} must be in [0, {limit})")
    return value


def label(item, key):
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Gel annotation requires {key} text")
    return value.strip()


def build(fig, source, config):
    if set(config) - {"lanes", "ladder_ticks", "expected", "title"}:
        raise ValueError("Unknown gel settings")
    lanes = config.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        raise ValueError("Provide at least one lane")
    with Image.open(BytesIO(source)) as image:
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Select a single frame with Fiji and document that derivative")
        dims = image.size
        mode = image.mode
        format_name = image.format
        if mode not in ("L", "I;16", "I;16B", "I;16L", "RGB", "RGBA"):
            raise ValueError(f"Unsupported image mode {mode}; use an appropriate Fiji derivative")
        if image.getexif().get(274, 1) != 1:
            raise ValueError("Normalize EXIF orientation in a documented derivative before measuring coordinates")
        pixels = np.asarray(image)

    w, h = dims
    ax = fig.subplots()
    ax.set_axis_off()
    options = {}
    if pixels.ndim == 2:
        options = dict(cmap="gray", vmin=0, vmax=255 if mode == "L" else 65535)
    ax.imshow(pixels, extent=(0, w, h, 0), interpolation="none", aspect="equal", **options)
    labels = []
    lanes_by_name = {}
    lane_y = -0.04 * h
    for lane in lanes:
        if not isinstance(lane, dict) or set(lane) - {"x", "label", "primer", "template", "role"}:
            raise ValueError("Each lane accepts x, label, primer, template, and role")
        x = coordinate(lane, "x", w)
        name = label(lane, "label")
        role = lane.get("role", "sample")
        if role not in ("sample", "ladder") or name in lanes_by_name:
            raise ValueError("Lane labels must be unique and role must be sample or ladder")
        if x in {item[0] for item in lanes_by_name.values()}:
            raise ValueError("Lane x positions must be unique")
        lanes_by_name[name] = (x, role)
        parts = [name + (" (Ladder)" if role == "ladder" else "")]
        for field in ("primer", "template"):
            if field in lane:
                parts.append(f"{field.capitalize()}: {label(lane, field)}")
        labels.append(ax.text(x, lane_y, "\n".join(parts), ha="center", va="bottom",
                              clip_on=False, fontsize="small"))

        layer = "marker" if role == "ladder" else "headers"
        labels[-1].set_gid(f"sf-{layer}-{len(labels)}")

    ticks = config.get("ladder_ticks", [])
    expected = config.get("expected", [])
    if not isinstance(ticks, list) or not isinstance(expected, list):
        raise ValueError("ladder_ticks and expected must be arrays")
    ladder_positions = [x for x, role in lanes_by_name.values() if role == "ladder"]
    if ticks and len({x > w / 2 for x in ladder_positions}) != len(ladder_positions):
        raise ValueError("Aligned size labels support one ladder per half of the image")
    offset = 0.025 * w
    for tick in ticks:
        if not isinstance(tick, dict) or set(tick) != {"lane", "y", "label"}:
            raise ValueError("A ladder tick requires lane, y, and label")
        lane_name = label(tick, "lane")
        if lanes_by_name.get(lane_name, (None, None))[1] != "ladder":
            raise ValueError("A ladder tick must reference a declared ladder lane")
        x = lanes_by_name[lane_name][0]
        y = coordinate(tick, "y", h)
        right_side = x > w / 2
        start, stop = (w, w + offset) if right_side else (0, -offset)
        ax.plot([start, stop], [y, y], color="#222222", linewidth=0.75, clip_on=False)
        labels.append(ax.text(stop + (offset if right_side else -offset), y, label(tick, "label"),
                              va="center", ha="left" if right_side else "right",
                              clip_on=False, fontsize="small"))

        labels[-1].set_gid(f"sf-marker-{len(labels)}")

    expectations = []
    for item in expected:
        if not isinstance(item, dict) or set(item) != {"lane", "label"}:
            raise ValueError("An expected band requires lane and label")
        lane_name = label(item, "lane")
        if lanes_by_name.get(lane_name, (None, None))[1] != "sample":
            raise ValueError("An expected band must reference a sample lane")
        expectations.append(f"{lane_name}: {label(item, 'label')}")
    if expectations:
        labels.append(fig.supxlabel("Expected bands\n" + "\n".join(expectations),
                                    fontsize="small"))

        labels[-1].set_gid("sf-headers-expected")

    title = config.get("title", "")
    if not isinstance(title, str):
        raise ValueError("title must be a string")
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    details = dict(width_px=w, height_px=h, source_mode=mode, source_format=format_name,
                   grayscale_display_range=([options["vmin"], options["vmax"]] if options else None),
                   expected_bands_are_annotations=True)
    return details, labels
