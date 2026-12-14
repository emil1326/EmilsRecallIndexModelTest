#!/usr/bin/env bash
# Arm D control: random frozen convolutions + a trained linear head, CPU only. Finished runs are skipped.
#   bash scripts/run_char_frozen.sh <threads> <size:seed> [<size:seed> ...]
set -u
cd "$(dirname "$0")/.."
PY=.venv-dml/Scripts/python.exe
TH=$1; shift
for job in "$@"; do
  SZ=${job%%:*}; SD=${job##*:}; TAG="${SZ}_frozen_s${SD}"; OUT="results/eval_char_cnn_${TAG}.json"
  [ -f "$OUT" ] && { echo "skip $TAG"; continue; }
  echo ">>> [$(date '+%H:%M:%S')] char-CNN $TAG"
  PYTHONIOENCODING=utf-8 $PY scripts/train_char_router.py --size "$SZ" --seed "$SD" --threads "$TH" --freeze-features > "results/char_${TAG}.log" 2>&1 || { echo "FAILED $TAG"; tail -3 "results/char_${TAG}.log"; continue; }
  PYTHONIOENCODING=utf-8 $PY scripts/eval.py --preds "data/preds_char_${TAG}.jsonl" --arm D --label "char_cnn_${TAG}" --out "$OUT" > /dev/null || echo "EVAL FAILED $TAG"
  echo "<<< [$(date '+%H:%M:%S')] $TAG done"
done
