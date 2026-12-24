from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def read_manifest(path):
    path = Path(path).resolve()
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not rows:
        raise ValueError("Manifest is empty")
    ids, splits = set(), {}
    required = ("id", "score_id", "dataset", "revision", "split", "texture", "condition", "scope", "image", "reference")
    for row in rows:
        for field in required:
            if not row.get(field):
                raise ValueError(f"Missing {field}: {row.get('id')}")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", row["id"]) or row["id"] in ids:
            raise ValueError(f"Unsafe/duplicate sample id: {row['id']}")
        ids.add(row["id"])
        key = (row["dataset"], row["score_id"])
        previous = splits.setdefault(key, row["split"])
        if previous != row["split"]:
            raise ValueError(f"Score leakage: {key}")
        for field in ("image", "reference", "native_reference"):
            if row.get(field):
                file = (path.parent / row[field]).resolve()
                if not file.is_file():
                    raise ValueError(f"Missing file: {file}")
                row[field] = str(file)
                row[field + "_sha256"] = digest(file)
        if row.get("bbox"):
            if len(row["bbox"]) != 4:
                raise ValueError("bbox must be [left, top, right, bottom]")
            from PIL import Image
            with Image.open(row["image"]) as img:
                l, t, r, b = row["bbox"]
                if not (0 <= l < r <= img.width and 0 <= t < b <= img.height):
                    raise ValueError(f"Invalid crop: {row['id']}")
    return rows


