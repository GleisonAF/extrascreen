#!/bin/bash
# Testes automatizados + verificação de dependências.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
cd "$ROOT"
echo "== verificação de dependências"
python3 -m extrascreen.cli --self-test
echo "== compilação"
python3 -m compileall -q src tests helper/vdisplay-helper >/dev/null
echo "== testes"
python3 -m pytest -q tests "$@"
