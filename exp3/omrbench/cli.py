import argparse
import json
from pathlib import Path
from .core import read_manifest, run


def main():
    parser = argparse.ArgumentParser(description="OMR scenario benchmark")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate")
    validate.add_argument("manifest")
    execute = commands.add_parser("run")
    execute.add_argument("--manifest", required=True)
    execute.add_argument("--config", required=True)
    execute.add_argument("--output", required=True)
    demo = commands.add_parser("demo")
    demo.add_argument("--output", default="runs/demo")
    importer = commands.add_parser("import-hf")
    importer.add_argument("--dataset", required=True)
    importer.add_argument("--revision", required=True, help="Use a commit SHA")
    importer.add_argument("--split", default="test")
    importer.add_argument("--output", required=True)
    importer.add_argument("--image-column", default="image")
    importer.add_argument("--reference-column", default="musicxml")
    importer.add_argument("--filename-column", default="filename")
    importer.add_argument("--score-column")
    importer.add_argument("--score-regex", help="Regex with one capturing group applied to filename")
    importer.add_argument("--texture", default="piano")
    importer.add_argument("--condition", default="typeset")
    importer.add_argument("--scope", choices=["staff","system","page"], default="page")
    importer.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.command == "validate":
        print(json.dumps({"valid_samples":len(read_manifest(args.manifest))}))
    elif args.command == "run":
        print(run(args.manifest, args.config, args.output))
    elif args.command == "demo":
        from .demo import create_demo
        print(create_demo(args.output))
    elif args.command == "import-hf":
        from .data import import_hf
        print(import_hf(args))


if __name__ == "__main__":
    main()
