"""Lay out an annotated gel using source-pixel anchors and measured typography."""
from collections import defaultdict
from io import BytesIO
import re

import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from PIL import Image

from gel import coordinate, label


def positive_bp(value):
    if type(value) is not int or value < 1:
        raise ValueError("Expected an integer bp value greater than zero")
    return value


def prepare_image(source, options, *, roi_only=False):
    if not isinstance(options, dict) or set(options) - {"rotate_clockwise", "crop", "display", "levels"}:
        raise ValueError("Image accepts rotate_clockwise, crop, display and levels")
    rotations = {0: None, 90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                 270: Image.Transpose.ROTATE_90}
    rotation = options.get("rotate_clockwise", 0)
    from gel_coordinates import rotation_frame, inverse
    if type(rotation) not in (int,float) or not np.isfinite(rotation) or abs(rotation)>360:
        raise ValueError("Invalid rotation")
    rotation=round(rotation,1)%360
    with Image.open(BytesIO(source)) as image:
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Select a single frame with Fiji and document that derivative")
        if image.getexif().get(274, 1) != 1:
            raise ValueError("Normalize EXIF orientation in a documented derivative before measuring coordinates")
        if image.mode not in ("L", "I;16", "I;16B", "I;16L", "RGB", "RGBA"):
            raise ValueError(f"Unsupported image mode {image.mode}; use an appropriate Fiji derivative")
        original = dict(source_mode=image.mode, source_format=image.format, source_size_px=image.size)
        size,matrix=rotation_frame(image.size,rotation)
        if size[0]*size[1]>80000000 and rotation not in rotations:
            raise ValueError("Rotated image exceeds the display limit")
        window = options.get('crop') if roi_only and rotation not in rotations else None
        if window and (len(window)!=4 or not all(type(i)==int for i in window)
                       or not 0<=window[0]<window[2]<=size[0] or not 0<=window[1]<window[3]<=size[1]):
            raise ValueError("Invalid analysis window")
        if rotation not in rotations:
            if image.mode.startswith('I;16'):
                image=image.convert('F')
            target,back=size,inverse(matrix)
            if window:
                # Sample only the requested rectangle in the same rigid frame.
                x,y,right,bottom=window
                target=(right-x,bottom-y)
                back[2]+=x*back[0]+y*back[1]
                back[5]+=x*back[3]+y*back[4]
            image=image.transform(target, Image.Transform.AFFINE, back,
                                  resample=Image.Resampling.BICUBIC)
            if image.mode=='F':
                image=Image.fromarray(np.rint(np.clip(np.asarray(image),0,65535)).astype("uint16"))
        elif rotation:
            image = image.transpose(rotations[rotation])
        original.update(rotation_center=[v/2 for v in original['source_size_px']],
                        rotation_matrix=matrix, interpolation='exact' if rotation in rotations else 'bicubic')
        oriented_size = size
        crop = options.get("crop", [0, 0, *image.size])
        if (not isinstance(crop, list) or len(crop) != 4 or any(type(v) is not int for v in crop)
                or not 0 <= crop[0] < crop[2] <= oriented_size[0]
                or not 0 <= crop[1] < crop[3] <= oriented_size[1]):
            raise ValueError("Crop must be [left, top, right, bottom] inside the rotated image")
        if not window:
            image = image.crop(crop)
        display = options.get("display", "native")
        if display not in ("native", "grayscale"):
            raise ValueError("Display must be native or grayscale")
        alpha = np.array(image.getchannel("A")) if image.mode == "RGBA" else None
        if display == "grayscale" and image.mode in ("RGB", "RGBA"):
            image = image.convert("L")
        pixels = np.array(image)

    maximum = 65535 if pixels.dtype.itemsize == 2 else 255
    levels = options.get("levels", [0, maximum])
    if (not isinstance(levels, list) or len(levels) != 2
            or any(type(v) is not int for v in levels) or not 0 <= levels[0] < levels[1] <= maximum):
        raise ValueError(f"Levels must be two increasing integers in 0–{maximum}")
    if pixels.ndim == 3 and pixels.shape[2] == 4:
        pixels = pixels[:, :, :3]
    low, high = levels
    clipped_low = clipped_high = 0
    if maximum != 255 or levels != [0, 255]:
        clipped_low = int(np.count_nonzero(pixels < low))
        clipped_high = int(np.count_nonzero(pixels > high))
        pixels = np.rint(np.clip((pixels.astype(float) - low) * (255 / (high - low)), 0, 255)).astype("uint8")
    if pixels.ndim == 2:
        pixels = np.repeat(pixels[:, :, None], 3, axis=2)
    if alpha is not None:
        pixels = np.dstack((pixels, alpha))
    details = dict(original, width_px=pixels.shape[1], height_px=pixels.shape[0],
                   oriented_size_px=oriented_size, rotate_clockwise=rotation, crop_px=crop,
                   display=display, display_input_levels=levels,
                   clipped_channel_samples_below=clipped_low, clipped_channel_samples_above=clipped_high)
    return pixels, details


