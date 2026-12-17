"""Give the bundled Matplotlib figures editable top-level Inkscape layers."""
from collections import Counter
from io import BytesIO
from xml.etree import ElementTree as ET

SVG = "{http://www.w3.org/2000/svg}"
INK = "{http://www.inkscape.org/namespaces/inkscape}"
SODI = "{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}"
XLINK = "{http://www.w3.org/1999/xlink}"
for prefix, ns in (("", SVG), ("inkscape", INK), ("sodipodi", SODI), ("xlink", XLINK)):
    ET.register_namespace(prefix, ns[1:-1])

NAMES = {"title": "标题", "headers": "泳道表头", "marker": "Marker 标签",
         "brackets": "泳道与分组括号", "guides": "引导线", "gel": "原始胶图",
         "background": "背景", "boundary": "面板边界", "axes": "坐标轴",
         "legend": "图例", "points": "数据点", "summary": "均值与折线",
         "bars": "柱形", "errors": "误差线", "significance": "显著性括号",
         "notes": "其他标注"}


def tag_plot(fig):
    from matplotlib.container import BarContainer, ErrorbarContainer
    from matplotlib.collections import PathCollection
    counter = Counter()

    def tag(artist, role):
        if artist is not None and not artist.get_gid():
            counter[role] += 1
            artist.set_gid(f"sf-{role}-{counter[role]}")

    for ax in fig.axes:
        tag(ax.patch, "background")
        tag(ax.title, "title")
        tag(ax.get_legend(), "legend")
        for artist in (ax.xaxis, ax.yaxis, *ax.spines.values()):
            tag(artist, "axes")
        for container in ax.containers:
            if isinstance(container, (BarContainer, ErrorbarContainer)):
                for artist in container.get_children():
                    tag(artist, "errors" if isinstance(container, ErrorbarContainer) else "bars")
        for artist in ax.collections:
            if isinstance(artist, PathCollection):
                tag(artist, "points")
        for artist in ax.lines:
            tag(artist, "summary")


def role(node, gel):
    gid = node.get("id", "")
    if gid.startswith("sf-"):
        return gid.split("-")[1]
    if gid.startswith("significance-"):
        return "significance"
    if gid == "patch_1":
        return "background"
    if gid.startswith("text_"):
        return "title"
    if gel:
        if node.tag == SVG+"image" or node.find(".//"+SVG+"image") is not None:
            return "gel"
        if "lane-bracket-" in gid or "group-" in gid:
            return "brackets"
        if gid.endswith("gel-boundary"):
            return "boundary"
        if "marker-guide-" in gid or gid.startswith("line2d_"):
            return "guides"
    return "notes"


def organize(root, gel):
    figure = root.find(SVG + "g")
    if figure is None or set(figure.attrib) - {"id"}:
        raise ValueError("Unsupported SVG figure wrapper")
    children = []
    for node in figure:
        if node.get("id", "").startswith("axes_") and set(node.attrib) == {"id"}:
            children.extend(node)
        else:
            children.append(node)
    images = list(root.iter(SVG+"image")) if gel else []
    pos = list(root).index(figure)
    root.remove(figure)
    layers, counts = [], Counter()
    # Gel annotations occupy separate corridors. Keep plots in painter order
    # (e.g. spines above bars) even when this requires two axes layers.
    by_role = {}
    for node in children:
        key = role(node, gel)
        if key not in NAMES:
            key = "notes"
        if key not in by_role or (not gel and layers[-1] is not by_role[key]):
            counts[key] += 1
            suffix = str(counts[key]) if counts[key] > 1 else ""
            layer = ET.Element(SVG+"g", {"id":"layer-"+key+suffix, INK+"groupmode":"layer",
                              INK+"label":(NAMES[key]+" "+suffix).strip()})
            if key == "gel":
                layer.set(SODI+"insensitive", "true")
            layers.append(layer)
            by_role[key] = layer
        # Remove neutral text wrappers for direct selection with the text tool.
        if (node.tag == SVG+"g" and set(node.attrib) == {"id"} and len(node)
                and all(e.tag == SVG+"text" for e in node)):
            for i, text in enumerate(node):
                if "id" not in text.attrib:
                    text.set("id", node.get("id") + (f"-{i}" if i else ""))
                by_role[key].append(text)
        else:
            by_role[key].append(node)
    if gel:
        order = ("background","gel","boundary","guides","brackets","marker","headers","title","notes")
        layers = [by_role[k] for k in order if k in by_role]
        locked = list(by_role["gel"].iter(SVG+"image")) if "gel" in by_role else []
        if not locked or images != locked or any(not e.get(XLINK+"href","").startswith("data:image/") for e in locked):
            raise ValueError("Gel raster must be embedded in a locked layer")
    root[pos:pos] = layers
    active = by_role.get("headers" if gel else "axes", layers[-1])
    root.insert(0, ET.Element(SODI+"namedview", {"id":"sf-view", INK+"current-layer":active.get("id")}))
    return [layer.get(INK+"label") for layer in layers]


def save_svg(fig, path, dpi, gel):
    import matplotlib as mpl
    if not gel:
        tag_plot(fig)
    with BytesIO() as stream, mpl.rc_context({"svg.image_inline":True, "svg.fonttype":"none"}):
        fig.savefig(stream, format="svg", dpi=dpi)
        stream.seek(0)
        tree = ET.parse(stream)
    layers = organize(tree.getroot(), gel)
    tree.write(path, encoding="utf-8", xml_declaration=True)
    return tree, layers
