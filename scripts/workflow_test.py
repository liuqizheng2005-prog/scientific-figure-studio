"""Exercise the V1.0.2 CLI and scientific image invariants with simulated fixtures."""
import argparse
import base64
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageDraw

from gel_coordinates import apply, inverse, raw_rectangle, transforms
from gel_workflow import write_json
from self_test import read_json, run, verify


SVG = "{http://www.w3.org/2000/svg}"
HREF = "{http://www.w3.org/1999/xlink}href"


def fixtures(root):
    """Make two distinct plates and use coordinates in the simulated source images."""
    path = root / "SIMULATED1.png"
    second = root / "SIMULATED2.png"
    image = Image.new("RGB", (460, 320), (51, 61, 37))
    draw = ImageDraw.Draw(image)
    lanes = [40, 122, 195, 265, 338, 420]
    for shift in (0, 160):
        for index, x in enumerate(lanes):
            ys = [45, 76, 119] if index in (0, 5) else [60 + index * 9]
            for y in ys:
                draw.rectangle((x - 11, y + shift - 2, x + 11, y + shift + 2), fill=(161, 241, 71))
    image.save(path)
    other = Image.new("RGB", (340, 220), (57, 73, 50))
    target = ImageDraw.Draw(other)
    for x, values in ((48, [55, 89, 146]), (140, [90]), (235, [110])):
        for y in values:
            target.rectangle((x - 14, y - 2, x + 14, y + 2), fill=(181, 246, 72))
    other.save(second)
    bins = [
        dict(id="M-left", x=40, label="M", role="ladder", marker_model="Simulated L",
             span=[24, 56], guide_x=18),
        dict(id="s1", x=122, label="Sample", primer="P1/P2", condition="Control", replicate=1, expected_bp=1200),
        dict(id="s2", x=195, label="Sample", primer="P1/P2", condition="Control", replicate=2),
        dict(id="s3", x=265, label="Sample", primer="P3/P4", condition="Test", replicate=1, expected_bp=1400),
        dict(id="s4", x=338, label="Sample", primer="P3/P4", condition="Test", replicate=2),
        dict(id="M-right", x=420, label="M", role="ladder", marker_model="Simulated R",
             span=[404, 436], guide_x=442),
    ]
    groups = [
        dict(label="Shared template", lanes=["s1", "s2", "s3", "s4"], level=1),
        dict(label="Primer set 1", lanes=["s1", "s2"], level=2),
        dict(label="Primer set 2", lanes=["s3", "s4"], level=2),
    ]

    def row(shift, name):
        return dict(id=name, y=[150, 320] if shift else [0, 150], lanes=bins, groups=groups, ladder_ticks=[
            dict(lane=marker, y=y + shift, bp=bp)
            for marker in ("M-left", "M-right") for y, bp in ((45, 2000), (76, 1000), (119, 500))
        ])

    config = dict(schema_version=1, data_kind="simulated", appearance=dict(style="dark-premium"),
                  layout=dict(columns=2, panel_gap_pt=12, margin_pt=4),
                  panels=[
                      dict(id="A", title="Grouped lanes", source=dict(path=path.name),
                           well_rows=[row(0, "Well row 1"), row(160, "Well row 2")]),
                      dict(id="B", title="Independent gel", source=dict(path=second.name), lanes=[
                          dict(x=48, label="M", role="ladder"),
                          dict(x=140, label="Group X", group="X"),
                          dict(x=235, label="Group Y", group="Y"),
                      ], ladder_ticks=[dict(lane="M", y=y, bp=bp) for y, bp in ((55, 2000), (89, 1000), (146, 500))]),
                  ])
    return config, [path, second]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="new directory with existing parent")
    args = parser.parse_args()
    root = args.project.resolve()
    root.mkdir()
    config, sources = fixtures(root)
    baselines = {source: source.read_bytes() for source in sources}

    path = root / "project.json"
    write_json(path, config)
    run(root, "gel-render", "--config", path.name, "--output", "rendered")
    rendered = root / "rendered"
    replay_config = read_json(rendered / "annotation_config.json")
    manifest = read_json(rendered / "manifest.json")
    verify(len(manifest["sections"]) == 3 and manifest["quality_checks"]["sections"] == 3, "Expected three visible gel regions")
    first, second = [item["coordinates"]["crop_to_canvas_pt"] for item in manifest["sections"][:2]]
    verify(first[:3] == second[:3], "Rows in the same gel must align horizontally at the same scale")
    verify(manifest["quality_checks"]["png"]["dpi"][0] > 599, "Default 600 dpi was not used")
    verify((rendered / "processing_log.md").is_file(), "Processing log is missing")
    svg = ElementTree.parse(rendered / "annotated_gel.svg")
    texts = [t.text for t in svg.findall(f".//{SVG}text")]
    for expected in ("SIMULATED DATA", "Shared template", "Primer set 2", "P3/P4", "Test · Rep 2",
                     "Expected 1200 bp", "Simulated L", "Simulated R", "bp"):
        verify(expected in texts, f"Missing text {expected}")
    verify(any("Well row 2" in text for text in texts) and any("SIMULATED2.png" in text for text in texts),
           "Panel and row source labels were not displayed")
    for gid in ("panel-1-row-1-group-1-1", "panel-1-row-2-gel-boundary",
                "panel-1-row-1-marker-guide-left-1", "panel-1-row-1-marker-guide-right-1"):
        verify(svg.find(f".//*[@id='{gid}']") is not None, f"Missing SVG element {gid}")
    ink = "{http://www.inkscape.org/namespaces/inkscape}"
    layers = {g.get("id"): g for g in svg.getroot().findall(SVG+"g") if g.get(ink+"groupmode") == "layer"}
    verify(all("layer-"+role in layers for role in
               ("gel","headers","marker","title","brackets","guides","background","boundary")), "Gel layers")
    verify(layers["layer-gel"].get("{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}insensitive") == "true",
           "Gel must be locked")
    nodes = svg.findall(f".//{SVG}image")
    verify(nodes == list(layers["layer-gel"].iter(SVG+"image")), "Unprotected gel raster")
    verify(len(nodes) == len(manifest["sections"]), "Wrong number of raster panels")
    for node, section in zip(nodes, manifest["sections"]):
        with Image.open(BytesIO(base64.b64decode(node.attrib[HREF].split(",", 1)[1]))) as panel:
            with Image.open(section["source"]["path"]) as source:
                verify(not ImageChops.difference(panel.convert("RGB"), source.crop(section["raw_rectangle_px"])).getbbox(),
                       "Panel pixels differ from the source region")
    print("PASS Nested template groups, repeated sample labels, two Marker sides, two well rows and two source panels")

    run(root, "gel-render", "--config", "rendered/annotation_config.json", "--output", "replayed")
    replay = root / "replayed"
    verify((rendered / "annotated_gel.png").read_bytes() == (replay / "annotated_gel.png").read_bytes(),
           "JSON replay changed the PNG")
    changed = deepcopy(replay_config)
    for panel, source in zip(changed["panels"], sources):
        panel["source"]["path"] = str(source)
    changed["panels"][0]["source"]["sha256"] = "0" * 64
    write_json(root / "bad_hash.json", changed)
    err = run(root, "gel-render", "--config", "bad_hash.json", "--output", "rejected", succeeds=False)
    verify("SHA-256 mismatch" in err.stderr and not (root / "rejected").exists(), "Incorrect hash was accepted")
    duplicate = deepcopy(config)
    duplicate["panels"][1]["source"] = deepcopy(config["panels"][0]["source"])
    write_json(root / "overlap.json", duplicate)
    err = run(root, "gel-render", "--config", "overlap.json", "--output", "rejected", succeeds=False)
    verify("non-overlapping" in err.stderr, "Duplicated source pixels were allowed")
    incomplete = deepcopy(config)
    incomplete["panels"][0]["well_rows"][1]["y"] = [166, 320]
    write_json(root / "missing_rows.json", incomplete)
    err = run(root, "gel-render", "--config", "missing_rows.json", "--output", "rejected", succeeds=False)
    verify("without gaps or overlaps" in err.stderr, "An omitted strip inside a row split was allowed")
    verify(all(path.read_bytes() == content for path, content in baselines.items()), "Source fixtures changed")
    run(root, "gel-render", "--config", path.name, "--output", "rendered", succeeds=False)
    print("PASS Config-only pixel-identical replay, source SHA verification, no overwrite and source-overlap guard")

    changed = deepcopy(config)
    changed["panels"] = [changed["panels"][1]]
    changed["appearance"].update(style="publication", font="DejaVu Sans",
                                 colors=dict(canvas="#FDFCFB"), padding_pt=16)
    changed["export"] = {"formats": ["svg", "png"], "dpi": 240}
    changed["layout"] = dict(size_inches=[5, 4])
    write_json(root / "overrides.json", changed)
    run(root, "gel-render", "--config", "overrides.json", "--output", "overrides")
    appearance = read_json(root / "overrides" / "manifest.json")
    verify(appearance["size_inches"] == [5, 4] and appearance["style"]["canvas"] == "#FDFCFB"
           and appearance["font"]["actual"] == "DejaVu Sans"
           and appearance["quality_checks"]["png"]["pixels"] == [1200, 960], "Project rendering preferences were not applied")
    print("PASS JSON font, color, padding, format, resolution and canvas settings")

    run(root, "gel-preview", "--input", sources[1].name, "--output", "preview", "--data-kind", "simulated",
        "--rotate", "90", "--crop", "0", "0", "210", "330")
    candidates = read_json(root / "preview" / "coordinate_candidates.json")
    verify(candidates["rotation"]["manual_override"] and candidates["rotation"]["preview_clockwise"] == 90
           and candidates["preview_crop_px"] == [0, 0, 210, 330], "Preview overrides were not applied")
    verify((root / "preview" / "coordinate_preview.png").is_file() and candidates["status"] == "unreviewed_candidates"
           and candidates["data_kind"] == "simulated",
           "No editable candidate record")
    run(root, "gel-preview", "--input", sources[1].name, "--output", "native-preview",
        "--data-kind", "simulated", "--rotate", "0")
    detected = read_json(root / "native-preview" / "coordinate_candidates.json")
    verify(any(abs(lane["oriented_x_px"] - 48) < 5 and len(lane["bands"]) >= 3
               for lane in detected["lanes"]), "Expected simulated ladder candidate was not located")
    verify(all("bp" not in band and "marker_model" not in lane for lane in detected["lanes"] for band in lane["bands"]),
           "Unconfirmed candidate bands were assigned identities")
    for rotation in (0, 90, 180, 270):
        t = transforms((340, 220), rotation, (3, 4, 23, 24), [2, 0, 5, 0, 2, 9])
        outward = t["raw_to_oriented_px"]
        verify(apply(inverse(outward), apply(outward, (115.5, 119.5))) == [115.5, 119.5],
               "Raw ↔ oriented transform mismatch")
        rect = raw_rectangle(t, (3, 4, 23, 24))
        verify(rect[2] - rect[0] == 20 and rect[3] - rect[1] == 20, "Raw crop bounds mismatch")
    print("PASS Preview output, measured-only candidates, manual rotation/crop and coordinate transforms")


if __name__ == "__main__":
    main()
