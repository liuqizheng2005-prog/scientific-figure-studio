"""Optional developer checks for export modes. Run in a fresh directory."""
from pathlib import Path
import sys
from self_test import read_json, run, verify
from workflow_test import fixtures, write_json

def main(root):
    root.mkdir()
    config, sources = fixtures(root)
    config["export"] = {"formats": ["png", "svg", "pdf"], "dpi": 120}
    write_json(root / "input.json", config)
    for mode in ("fast", "standard", "publication"):
        run(root, "gel-render", "--config", "input.json", "--output", mode,
            *([] if mode == "fast" else ["--mode", mode]))
        meta = read_json(root / mode / "manifest.json")
        qa = meta["quality_checks"]
        verify(meta["mode"] == mode and meta["version"] == "1.0.4", mode)
        verify(("decoded" in qa["png"]) == (mode != "fast"), "PNG checks")
        verify(("publication" in qa) == (mode == "publication"), "audit routing")
        if mode == "publication":
            verify(len(qa["publication"]["native_ppi"]) == 3, "native ppi")
        verify((root / mode / "annotated_gel.png").read_bytes() ==
               (root / "fast/annotated_gel.png").read_bytes(), "mode changed pixels")
    print("PASS Modes and invariant multipanel output")
    config["export"]["formats"] = ["png"]
    config["panels"][0]["image"] = {"levels": [25, 195]}
    write_json(root / "one.json", config)
    run(root, "gel-render", "--mode", "fast", "--config", "one.json", "--output", "one")
    verify([p.suffix for p in (root / "one").glob("annotated_gel.*")] == [".png"], "formats")
    verify(sum(s["display"]["clipped_channel_samples_above"] for s in
               read_json(root/"one/manifest.json")["sections"][:2]) > 0, "row clipping record")
    run(root, "gel-preview", "--input", sources[1].name, "--rotate", "90", "--crop", "0","0","999","999",
        "--output", "invalid", "--mode", "standard", succeeds=False)
    verify(not (root / "invalid").exists(), "bad preview crop")
    print("PASS Selected formats, clipped row logging and preview bounds")
    (root/"sim.csv").write_text("group,value\nA,1\nA,3\nB,2\n")
    write_json(root/"plot.json", {"plot":"scatter","y_label":"Units"})
    run(root, "plot", "--input", "sim.csv", "--config", "plot.json", "--data-kind", "simulated",
        "--mode", "publication", "--output", "plot", "--formats", "svg")
    verify("publication" in read_json(root/"plot/manifest.json")["quality_checks"], "plot audit")
    print("PASS Publication plot and single SVG")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
