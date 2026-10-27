#!/usr/bin/env bash
# Пример: ./scripts/build_and_run.sh examples/loops.src sum_to 10
set -euo pipefail
SRC=${1:?source file}
FUNC=${2:-main}
shift 2 || true
ARGS=("$@")
OUTDIR=${OUTDIR:-out}
CLASS=${CLASS:-Main}
mkdir -p "$OUTDIR"
python -m funny.main "$SRC" --opt all --jasmin "$OUTDIR/$CLASS.j" --class-name "$CLASS"
echo "Jasmin: $OUTDIR/$CLASS.j"
if command -v jasmin >/dev/null 2>&1; then
  jasmin -d "$OUTDIR" "$OUTDIR/$CLASS.j"
  echo "Assembled. Run with: java -cp $OUTDIR $CLASS  (or invoke static methods)"
else
  echo "Jasmin not found. Install Jasmin or use a classfile emitter."
fi
