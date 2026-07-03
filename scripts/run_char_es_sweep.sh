#!/usr/bin/env bash
# Honest char-CNN scaling curve: each size trained with EARLY STOPPING on val HIT@10 (min-epochs
# grace + patience), so the curve reflects true capacity, not an arbitrary fixed epoch count.
# Low-power (tiny models); single GPU consumer; small -> large so early points land first.
# Final honest numbers come from the separate clean held-out (test set), not the val split.
set -uo pipefail
cd "$(dirname "$0")/.."
PY=".venv-dml/Scripts/python"
LOG="results/char_es_sweep.log"; : > "$LOG"

SIZES=("$@"); [ ${#SIZES[@]} -eq 0 ] && SIZES=(0.5M 2M 8M 16M 32M 64M)

for SZ in "${SIZES[@]}"; do
    echo ">>> [$(date '+%H:%M:%S')] char-CNN $SZ (early-stopped)" | tee -a "$LOG"
    t=$(date +%s)
    "$PY" scripts/train_char_router.py --size "$SZ" --device dml 2>&1 \
        | grep -vE "Warning|torch_dtype|nested" | tee -a "$LOG"
    echo ">>> $SZ took $(( ($(date +%s)-t)/60 ))min" | tee -a "$LOG"
    python scripts/eval.py --preds "data/preds_char_${SZ}.jsonl" --arm D \
        --label "char_cnn_${SZ}_es" --out "results/eval_char_cnn_${SZ}_es.json" 2>&1 | tail -1 | tee -a "$LOG"
done
echo ">>> [$(date '+%H:%M:%S')] SCALING SWEEP DONE (sizes: ${SIZES[*]})" | tee -a "$LOG"