def annotations(config, crop):
    if set(config) - {"title", "lanes", "ladder_ticks", "expected", "image", "groups"}:
        raise ValueError("Unknown gel settings")
    x0, y0, x1, y1 = crop
    settings = config.get("lanes")
    if not isinstance(settings, list) or not settings:
        raise ValueError("Provide at least one lane")
    lanes = {}
    positions = set()
    for item in settings:
        if not isinstance(item, dict) or set(item) - {
            "x", "label", "id", "role", "primer", "template", "group", "expected_bp", "span", "guide_x",
            "condition", "replicate", "marker_model"
        }:
            raise ValueError("Unknown lane settings")
        center = coordinate(item, "x", x1)
        name = label(item, "label")
        lane_id = label(item, "id") if "id" in item else name
        role = item.get("role", "sample")
        if not x0 <= center or center in positions or lane_id in lanes or role not in ("sample", "ladder"):
            raise ValueError("Lane x must be inside the crop; x and IDs must be unique; roles are sample or ladder")
        positions.add(center)
        optional = {field: label(item, field) for field in ("primer", "template", "group") if field in item}
        metadata = [optional.get("primer"), f"Template {optional['template']}" if "template" in optional else None]
        if "marker_model" in item:
            if role != "ladder":
                raise ValueError("marker_model is only valid for a ladder lane")
            metadata.append(label(item, "marker_model"))
        condition = label(item, "condition") if "condition" in item else ""
        replicate = item.get("replicate")
        if "replicate" in item:
            replicate = str(positive_bp(replicate)) if type(replicate) is int else label(item, "replicate")
        lane = dict(x=center - x0, role=role, group=optional.get("group"), id=lane_id,
                    name=name, metadata=" · ".join(part for part in metadata if part),
                    condition=" · ".join(part for part in (condition, f"Rep {replicate}" if replicate else "") if part),
                    expected="")
        if "expected_bp" in item:
            if role == "ladder":
                raise ValueError("Expected sizes apply to sample lanes")
            lane["expected"] = f"Expected {positive_bp(item['expected_bp'])} bp"
        if "span" in item:
            span = item["span"]
            if (not isinstance(span, list) or len(span) != 2 or any(type(v) not in (int, float) for v in span)
                    or not x0 <= span[0] < center < span[1] <= x1):
                raise ValueError("Lane span must enclose x and sit inside the crop")
            lane["span"] = (span[0] - x0, span[1] - x0)
        lane["side"] = "left" if lane["x"] <= (x1 - x0) / 2 else "right"
        if "guide_x" in item:
            stop = coordinate(item, "guide_x", x1)
            span = item.get("span")
            on_clear_side = span and (stop < span[0] if lane["side"] == "left" else stop > span[1])
            if role != "ladder" or stop < x0 or not on_clear_side:
                raise ValueError("Guide x must be between the crop edge and a declared Marker span")
            lane["guide_x"] = stop - x0
        lanes[lane_id] = lane

    for lane in lanes.values():
        if "guide_x" in lane:
            if any(other is not lane and
                   (other.get("span", (other["x"], other["x"]))[0] <= lane["guide_x"]
                    if lane["side"] == "left" else
                    other.get("span", (other["x"], other["x"]))[1] >= lane["guide_x"])
                   for other in lanes.values()):
                raise ValueError("A Marker guide corridor crosses another declared lane")

    expected = config.get("expected", [])
    ticks = config.get("ladder_ticks", [])
    if not isinstance(expected, list) or not isinstance(ticks, list):
        raise ValueError("Expected sizes and ladder ticks must be arrays")
    for item in expected:
        if not isinstance(item, dict) or set(item) != {"lane", "label"}:
            raise ValueError("An expected band needs a sample lane and a label")
        lane = lanes.get(label(item, "lane"))
        if not lane or lane["role"] != "sample" or lane["expected"]:
            raise ValueError("Expected sizes must reference distinct sample lanes")
        lane["expected"] = f"Expected {label(item, 'label')}"

    by_side = defaultdict(list)
    for tick in ticks:
        if not isinstance(tick, dict) or set(tick) not in ({"lane", "y", "bp"}, {"lane", "y", "label"}):
            raise ValueError("A ladder tick requires a ladder lane, y and either bp or label")
        lane = lanes.get(label(tick, "lane"))
        if not lane or lane["role"] != "ladder":
            raise ValueError("A ladder tick must reference a declared ladder lane")
        y = coordinate(tick, "y", y1)
        if y < y0:
            raise ValueError("Ladder y must be inside the crop")
        text = str(positive_bp(tick["bp"])) if "bp" in tick else label(tick, "label")
        match = re.fullmatch(r"([1-9][0-9]*)(?:\s*bp)?", text, re.IGNORECASE)
        by_side[lane["side"]].append((y - y0, match[1] if match else text, bool(match), lane))
    for ticks_on_side in by_side.values():
        ticks_on_side.sort(key=lambda item: item[0])
        if len({item[3]["id"] for item in ticks_on_side}) != 1:
            raise ValueError("Aligned size labels support one ladder per half of the image")
        if len({item[0] for item in ticks_on_side}) != len(ticks_on_side):
            raise ValueError("Ladder tick y positions must be unique on each side")
    title = config.get("title", "")
    if not isinstance(title, str):
        raise ValueError("Gel title must be a string")
    ordered = sorted(lanes.values(), key=lambda lane: lane["x"])
    return title.strip(), ordered, by_side, group_headers(config.get("groups", []), ordered)


