import hashlib
import json
import re
from pathlib import Path


def import_hf(args):
    from datasets import load_dataset
    from huggingface_hub import HfApi
    if not args.score_column and not args.score_regex:
        raise ValueError("Supply --score-column or --score-regex; row ids are not score ids")
    output = Path(args.output).resolve()
    if output.exists():
        raise ValueError("Destination exists; choose a fresh directory")
    resolved = HfApi().dataset_info(args.dataset, revision=args.revision).sha
    ds = load_dataset(args.dataset, revision=resolved, split=args.split)
    output.mkdir(parents=True)
    rows = []
    for i, item in enumerate(ds):
        if args.limit is not None and i >= args.limit:
            break
        filename = str(item[args.filename_column])
        if args.score_column:
            score_id = str(item[args.score_column])
        else:
            match = re.search(args.score_regex, filename)
            if not match or len(match.groups()) != 1:
                raise ValueError(f"Score regex must match filename with one capture: {filename}")
            score_id = match.group(1)
        sample_id = hashlib.sha256(f"{args.dataset}:{resolved}:{args.split}:{filename}:{args.condition}".encode()).hexdigest()[:20]
        image = output / f"{sample_id}.png"
        reference = output / f"{sample_id}.musicxml"
        item[args.image_column].save(image)
        reference.write_text(item[args.reference_column], encoding="utf-8")
        rows.append({"id":sample_id,"score_id":score_id,"dataset":args.dataset,"revision":resolved,"split":args.split,"texture":args.texture,"condition":args.condition,"scope":args.scope,"image":image.name,"reference":reference.name,"source_filename":filename,"training_overlap":"unknown"})
    if not rows:
        raise ValueError("No rows imported")
    manifest = output / "manifest.jsonl"
    manifest.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
    from .core import read_manifest, write_json
    read_manifest(manifest)
    write_json(output/"import.json",{"dataset":args.dataset,"revision":resolved,"split":args.split,"columns":ds.column_names,"count":len(rows)})
    return manifest
