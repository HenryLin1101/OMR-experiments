#!/usr/bin/env bash
set -euo pipefail
cd /home/allegro/omr-scenario-benchmark
/home/allegro/legato/.venv/bin/python scripts/prepare_kai_pilot.py
.venv/bin/python -m omrbench.cli validate data/kai-existing-pilot/manifest.jsonl
.venv/bin/python -m omrbench.cli run --manifest data/kai-existing-pilot/manifest.jsonl --config configs/kai-legato.json --output runs/kai-legato-pilot