def group_headers(groups, lanes):
    if not isinstance(groups, list):
        raise ValueError("groups must be an array")
    indexes = {lane["id"]: i for i, lane in enumerate(lanes)}
    by_level = defaultdict(list)
    for item in groups:
        if not isinstance(item, dict) or set(item) != {"label", "lanes", "level"}:
            raise ValueError("A group requires a label, lane IDs and a level")
        members, level = item["lanes"], positive_bp(item["level"])
        if (not isinstance(members, list) or len(members) < 2
                or any(not isinstance(member, str) or member not in indexes for member in members)):
            raise ValueError("Groups require at least two known lane IDs")
        positions = sorted(indexes[member] for member in members)
        start, end = positions[0], positions[-1]
        if positions != list(range(start, end + 1)):
            raise ValueError("Group lanes must be distinct and contiguous")
        by_level[level].append((start, end, label(item, "label")))
    placed = []
    for level in sorted(by_level):
        row = sorted(by_level[level])
        if any(a[1] >= b[0] for a, b in zip(row, row[1:])):
            raise ValueError("Groups at the same level must be disjoint")
        for start, end, _ in row:
            if any(not (end < a or start > b or (a <= start and end <= b)) for a, b in placed):
                raise ValueError("An inner header must be nested inside a higher header or disjoint")
        placed.extend((start, end) for start, end, _ in row)
    return {level: sorted(by_level[level]) for level in sorted(by_level)}


