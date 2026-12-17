"""Replicate-aware CSV summaries and a focused set of basic tests."""
import csv
from collections import defaultdict
from io import StringIO
from math import isfinite

import matplotlib as mpl
import numpy as np
from matplotlib.lines import Line2D


def load_observations(source, config):
    reader = csv.DictReader(StringIO(source.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames or []
    allowed_labels = {"group", "value", "series", "unit_id"}
    if not {"group", "value"} <= set(fields) or len(set(fields)) != len(fields):
        raise ValueError("CSV requires unique group and value headers")
    if set(fields) - allowed_labels:
        raise ValueError("CSV supports only group, value, series, and unit_id")
    kind = config.get("replicates", "unknown")
    if kind not in ("unknown", "biological", "technical"):
        raise ValueError("replicates must be unknown, biological, or technical")
    if kind == "technical" and config.get("technical_aggregation") != "mean":
        raise ValueError("Technical replicates require explicit mean aggregation")
    if kind != "technical" and "technical_aggregation" in config:
        raise ValueError("technical_aggregation applies to technical rows")
    if kind != "unknown" and "unit_id" not in fields:
        raise ValueError("Biological and technical data require unit_id")

    samples = defaultdict(list)
    raw_rows = 0
    for row in reader:
        raw_rows += 1
        line = reader.line_num
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"CSV row {line} has the wrong number of fields")
        group, series = row["group"].strip(), row.get("series", "").strip()
        unit = row.get("unit_id", "").strip()
        try:
            value = float(row["value"])
        except ValueError as exc:
            raise ValueError(f"CSV row {line} has a missing or invalid value") from exc
        if not group or ("series" in fields and not series) or not isfinite(value):
            raise ValueError(f"CSV row {line} has a blank label or non-finite value")
        if kind != "unknown" and not unit:
            raise ValueError(f"CSV row {line} is missing unit_id")
        key = (group, series, str(raw_rows) if kind == "unknown" else unit)
        if kind == "biological" and key in samples:
            raise ValueError(f"CSV row {line} repeats a biological unit within a cell")
        samples[key].append(value)
    if not samples:
        raise ValueError("CSV has no observations")

    observations = [
        dict(group=group, series=series, unit_id=unit,
             value=float(np.mean(values)), source_rows=len(values))
        for (group, series, unit), values in samples.items()
    ]
    if any(not isfinite(row["value"]) for row in observations):
        raise ValueError("An aggregated value exceeded the numeric range")
    return observations, raw_rows, kind


def summarize(cells, error, confidence):
    rows = []
    for (group, series), units in cells.items():
        values = list(units.values())
        n = len(values)
        mean = float(np.mean(values))
        sd = float(np.std(values, ddof=1)) if n > 1 else None
        half_width = None
        if sd is not None and error != "none":
            half_width = sd
            if error in ("sem", "ci"):
                half_width /= np.sqrt(n)
            if error == "ci":
                from scipy import stats
                half_width *= stats.t.ppf((1 + confidence) / 2, n - 1)
        bounds = None if half_width is None else [mean - half_width, mean + half_width]
        if not all(isfinite(value) for value in [mean, *([sd] if sd is not None else []), *(bounds or [])]):
            raise ValueError("Summary exceeded the numeric range")
        rows.append(dict(group=group, series=series, n=n, mean=mean, sd=sd,
                         lower=None if bounds is None else float(bounds[0]),
                         upper=None if bounds is None else float(bounds[1])))
    return rows


def infer(cells, spec, kind):
    if spec is None:
        return None
    if kind == "unknown":
        raise ValueError("Inference requires known biological units")
    required = {"design", "hypothesis", "rationale", "assumptions", "method"}
    if not isinstance(spec, dict) or set(spec) != required or any(
        not isinstance(value, str) or not value.strip() for value in spec.values()
    ):
        raise ValueError("Inference requires design, hypothesis, rationale, assumptions, and method")
    if len({series for _, series in cells}) != 1:
        raise ValueError("The bundled inference supports one series")
    from scipy import stats
    ordered_groups = [group for group, _ in cells]
    units = list(cells.values())
    method = spec["method"]
    count = len(units)
    if any(len(group) < 2 for group in units):
        raise ValueError("Basic tests require at least two units per group")
    vectors = [list(group.values()) for group in units]
    if method in ("welch-t", "welch-anova"):
        if spec["design"] != "independent" or len(set().union(*units)) != sum(map(len, units)):
            raise ValueError("An independent test requires disjoint biological unit IDs")
        if method == "welch-t" and count == 2:
            test = stats.ttest_ind(*vectors, equal_var=False)
        elif method == "welch-anova" and count >= 3 and all(np.var(v, ddof=1) > 0 for v in vectors):
            test = stats.f_oneway(*vectors, equal_var=False)
        else:
            raise ValueError("Welch t requires two groups; Welch ANOVA requires at least three groups with positive variances")
    elif method == "paired-t":
        if spec["design"] != "paired" or count != 2 or set(units[0]) != set(units[1]):
            raise ValueError("Paired t requires two groups with the same complete set of unit IDs")
        test = stats.ttest_rel(vectors[0], [units[1][unit] for unit in units[0]])
    else:
        raise ValueError("Supported tests are welch-t, paired-t, and welch-anova")
    if not isfinite(test.statistic) or not isfinite(test.pvalue):
        raise ValueError("Test statistic is undefined or non-finite for these data")
    result = dict(spec, groups=ordered_groups, n=[len(group) for group in units],
                  statistic=float(test.statistic), p_value=float(test.pvalue))
    if method != "welch-anova":
        result.update(alternative="two-sided", df=float(test.df),
                      mean_difference_first_minus_second=float(np.mean(vectors[0]) - np.mean(vectors[1])))
    return result


def draw(ax, observations, summary, config, error, confidence, replicates):
    plot_type = config.get("plot", "scatter")
    groups = list(dict.fromkeys(row["group"] for row in summary))
    series = list(dict.fromkeys(row["series"] for row in summary))
    colors = mpl.rcParams["axes.prop_cycle"].by_key()["color"]
    markers = ("o", "s", "^", "D", "v", "P", "X", "h")
    hatches = ("", "//", "xx", "..", "\\\\", "++", "oo", "**")
    line_styles = ("-", "--", "-.", ":")
    if len(series) > len(markers):
        raise ValueError("Use at most eight series per panel")
    if plot_type == "line":
        numeric = [float(group) for group in groups]
        if not all(isfinite(x) for x in numeric) or len(set(numeric)) != len(groups):
            raise ValueError("Line plots require distinct finite numeric group values")
        positions = dict(zip(groups, numeric))
        groups.sort(key=positions.__getitem__)
    else:
        positions = dict(zip(groups, range(len(groups))))
        ax.set_xticks(list(positions.values()), groups)

    index = {(row["group"], row["series"]): row for row in summary}
    observed = defaultdict(list)
    for row in observations:
        observed[row["group"], row["series"]].append(row["value"])

    width = 0.78 / len(series)
    for i, name in enumerate(series):
        color = colors[i % len(colors)]
        marker = markers[i]
        offset = 0 if plot_type == "line" else (i - (len(series) - 1) / 2) * width
        xs = [positions[group] + offset for group in groups]
        means = [index.get((group, name), {}).get("mean", np.nan) for group in groups]
        if plot_type == "bar":
            ax.bar(xs, means, width=width * 0.9, color=color, edgecolor="#262626",
                   hatch=hatches[i], linewidth=0.6, alpha=0.65, label=name)
        elif plot_type == "line":
            ax.plot(xs, means, color=color, marker=marker, label=name,
                    linestyle=line_styles[i % len(line_styles)])
        else:
            center_marker = "_" if config.get("show_points", True) else marker
            ax.plot(xs, means, linestyle="none", marker=center_marker, markersize=8, color=color,
                    markeredgewidth=1.7)

        for group, x in zip(groups, xs):
            row = index.get((group, name))
            if row is None:
                continue
            if row["lower"] is not None:
                ax.errorbar(x, row["mean"],
                            yerr=[[row["mean"] - row["lower"]], [row["upper"] - row["mean"]]],
                            color="#262626", capsize=3, linewidth=0.9, zorder=4)
            if config.get("show_points", True):
                values = observed[group, name]
                jitter = np.linspace(-width * 0.18, width * 0.18, len(values)) if (
                    plot_type != "line" and len(values) > 1
                ) else np.zeros(len(values))
                ax.scatter(x + jitter, values, marker=marker, facecolors="none",
                           edgecolors=color if plot_type != "bar" else "#262626",
                           alpha=0.85, linewidths=0.8, zorder=5)

    if any(series):
        if plot_type == "scatter":
            handles = [Line2D([], [], color=colors[i % len(colors)], marker=markers[i],
                              markerfacecolor="none", linestyle="none", label=name)
                       for i, name in enumerate(series)]
            ax.legend(handles=handles)
        else:
            ax.legend()
    if config.get("title"):
        ax.set_title(config["title"])
    ax.set_ylabel(config["y_label"])
    display_error = f"{confidence:.6g}% CI" if error == "ci" else error.upper()
    display_mean = "Mean"
    if error != "none" and any(row["lower"] is not None for row in summary):
        display_mean += f" ± {display_error}"
    caption = [display_mean]
    if config.get("show_points", True):
        caption.append("observations" if replicates == "unknown" else "biological units")
    x_label = config.get("x_label", "")
    ax.set_xlabel("\n".join(filter(None, (x_label, " · ".join(caption)))))


def build(fig, source, config):
    allowed = {"plot", "replicates", "technical_aggregation", "error", "confidence",
               "inference", "show_points", "x_label", "y_label", "title"}
    if set(config) - allowed:
        raise ValueError(f"Unknown plot settings: {sorted(set(config) - allowed)}")
    for label in ("x_label", "y_label", "title"):
        if not isinstance(config.get(label, ""), str):
            raise ValueError(f"{label} must be a string")
    if not config.get("y_label", "").strip():
        raise ValueError("Provide y_label, including units when applicable")
    if config.get("plot", "scatter") not in ("bar", "scatter", "line"):
        raise ValueError("plot must be bar, scatter, or line")
    if not isinstance(config.get("show_points", True), bool):
        raise ValueError("show_points must be true or false")
    error = config.get("error", "none")
    if error not in ("none", "sd", "sem", "ci"):
        raise ValueError("error must be none, sd, sem, or ci")
    confidence = config.get("confidence", 0.95)
    if type(confidence) not in (int, float) or not 0 < confidence < 1:
        raise ValueError("confidence must be a fraction strictly between zero and one")
    if error != "ci" and "confidence" in config:
        raise ValueError("confidence applies to CI")
    observations, raw_rows, replicates = load_observations(source, config)
    cells = defaultdict(dict)
    for row in observations:
        cells[row["group"], row["series"]][row["unit_id"]] = row["value"]
    if replicates == "unknown" and error in ("sem", "ci"):
        raise ValueError("SEM and CI require known biological units")
    summary = summarize(cells, error, confidence)
    test = infer(cells, config.get("inference"), replicates)
    draw(fig.subplots(), observations, summary, config, error, confidence * 100, replicates)
    return dict(raw_rows=raw_rows, replicates=replicates, error=error,
                confidence=confidence if error == "ci" else None, inference=test,
                groups_without_error=[(row["group"], row["series"]) for row in summary
                                      if error != "none" and row["lower"] is None]), {
                    "summary.csv": summary, "observations.csv": observations,
                }
