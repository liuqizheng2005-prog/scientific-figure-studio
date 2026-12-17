"""Generate simulated fixtures and verify public CLI behavior in an unrelated project."""
import argparse
import base64
import csv
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageDraw, TiffImagePlugin
from scipy import stats


RUN = Path(__file__).resolve().with_name("run")


def verify(condition, message):
    if not condition:
        raise AssertionError(message)


def run(project, *args, succeeds=True):
    proc = subprocess.run([str(RUN), *args], cwd=project, text=True, capture_output=True,
                          check=False, timeout=45,
                          env=dict(os.environ, MPLCONFIGDIR=str(project / ".matplotlib")))
    if (proc.returncode == 0) != succeeds:
        raise RuntimeError(f"CLI returned {proc.returncode}: {proc.stderr}\n{proc.stdout}")
    return proc


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(project):
    data = project / "SIMULATED-data"
    data.mkdir()
    outputs = project / "outputs"
    outputs.mkdir()
    csv_path = data / "simulated_measurements.csv"
    csv_path.write_text(
        "group,series,unit_id,value\n"
        "0,X,A,1\n0,X,A,3\n0,X,B,4\n0,X,B,6\n"
        "1,X,C,5\n1,X,C,7\n1,X,D,8\n1,X,D,10\n"
        "0,Y,E,2\n0,Y,F,6\n1,Y,G,8\n1,Y,H,12\n", encoding="utf-8"
    )
    simple = data / "simulated_groups.csv"
    simple.write_text(
        "group,unit_id,value\nA,a,1\nA,b,3\nA,c,4\nB,d,4\nB,e,7\nB,f,8\n",
        encoding="utf-8"
    )
    paired = data / "simulated_pairs.csv"
    paired.write_text(
        "group,unit_id,value\nA,a,1\nA,b,3\nA,c,4\nB,c,8\nB,a,2\nB,b,5\n",
        encoding="utf-8"
    )
    anova = data / "simulated_three_groups.csv"
    anova.write_text(
        simple.read_text(encoding="utf-8") + "C,g,5\nC,h,10\nC,i,12\n", encoding="utf-8"
    )
    gel = data / "simulated_gel.tif"
    image = Image.new("L", (240, 150), color=20)
    draw = ImageDraw.Draw(image)
    for x, ys in [(34, [32, 70, 105]), (104, [70]), (174, [92])]:
        for y in ys:
            draw.rectangle((x - 14, y - 2, x + 14, y + 2), fill=215)
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[270] = "SIMULATED DATA"
    image.save(gel, tiffinfo=tags)

    cases = []

    def figure(name, config, source, *extra, command="plot", succeeds=True, target=None):
        spec = data / f"simulated_{name}.json"
        spec.write_text(json.dumps(config), encoding="utf-8")
        target = target or outputs / name
        before = {path: path.read_bytes() for path in (source, spec)}
        proc = run(project, command, "--input", str(source.relative_to(project)),
                   "--config", str(spec.relative_to(project)), "--output", str(target.relative_to(project)),
                   "--data-kind", "simulated", *extra, succeeds=succeeds)
        verify(all(path.read_bytes() == baseline for path, baseline in before.items()),
               f"{name} changed its source")
        if not succeeds:
            return proc.stderr
        manifest = read_json(target / "manifest.json")
        verify(manifest["data_kind"] == "simulated" and Path(manifest["cwd"]) == project,
               f"{name} is missing simulation or cross-project provenance")
        verify(manifest["sources"][0]["sha256"] == hashlib.sha256(before[source]).hexdigest(),
               f"{name} has the wrong source hash")
        for file, digest in manifest["files_sha256"].items():
            verify(hashlib.sha256((target / file).read_bytes()).hexdigest() == digest,
                   f"{name} artifact hash mismatch: {file}")
        if (target / "figure.svg").exists():
            texts = ElementTree.parse(target / "figure.svg").findall(
                ".//{http://www.w3.org/2000/svg}text"
            )
            verify(any(node.text == "SIMULATED DATA" for node in texts), "Simulation SVG label is missing")
        return manifest, target

    base = dict(replicates="technical", technical_aggregation="mean", y_label="Response (a.u.)")
    default, folder = figure("grouped_bar", dict(base, plot="bar", error="sd"), csv_path)
    with (folder / "summary.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    first = rows[0]
    verify(first["data_kind"] == "simulated" and int(first["n"]) == 2
           and float(first["mean"]) == 3.5 and abs(float(first["sd"]) - 2.12132034356) < 1e-9,
           "Incorrect aggregate mean, sample SD, or independent n")
    tree = ElementTree.parse(folder / "figure.svg")
    for key in ("axes","legend","points","bars","errors","background"):
        layer = tree.find(f".//*[@id='layer-{key}']")
        verify(layer is not None and layer.get("{http://www.inkscape.org/namespaces/inkscape}groupmode") == "layer",
               f"Missing plot layer {key}")
    verify(not list(tree.iter("{http://www.w3.org/2000/svg}image")), "Plot unexpectedly rasterized")
    q = default["quality_checks"]
    verify(q["png"]["pixels"] == [3360, 2280] and abs(q["png"]["dpi"][0] - 600) < 0.1
           and q["svg"]["editable_text_elements"] > 0 and q["pdf"]["embedded_truetype_font_descriptors"] > 0,
           "Default export verification failed")
    cases.append("Grouped bar + technical aggregation, SD, SVG/PDF/600 dpi PNG, source and output hashes")

    appearances = {json.dumps(default["appearance"], sort_keys=True)}
    for style, plot, error in [("prism-classic", "scatter", "sem"),
                               ("colorblind-safe", "line", "ci"), ("presentation", "line", "none")]:
        manifest, folder = figure(style, dict(base, plot=plot, error=error), csv_path,
                                  "--style", style, "--formats", "svg")
        appearances.add(json.dumps(manifest["appearance"], sort_keys=True))
        with (folder / "summary.csv").open(newline="", encoding="utf-8") as handle:
            first = next(csv.DictReader(handle))
        if error in ("sem", "ci"):
            expected_width = 1.5 if error == "sem" else 1.5 * stats.t.ppf(0.975, 1)
            verify(abs(float(first["upper"]) - 3.5 - expected_width) < 1e-9, f"{error} value is wrong")
    verify(len(appearances) == 4, "The four styles should have distinct appearance settings")
    cases.append("Four styles, raw point scatter, grouped line, SEM and t-based 95% CI")

    journal = data / "simulated_journal.mplstyle"
    journal.write_text("axes.linewidth: 1.73\n", encoding="utf-8")
    override, _ = figure("overrides", base, csv_path, "--style-file", str(journal.relative_to(project)),
                         "--font", "No Such Synthetic Testing Font", "--size", "6", "4",
                         "--dpi", "300", "--formats", "png")
    verify(override["appearance"]["font"]["fallback"] and override["appearance"]["axes_linewidth"] == 1.73
           and override["quality_checks"]["png"]["pixels"] == [1800, 1200],
           "Font fallback or journal overrides failed")
    cases.append("Font fallback, journal style, explicit dimensions and custom DPI")

    config = dict(replicates="biological", y_label="Response (a.u.)")
    inference = dict(design="independent", hypothesis="Compare simulated group means",
                     rationale="One planned comparison", assumptions="Units are simulated independently",
                     method="welch-t")
    welch, _ = figure("welch", dict(config, inference=inference), simple, "--formats", "svg")
    expected = stats.ttest_ind([1, 3, 4], [4, 7, 8], equal_var=False)
    verify(abs(welch["analysis"]["inference"]["p_value"] - expected.pvalue) < 1e-12, "Welch t result differs")
    spec = dict(inference, design="paired", method="paired-t", assumptions="Simulated within-unit pairs")
    paired_run, _ = figure("paired", dict(config, inference=spec), paired, "--formats", "svg")
    expected = stats.ttest_rel([1, 3, 4], [2, 5, 8])
    verify(abs(paired_run["analysis"]["inference"]["p_value"] - expected.pvalue) < 1e-12, "Pairs misaligned")
    anova_run, _ = figure("anova", dict(config, inference=dict(inference, method="welch-anova")),
                          anova, "--formats", "svg")
    expected = stats.f_oneway([1, 3, 4], [4, 7, 8], [5, 10, 12], equal_var=False)
    verify(abs(anova_run["analysis"]["inference"]["p_value"] - expected.pvalue) < 1e-12, "ANOVA result differs")
    unknown, _ = figure("unknown", dict(y_label="Response (a.u.)"), simple, "--formats", "svg")
    verify(unknown["analysis"]["inference"] is None and unknown["analysis"]["replicates"] == "unknown",
           "Unknown units should remain descriptive")
    blocked = figure("blocked_inference", dict(y_label="Response", inference=inference), simple,
                     "--formats", "svg", succeeds=False)
    verify("biological units" in blocked and not (outputs / "blocked_inference").exists(),
           "Missing replicate status should refuse inference and clean failed output")
    bad_pair = figure("blocked_pairs", dict(config, inference=spec), simple, "--formats", "svg", succeeds=False)
    verify("same complete set" in bad_pair, "Unmatched pairs should be rejected")
    cases.append("Welch t, paired t, Welch ANOVA, descriptive default and blocked incomplete inference")

    gel_spec = dict(
        title="Simulated gel annotations",
        lanes=[dict(x=34, label="M", role="ladder"), dict(x=104, label="Lane 1", primer="P1", template="T1"),
               dict(x=174, label="Lane 2", primer="P2", template="T2")],
        ladder_ticks=[dict(lane="M", y=32, label="1000 bp"), dict(lane="M", y=70, label="500 bp")],
        expected=[dict(lane="Lane 1", label="500 bp")],
    )
    gel_run, folder = figure("gel", gel_spec, gel, "--style", "publication",
                             "--size", "7", "5", command="gel")
    svg = (folder / "figure.svg").read_text(encoding="utf-8")
    verify(all(text in svg for text in ("Ladder", "Primer: P1", "Template: T1", "1000 bp", "Expected bands"))
           and gel_run["analysis"]["width_px"] == 240 and gel_run["quality_checks"]["gel_labels_checked_for_overlap"] == 6,
           "Gel labels or native dimensions are missing")
    cases.append("Gel lane and ladder labels, primers, templates, expected sizes, full source geometry and exports")
    legacy_gel_folder = folder

    rgb_gel = data / "simulated_fluorescence.png"
    oriented = Image.new("RGB", (260, 190), (49, 57, 36))
    marks = ImageDraw.Draw(oriented)
    for x, y, band in [(45, 42, (155, 249, 61)), (45, 75, (147, 236, 60)),
                       (45, 116, (138, 211, 58)), (99, 77, (148, 226, 57)), (163, 91, (155, 240, 58))]:
        marks.rectangle((x - 11, y - 2, x + 11, y + 2), fill=band)
    oriented.transpose(Image.Transpose.ROTATE_90).save(rgb_gel)
    test_crop = [12, 10, 212, 152]
    modern = dict(
        title="DNA ladder layout test",
        image=dict(rotate_clockwise=90, crop=test_crop),
        lanes=[
            dict(x=45, label="M", role="ladder", span=[32, 57], guide_x=28),
            dict(x=99, label="Sample Alpha", group="Alpha", primer="Primer F/R", expected_bp=1234),
            dict(x=163, label="Sample Beta", group="Beta", primer="Primer X/Y"),
        ],
        ladder_ticks=[dict(lane="M", y=y, bp=bp) for y, bp in [(42, 2000), (75, 1000), (116, 500)]],
    )
    svg_ns = "{http://www.w3.org/2000/svg}"
    appearances = set()
    for gel_style in ("dark-premium", "publication", "lab-report", "presentation"):
        style_flags = [] if gel_style == "dark-premium" else ["--gel-style", gel_style]
        check_run, modern_folder = figure("gel_" + gel_style, modern, rgb_gel, *style_flags, command="gel")
        svg = ElementTree.parse(modern_folder / "figure.svg")
        labels = {node.text for node in svg.findall(f".//{svg_ns}text")}
        verify({"M", "Sample Alpha", "Primer F/R", "Expected 1234 bp", "bp", "2000", "1000", "500"} <= labels
               and "1000 bp" not in labels, "Gel annotation tier or numeric ladder notation is missing")
        verify(len(svg.findall(".//*[@id='lane-bracket-1']")) == 1
               and len(svg.findall(".//*[@id='marker-guide-left-1']")) == 1, "Gel brackets or Marker guides are missing")
        panel, = svg.findall(f".//{svg_ns}image")
        encoded = panel.attrib["{http://www.w3.org/1999/xlink}href"].split(",", 1)[1]
        with Image.open(BytesIO(base64.b64decode(encoded))) as image:
            verify(image.size == (200, 142) and not ImageChops.difference(
                image.convert("RGB"), oriented.crop(test_crop)
            ).getbbox(), "RGB gel panel or original geometry changed during display")
        verify(check_run["parameters"]["gel_style"] == gel_style
               and check_run["analysis"]["crop_px"] == test_crop
               and (modern_folder / "provenance/assets/gel-styles.json").exists()
               and (modern_folder / "provenance/scripts/gel_layout.py").exists(),
               "Gel style, crop or replay resources were not recorded")
        with Image.open(modern_folder / "figure.png") as rendered:
            appearances.add(rendered.convert("RGB").getpixel((0, 0)))
    verify(len(appearances) == 4, "The four gel presets should have distinct canvas colors")
    cases.append("Four gel styles, title and metadata tiers, native RGB panel pixel equality, and provenance")

    fixed, _ = figure("gel_fixed", modern, rgb_gel, "--size", "6", "4", "--dpi", "300",
                      "--formats", "png", command="gel")
    verify(fixed["quality_checks"]["png"]["pixels"] == [1800, 1200], "An explicit gel size was not respected")
    transformed = dict(modern, image=dict(modern["image"], display="grayscale", levels=[30, 245]))
    adjusted, _ = figure("gel_display", transformed, rgb_gel, "--formats", "svg", command="gel")
    verify(adjusted["analysis"]["display"] == "grayscale"
           and adjusted["analysis"]["display_input_levels"] == [30, 245], "Display levels were not recorded")
    bad = dict(modern, image=dict(modern["image"], crop=[70, 10, 212, 152]))
    err = figure("gel_outside_crop", bad, rgb_gel, "--formats", "svg", command="gel", succeeds=False)
    verify("inside the crop" in err and not (outputs / "gel_outside_crop").exists(),
           "Out-of-crop metadata should fail and clean partial exports")
    bad_lanes = [dict(modern["lanes"][0], guide_x=45), *modern["lanes"][1:]]
    err = figure("gel_in_band_guide", dict(modern, lanes=bad_lanes), rgb_gel,
                 "--formats", "svg", command="gel", succeeds=False)
    verify("Guide x" in err, "A guide should stop outside the Marker span")
    cases.append("Explicit gel canvas size, recorded global display adjustment and rejected invalid geometry")

    err = figure("collision", base, csv_path, succeeds=False, target=csv_path)
    verify("File exists" in err, "Raw source collision should fail")
    folder = legacy_gel_folder
    latest = folder / "manifest.json"
    digest = hashlib.sha256(latest.read_bytes()).hexdigest()
    figure("repeat", gel_spec, gel, "--formats", "svg", command="gel", succeeds=False, target=folder)
    verify(hashlib.sha256(latest.read_bytes()).hexdigest() == digest, "Existing export was modified")
    cases.append("Original source and existing output overwrite protection")

    report = json.loads(run(project, "env", "--only", "python", "code", "fiji").stdout)
    verify(all(report[name]["ok"] for name in ("python", "code", "fiji")), "Local tool probes failed")
    (project / "environment-probes.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    cases.append("Verified local Python imports and VS Code/Fiji CLI probes from unrelated project")
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="new directory with existing parent")
    args = parser.parse_args()
    project = args.project.resolve()
    project.mkdir()
    (project / ".matplotlib").mkdir()
    for item in check(project):
        print(f"PASS {item}")


if __name__ == "__main__":
    sys.exit(main())