def make_layout(fig, width, height, title, lanes, ticks, theme, requested_size, simulated,
                groups, source_caption, shared_scale):
    """Measure text in points, then solve for one uniform gel-image scale."""
    renderer = fig.canvas.get_renderer()
    panel_scale = theme["panel_long_pt"] / max(width, height)
    title_rows = [("SIMULATED DATA", "metadata")] if simulated else []
    if title:
        title_rows.append((title, "title"))
    if source_caption:
        title_rows.append((source_caption, "metadata"))
    rows = [key for key in ("name", "metadata", "condition", "expected") if any(lane[key] for lane in lanes)]
    type_for_row = {key: "lane" if key == "name" else "metadata" for key in rows}
    group_centers = {
        level: [((lanes[a]["x"] + lanes[b]["x"]) / 2, text) for a, b, text in entries]
        for level, entries in groups.items()
    }
    units = {side: all(item[2] for item in entries) for side, entries in ticks.items()}
    tick_text = {
        side: [value if units[side] or not numeric else value + " bp" for _, value, numeric, _ in entries]
        for side, entries in ticks.items()
    }
    pad = theme["padding_pt"]
    tick_gap = 12

    for factor in (1.0, 0.95, 0.90, 0.85, 0.80):
        fonts = {key: FontProperties(size=value * factor, weight="bold" if key in ("title", "lane") else "normal")
                 for key, value in theme["type_pt"].items()}

        def measure(text, key):
            lines = text.splitlines() or [""]
            return max(renderer.get_text_width_height_descent(line, fonts[key], ismath=False)[0]
                       for line in lines) * 72 / fig.dpi

        def row_height(key, texts):
            return fonts[key].get_size_in_points() * 1.32 * max(
                (len(text.splitlines()) for text in texts), default=1
            )

        lane_widths = {
            row: [measure(lane[row], type_for_row[row]) for lane in lanes] for row in rows
        }
        limits = [0]
        y_cursor = pad
        header = []
        for text, key in title_rows:
            line_h = row_height(key, [text])
            header.append((text, key, y_cursor + line_h / 2))
            y_cursor += line_h + 4
        group_y = {}
        for level, entries in group_centers.items():
            line_h = row_height("metadata", [text for _, text in entries])
            group_y[level] = y_cursor + line_h / 2
            y_cursor += line_h + 8
            limits.extend(((measure(a[1], "metadata") + measure(b[1], "metadata")) / 2 + 5) / (b[0] - a[0])
                          for a, b in zip(entries, entries[1:]))
        lane_y = {}
        for row in rows:
            line_h = row_height(type_for_row[row], [lane[row] for lane in lanes])
            lane_y[row] = y_cursor + line_h / 2
            y_cursor += line_h
            active = [(lane["x"], w) for lane, w in zip(lanes, lane_widths[row]) if lane[row]]
            limits.extend(((a[1] + b[1]) / 2 + 5) / (b[0] - a[0]) for a, b in zip(active, active[1:]))
        unit_y = y_cursor + 2
        panel_top = y_cursor + 15
        for side, entries in ticks.items():
            heights = [row_height("tick", [value]) for value in tick_text[side]]
            limits.extend(((ha + hb) / 2 + 1.5) / (b[0] - a[0])
                          for a, b, ha, hb in zip(entries, entries[1:], heights, heights[1:]))
        min_scale = max(limits)

        side_needs = {
            side: max([measure(value, "tick") for value in tick_text.get(side, ())]
                      + ([measure("bp", "tick")] if units.get(side) else [0])) + tick_gap
            if side in ticks else 0
            for side in ("left", "right")
        }
        header_width = max((measure(text, key) for text, key, _ in header), default=0)

        def bounds(scale):
            left, right = side_needs["left"], side_needs["right"]
            for row in rows:
                for lane, bbox_width in zip(lanes, lane_widths[row]):
                    if lane[row]:
                        left = max(left, bbox_width / 2 - lane["x"] * scale)
                        right = max(right, bbox_width / 2 - (width - lane["x"]) * scale)
            for entries in group_centers.values():
                for x, text in entries:
                    half = measure(text, "metadata") / 2
                    left = max(left, half - x * scale)
                    right = max(right, half - (width - x) * scale)
            extra = max(0, (header_width - (left + width * scale + right)) / 2)
            return pad + left + extra, pad + right + extra

        if requested_size is None:
            scale = max(min_scale, panel_scale) if shared_scale is None else shared_scale
            if scale < min_scale:
                continue
            if scale * max(width, height) > 690:
                continue
            left, right = bounds(scale)
            page_w, page_h = left + width * scale + right, panel_top + height * scale + pad
        else:
            page_w, page_h = (value * 72 for value in requested_size)
            high = min((page_h - panel_top - pad) / height, page_w / width)
            if high <= 0:
                continue
            low = 0
            for _ in range(28):
                candidate = (low + high) / 2
                left, right = bounds(candidate)
                if left + width * candidate + right <= page_w:
                    low = candidate
                else:
                    high = candidate
            scale = low
            if scale <= 0 or scale < min_scale:
                continue
            left, right = bounds(scale)
            left += (page_w - left - width * scale - right) / 2

        return dict(page_w=page_w, page_h=page_h, left=left, panel_top=panel_top, scale=scale,
                    header=header, lane_y=lane_y, fonts=fonts, unit_y=unit_y, units=units,
                    tick_text=tick_text, group_y=group_y)
    # Report a feasible starting size without another diagnostic render.
    scale = max(panel_scale, min_scale) * 1.03
    left, right = bounds(scale)
    suggested = ((left + width * scale + right) / 72, (panel_top + height * scale + pad) / 72)
    raise ValueError("Gel annotations are too dense for this canvas; shorten labels or try "
                     f"layout.size_inches / --size near {suggested[0]:.2f} × {suggested[1]:.2f} in (single panel, plus outer margins)")


