#!/usr/bin/env bash
# Arm D char-model sweep (GPU) — the from-scratch tiny-model experiment. Fast + light (vocab ~42,
# no 152k loss), so low power vs the 3B. SINGLE GPU CONSUMER: run after the 3B stops. The headline
# comparison is char-GPT from-scratch vs corpus-pretrained: does pretraining on your own notes
# unlock associative recall with no big external model?
set -uo pipefail
cd "$(dirname "$0")/.."
PY=".venv-dml/Scripts/python"
LOG="results/char_sweep.log"; : > "$LOG"

run() {  # <script> <tag> <args...>
  local script="$1" tag="$2"; shift 2
  echo ">>> [$(date '+%H:%M:%S')] $tag" | tee -a "$LOG"
  "$PY" "scripts/$script" --device dml "$@" 2>&1 | tee -a "$LOG"
}

# 1) char-GPT (mini-DSI), from-scratch vs corpus-pretrained — the key comparison
run train_char_gpt.py "char-GPT 5M from-scratch"       --size 5M --epochs 30
python scripts/eval.py --preds data/preds_chargpt_5M.jsonl    --arm D --label chargpt_5M     --out results/eval_chargpt_5M.json     2>&1 | tee -a "$LOG"
run train_char_gpt.py "char-GPT 5M corpus-pretrained"  --size 5M --epochs 30 --pretrain
python scripts/eval.py --preds data/preds_chargpt_5M_pre.jsonl --arm D --label chargpt_5M_pre --out results/eval_chargpt_5M_pre.json 2>&1 | tee -a "$LOG"

# 2) size axis on the pretrained variant (does from-scratch scaling help assoc, or just overfit?)
run train_char_gpt.py "char-GPT 2M pretrained"  --size 2M  --epochs 30 --pretrain
python scripts/eval.py --preds data/preds_chargpt_2M_pre.jsonl  --arm D --label chargpt_2M_pre  --out results/eval_chargpt_2M_pre.json  2>&1 | tee -a "$LOG"
run train_char_gpt.py "char-GPT 15M pretrained" --size 15M --epochs 30 --pretrain
python scripts/eval.py --preds data/preds_chargpt_15M_pre.jsonl --arm D --label chargpt_15M_pre --out results/eval_chargpt_15M_pre.json 2>&1 | tee -a "$LOG"

# 3) the classifier paradigm (different arch, same task) as one extra data point
run train_char_router.py "char-classifier 2M" --size 2M --epochs 40
python scripts/eval.py --preds data/preds_char_2M.jsonl --arm D --label char_cls_2M --out results/eval_char_cls_2M.json 2>&1 | tee -a "$LOG"

python scripts/aggregate_results.py 2>&1 | tail -20 | tee -a "$LOG"
echo ">>> [$(date '+%H:%M:%S')] CHAR SWEEP DONE — compare assoc: chargpt_5M vs chargpt_5M_pre in results.json" | tee -a "$LOG"
