"""Recompute submission table from archived per-sample results (no model weights)."""
import csv
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "docs/results"
LIEDER = RESULTS / "lieder-all-64"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def calculate(rows, model, condition, mapping=None, excluded=()):
    group = [
        row for row in rows
        if row["model"] == model and row["condition"] == condition
        and (mapping is None or mapping[row["id"]] not in excluded)
        and row["inference_status"] != "unsupported_scope"
    ]
    require(len(group) == len({row["id"] for row in group}), "Duplicate sample IDs")
    scores = [float(row["omr_ned"]) for row in group if row["metric_status"] == "ok"]
    return len(scores), len(group), mean(scores) if scores else None


def verify(actual, expected):
    scored, total, average = actual
    expected_scored, expected_total, expected_average = expected
    require((scored, total) == (expected_scored, expected_total), f"Count mismatch: {actual}, {expected}")
    require(
        (average is None and expected_average is None)
        or (average is not None and expected_average is not None
            and math.isclose(average, expected_average, abs_tol=1e-12)),
        f"Mean mismatch: {actual}, {expected}",
    )


def main():
    systems = LIEDER / "systems"
    pages = LIEDER / "pages-legato"
    ablation = RESULTS / "zeus-decoder-ablation"
    system_map = {
        row["id"]: row["composition_id"]
        for row in map(json.loads, (systems / "manifest.jsonl").read_text(encoding="utf-8").splitlines())
    }
    page_map = {}
    for name in read_json(LIEDER / "selection.json")["filenames"]:
        stem = hashlib.sha256(name.encode()).hexdigest()[:16]
        composition = re.sub(r"-p\d+(?:_p\d+|-p\d+)?", "", name.rsplit(" ", 1)[0])
        for condition in ("typeset", "source-pdf"):
            page_map[f"lieder-{stem}-{condition}"] = composition

    system_report = read_json(systems / "bootstrap-clean.json")
    page_report = read_json(pages / "bootstrap-clean.json")
    decoder_report = read_json(ablation / "decoder-comparison.json")
    excluded = set(system_report["excluded"])
    overlap = read_json(LIEDER / "training-overlap.json")["summary"]
    require(excluded == set(overlap["zeus_overlap"] + overlap["legato_overlap"]), "Overlap mismatch")
    require(excluded == set(page_report["excluded"]) == set(decoder_report["excluded"]), "Exclusion mismatch")
    output = []

    def record(scope, model, condition, actual, expected, evidence):
        verify(actual, expected)
        scored, total, average = actual
        output.append(dict(
            scope=scope, model=model, condition=condition, scorable=scored,
            total=total, mean_omr_ned="" if average is None else f"{average:.12f}",
            evidence=str(evidence.relative_to(ROOT)),
        ))

    for scope, folder, report, mapping in [
        ("system", systems, system_report, system_map),
        ("full-page", pages, page_report, page_map),
    ]:
        evidence = folder / "results.csv"
        rows = read_csv(evidence)
        for cell in report["cells"]:
            model, condition = cell["model"], cell["condition"]
            if model == "zeus-lmx":
                continue  # Historical baseline, replaced in final table below.
            score = cell["omr_ned_success_only"]
            actual = calculate(rows, model, condition, mapping, excluded)
            record(scope, model, condition, actual,
                   (score["n"], cell["scored_rate"]["n"], score["estimate"]), evidence)

    evidence = ablation / "results.csv"
    rows = read_csv(evidence)
    for condition in decoder_report["main_cohort"]["conditions"]:
        model, source = "zeus-original-decoder", condition["condition"]
        original = condition["original_decoder"]
        actual = calculate(rows, model, source, system_map, excluded)
        record("system", model, source, actual,
               (original["scored"], condition["n"], original["mean_omr_ned_success_only"]), evidence)

    for folder, model in [
        (RESULTS / "pilot-10/lieder-paired-10", "smtpp-kern"),
        (RESULTS / "smtpp-diagnosis/lieder-upscale", "smtpp-kern-upscale"),
    ]:
        evidence = folder / "results.csv"
        rows = read_csv(evidence)
        for cell in read_csv(folder / "summary.csv"):
            if cell["model"] != model:
                continue
            average = cell["mean_omr_ned_success_only"]
            record("full-page-pilot", model, cell["condition"],
                   calculate(rows, model, cell["condition"]),
                   (int(cell["evaluated_n"]), int(cell["eligible_n"]), float(average) if average else None),
                   evidence)

    for row in output:
        score = row["mean_omr_ned"]
        formatted = f"{float(score):.3f}" if score else "—"
        print(f'{row["scope"]:15} {row["model"]:23} {row["condition"]:10} '
              f'{row["scorable"]:3}/{row["total"]:<3} {formatted}')
    with (ROOT / "final_results.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(f"Verified {len(output)} result cells against archived statistics.")


if __name__ == "__main__":
    main()