def plan(fig, source, config, theme, size, simulated, source_caption="", shared_scale=None, prepared=None):
    pixels, details = prepared if prepared is not None else prepare_image(source, config.get("image", {}))
    title, lanes, ticks, groups = annotations(config, details["crop_px"])
    width, height = details["width_px"], details["height_px"]
    layout = make_layout(fig, width, height, title, lanes, ticks, theme, size, simulated,
                         groups, source_caption, shared_scale)
    return pixels, details, lanes, ticks, groups, layout


def paint(fig, panel, theme, origin=(0, 0), panel_id="", boundary=False):
    pixels, details, lanes, ticks, groups, layout = panel
    width, height = details["width_px"], details["height_px"]
    page_w, page_h = fig.get_size_inches() * 72
    left, top, scale = origin[0] + layout["left"], origin[1] + layout["panel_top"], layout["scale"]
    right = left + width * scale
    ax = fig.add_axes((left / page_w, 1 - (top + height * scale) / page_h,
                       width * scale / page_w, height * scale / page_h))
    ax.set_axis_off()
    ax.imshow(pixels, extent=(0, width, height, 0), interpolation="none", aspect="equal")
    labels = []

    def text(x, y, value, key, color, align="center", bold=False, layer=None):
        if value:
            artist = fig.text(x / page_w, 1 - y / page_h, value, ha=align, va="center",
                              fontproperties=layout["fonts"][key], color=color, linespacing=1.1)
            if bold:
                artist.set_fontweight("bold")
            kind = layer or {"tick":"marker", "title":"title"}.get(key, "headers")
            artist.set_gid(f"sf-{kind}-{panel_id or 'main'}-{len(labels)+1}")
            labels.append(artist)

    def line(xs, ys, color, *, opacity=1, gid=None):
        if panel_id and gid:
            gid = f"{panel_id}-{gid}"
        fig.add_artist(Line2D([x / page_w for x in xs], [1 - y / page_h for y in ys],
                              transform=fig.transFigure, color=color, alpha=opacity,
                              linewidth=theme["line_pt"], solid_capstyle="butt", zorder=3, gid=gid))

    for value, key, y in layout["header"]:
        text(origin[0] + layout["page_w"] / 2, origin[1] + y, value, key, theme["text"], bold=True, layer="title")

    group_colors = {}
    palette = theme["groups"]
    spans = []
    for index, lane in enumerate(lanes):
        x = lane["x"]
        center = left + x * scale
        group = lane["group"]
        color = theme["text"]
        if group is not None and palette:
            color = group_colors.setdefault(group, palette[len(group_colors) % len(palette)])
        layer = "marker" if lane["role"] == "ladder" else "headers"
        text(center, origin[1] + layout["lane_y"]["name"], lane["name"], "lane", color, layer=layer)
        for row in ("metadata", "condition", "expected"):
            if lane[row]:
                text(center, origin[1] + layout["lane_y"][row], lane[row], "metadata", theme["secondary"], layer=layer)
        previous = lanes[index - 1]["x"] if index else x - width
        following = lanes[index + 1]["x"] if index + 1 < len(lanes) else x + width
        half = min(width * 0.08, (x - previous) * 0.33, (following - x) * 0.33)
        start, end = lane.get("span", (max(0, x - half), min(width, x + half)))
        # Leave a visible gap between neighboring brackets even if measured spans touch.
        start = max(start, x - (x - previous) * 0.46)
        end = min(end, x + (following - x) * 0.46)
        spans.append((start, end))
        y = top - 7
        line([left + start * scale] * 2 + [left + end * scale] * 2, [y + 3, y, y, y + 3],
             color, gid=f"lane-bracket-{index + 1}")

    for level, entries in groups.items():
        for index, (a, b, value) in enumerate(entries, 1):
            start, end = (left + spans[a][0] * scale, left + spans[b][1] * scale)
            y = origin[1] + layout["group_y"][level]
            center = left + (lanes[a]["x"] + lanes[b]["x"]) * scale / 2
            text(center, y, value, "metadata", theme["text"], bold=True)
            bar = y + layout["fonts"]["metadata"].get_size_in_points() * 0.71 + 1
            line([start, start, end, end], [bar + 2.4, bar, bar, bar + 2.4],
                 theme["guide"], gid=f"group-{level}-{index}")

    for side, entries in ticks.items():
        direction = -1 if side == "left" else 1
        edge = left if side == "left" else right
        align = "right" if side == "left" else "left"
        if layout["units"][side]:
            text(edge + direction * 12, origin[1] + layout["unit_y"], "bp", "tick", theme["text"], align, bold=True)
        for index, ((y, _, _, lane), value) in enumerate(zip(entries, layout["tick_text"][side]), 1):
            tick_y = top + y * scale
            text(edge + direction * 12, tick_y, value, "tick", theme["text"], align)
            line([edge + direction * 8, edge], [tick_y, tick_y], theme["guide"])
            if "guide_x" in lane:
                line([edge, left + lane["guide_x"] * scale], [tick_y, tick_y], theme["guide_on_gel"],
                     opacity=.8, gid=f"marker-guide-{side}-{index}")
    if boundary:
        bottom = top + height * scale
        line([left, right, right, left, left], [top, top, bottom, bottom, top],
             theme["guide"], opacity=.60, gid="gel-boundary")

    details.update(gel_style=theme["name"], panel_inches=[width * scale / 72, height * scale / 72],
                   source_coordinate_space="after rotation, before crop",
                   expected_bands_are_annotations=True, applied_group_colors=group_colors,
                   font_sizes_pt={key: font.get_size_in_points() for key, font in layout["fonts"].items()},
                   crop_to_canvas_pt=[scale, 0, left, 0, scale, top])
    return details, labels


def build(fig, source, config, theme, size, simulated):
    panel = plan(fig, source, config, theme, size, simulated)
    layout = panel[-1]
    fig.set_size_inches(layout["page_w"] / 72, layout["page_h"] / 72)
    return paint(fig, panel, theme)