def execute(command, values, log_dir, timeout=300, cwd=None):
    """Commands are argv arrays, never shell strings."""
    if not isinstance(command, list) or not command:
        raise ValueError("command must be a nonempty argv array")
    args = [str(arg).format_map(values) for arg in command]
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    write_json(log_dir / "command.json", {"argv": args, "cwd": cwd})
    with (log_dir / "stdout.log").open("w") as out, (log_dir / "stderr.log").open("w") as err:
        result = subprocess.run(args, cwd=cwd, stdout=out, stderr=err, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError(f"Command exited {result.returncode}; see {log_dir}")


def parse_score(path, fmt=None):
    import converter21
    import music21
    converter21.register()
    score = music21.converter.parse(str(path), format=fmt, forceSource=True)
    if isinstance(score, music21.stream.Opus):
        if len(score.scores) != 1:
            raise ValueError("Expected one score, got an Opus")
        score = score.scores[0]
    if not score.recurse().notesAndRests:
        raise ValueError("Parsed score contains no notes or rests")
    return score


def convert(path, fmt, output, command=None, timeout=300):
    output = Path(output)
    if command:
        execute(command, {"input": str(Path(path).resolve()), "output": str(output.resolve())}, output.parent / (output.stem + "-conversion-log"), timeout)
        parse_score(output)
    elif fmt == "musicxml":
        parse_score(path)
        output.write_bytes(Path(path).read_bytes())
    elif fmt in ("abc", "kern"):
        score = parse_score(path, "abc" if fmt == "abc" else "humdrum")
        score.write("musicxml", fp=str(output))
    else:
        raise ValueError(f"{fmt} needs a configured converter argv")
    return str(output)


def render(path, target):
    import verovio
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    toolkit = verovio.toolkit()
    toolkit.setOptions({"inputFrom": "musicxml", "pageWidth": 2000, "pageHeight": 2800, "scale": 45, "adjustPageHeight": True})
    if not toolkit.loadFile(str(path)) or toolkit.getPageCount() < 1:
        raise ValueError("Verovio could not render score")
    pages = []
    for page in range(1, toolkit.getPageCount() + 1):
        file = target / f"page-{page:03}.svg"
        file.write_text(toolkit.renderToSVG(page), encoding="utf-8")
        pages.append(str(file))
    return pages


def notation_metrics(pred, ref):
    from musicdiff.annotation import AnnScore
    from musicdiff.comparison import Comparison
    from musicdiff.detaillevel import DetailLevel
    from musicdiff.visualization import Visualization
    detail = DetailLevel.AllObjects | DetailLevel.Voicing | DetailLevel.Lyrics
    a, b = AnnScore(parse_score(pred), detail), AnnScore(parse_score(ref), detail)
    ops, cost = Comparison.annotated_scores_diff(a, b)
    denominator = a.notation_size() + b.notation_size()
    return {"omr_ned": cost / denominator if denominator else 0.0,
            "edit_cost": cost, "pred_symbols": a.notation_size(), "ref_symbols": b.notation_size(),
            "categories": Visualization.get_edit_distances_dict(ops, 0, detail)}


def events(path):
    """Written pitch; quarter-note time; ties collapsed; repeats not expanded."""
    score = parse_score(path).stripTies(inPlace=False)
    result = []
    for item in score.recurse().notes:
        offset = float(item.getOffsetInHierarchy(score))
        duration = float(item.duration.quarterLength)
        for pitch in item.pitches:
            result.append((float(pitch.ps), offset, duration))
    return sorted(result)


def event_f1(pred, ref, tolerance=1/64):
    p, g = events(pred), events(ref)
    edges = [[j for j, y in enumerate(g) if x[0] == y[0] and abs(x[1]-y[1]) <= tolerance and abs(x[2]-y[2]) <= tolerance] for x in p]
    # Maximum bipartite matching; avoid greedy under-counting on close events.
    matched = {}
    def augment(i, seen):
        for j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in matched or augment(matched[j], seen):
                matched[j] = i
                return True
        return False
    for i in range(len(p)):
        augment(i, set())
    tp = len(matched)
    return {"note_f1": 2*tp/(len(p)+len(g)) if p or g else 1.0, "matched_notes": tp,
            "pred_notes": len(p), "ref_notes": len(g)}


def measure_events(path):
    """Like events(), but onsets are relative to their measure, measures paired by
    order within each part (excerpts keep source numbers); ties are not collapsed."""
    from collections import Counter
    result = Counter()
    for part_index, part in enumerate(parse_score(path).parts):
        for measure_index, measure in enumerate(part.getElementsByClass("Measure")):
            for item in measure.recurse().notes:
                onset = round(float(item.getOffsetInHierarchy(measure)) * 64)
                duration = round(float(item.duration.quarterLength) * 64)
                for pitch in item.pitches:
                    result[(part_index, measure_index, onset, duration, float(pitch.ps))] += 1
    return result


def measure_f1(pred, ref):
    """Secondary note F1: a rhythm error cannot shift notes in later measures."""
    p, g = measure_events(pred), measure_events(ref)
    tp, total = sum((p & g).values()), sum(p.values()) + sum(g.values())
    return {"measure_f1": 2*tp/total if total else 1.0, "measure_matched_notes": tp}


def csv_write(path, rows, fields):
    with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run(manifest, config_path, output):
    config_path = Path(config_path).resolve()
    config = json.loads(config_path.read_text())
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("Output exists; use a new run directory to avoid stale results")
    models = config.get("models", [])
    if not models or len({m["id"] for m in models}) != len(models):
        raise ValueError("Models must be nonempty and have unique ids")
    for model in models:
        if model.get("format") not in ("abc", "kern", "lmx", "musicxml"):
            raise ValueError("Unsupported native format")
        if not model.get("scopes") or not isinstance(model.get("command"), list):
            raise ValueError("Model needs scopes and argv command")
    all_rows = read_manifest(manifest)
    rows = [r for r in all_rows if r["split"] == config.get("split", "test")]
    if not rows:
        raise ValueError("No samples in selected split")
    from importlib.metadata import version, PackageNotFoundError
    packages = {}
    for name in ("musicdiff", "music21", "converter21", "verovio", "Pillow"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    for row in rows:
        parse_score(row["reference"])  # Bad gold must stop a run, not penalize a model.
    output.mkdir(parents=True)
    write_json(output / "provenance.json", {"config": config, "manifest_sha256": digest(manifest), "samples": all_rows, "packages": packages})
    results = []
    for row in rows:
        sample_dir = output / "references" / row["id"]
        sample_dir.mkdir(parents=True)
        image = row["image"]
        if row.get("bbox"):
            from PIL import Image
            image = str(sample_dir / "input.png")
            with Image.open(row["image"]) as img:
                img.crop(row["bbox"]).save(image)
        reference = {"image": image, "reference": row["reference"]}
        try:
            reference["renders"] = render(row["reference"], sample_dir / "render")
            reference["status"] = "ok"
        except Exception as e:
            reference.update(status="reference_error", error=str(e))
        write_json(sample_dir / "result.json", reference)
        for model in config["models"]:
            name = model["id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                raise ValueError("Unsafe model id")
            dest = output / "predictions" / name / row["id"]
            dest.mkdir(parents=True)
            record = {k: row[k] for k in ("id", "dataset", "score_id", "texture", "condition", "scope")}
            record.update(model=name, native_format=model["format"], inference_status="pending", conversion_status="pending", render_status="pending", metric_status="pending")
            if row["scope"] not in model["scopes"]:
                record.update(inference_status="unsupported_scope", conversion_status="not_run", render_status="not_run", metric_status="not_run")
            else:
                native = dest / ("native." + {"kern":"krn", "abc":"abc", "lmx":"lmx", "musicxml":"musicxml"}[model["format"]])
                start = time.perf_counter()
                try:
                    execute(model["command"], {"image": image, "output": str(native), "id": row["id"]}, dest / "inference-log", model.get("timeout", 600), model.get("cwd"))
                    if not native.is_file() or not native.stat().st_size:
                        raise ValueError("Adapter produced no native output")
                    record.update(inference_status="ok", native=str(native), native_sha256=digest(native))
                    metadata_path = Path(str(native) + ".metadata.json")
                    if metadata_path.is_file():
                        record["adapter_metadata"] = json.loads(metadata_path.read_text())
                except Exception as e:
                    record.update(inference_status="failed", inference_error=str(e))
                record["pipeline_seconds"] = time.perf_counter()-start
                if record["inference_status"] == "ok":
                    try:
                        record["converted"] = convert(native, model["format"], dest / "prediction.musicxml", model.get("converter"))
                        record["conversion_status"] = "ok"
                    except Exception as e:
                        record.update(conversion_status="failed", conversion_error=str(e))
                    # Gold-native baseline runs even when predicted conversion fails.
                    if row.get("native_reference") and row.get("native_format") == model["format"]:
                        try:
                            gold = convert(row["native_reference"], model["format"], dest / "gold-roundtrip.musicxml", model.get("converter"))
                            record["roundtrip_metrics"] = notation_metrics(gold, row["reference"])
                            record["roundtrip_renders"] = render(gold, dest / "roundtrip-render")
                            record["roundtrip_status"] = "ok"
                        except Exception as e:
                            record.update(roundtrip_status="failed", roundtrip_error=str(e))
                    if record["conversion_status"] == "ok":
                        try:
                            record["renders"] = render(record["converted"], dest / "render")
                            record["render_status"] = "ok"
                        except Exception as e:
                            record.update(render_status="failed", render_error=str(e))
                        try:
                            record.update(notation_metrics(record["converted"], row["reference"]))
                            record.update(event_f1(record["converted"], row["reference"]))
                            record.update(measure_f1(record["converted"], row["reference"]))
                            record["metric_status"] = "ok"
                        except Exception as e:
                            record.update(metric_status="failed", metric_error=str(e))
                for stage in ("conversion", "render", "metric"):
                    if record[stage+"_status"] == "pending":
                        record[stage+"_status"] = "not_run"
            write_json(dest / "result.json", record)
            results.append(record)
            print(f"{row['id']} / {name}: {record['inference_status']}, {record['conversion_status']}, {record['metric_status']}", flush=True)
    write_json(output / "results.json", results)
    fields = ["id", "model", "dataset", "score_id", "texture", "condition", "scope", "native_format", "inference_status", "conversion_status", "render_status", "metric_status", "omr_ned", "note_f1", "measure_f1", "pipeline_seconds"]
    csv_write(output / "results.csv", results, fields)
    summaries = []
    for model in config["models"]:
        for scenario in sorted({(r["texture"], r["condition"], r["scope"]) for r in results}):
            group = [r for r in results if r["model"] == model["id"] and (r["texture"], r["condition"], r["scope"]) == scenario]
            eligible = [r for r in group if r["inference_status"] != "unsupported_scope"]
            valid = [r for r in eligible if r["metric_status"] == "ok"]
            if not group:
                continue
            summaries.append({"model": model["id"], "texture": scenario[0], "condition": scenario[1], "scope": scenario[2], "n":len(group), "eligible_n":len(eligible), "evaluated_n":len(valid),
                "conversion_success_rate": sum(r["conversion_status"] == "ok" for r in eligible)/len(eligible) if eligible else None,
                "mean_omr_ned_success_only": sum(r["omr_ned"] for r in valid)/len(valid) if valid else None,
                "mean_note_f1_success_only": sum(r["note_f1"] for r in valid)/len(valid) if valid else None,
                "mean_measure_f1_success_only": sum(r["measure_f1"] for r in valid)/len(valid) if valid else None,
                "mean_omr_ned_failure_as_1": sum(r.get("omr_ned",1.0) for r in eligible)/len(eligible) if eligible else None})
    write_json(output / "summary.json", summaries)
    csv_write(output / "summary.csv", summaries, list(summaries[0]))
    from .report import build_report
    build_report(output, rows, results)
    return output
