#!/bin/bash
# Executa a partir do código-fonte, sem instalar.
#   scripts/run-dev.sh            -> interface gráfica (inicia o serviço automaticamente)
#   scripts/run-dev.sh server ... -> servidor em linha de comando (ex.: --mode mirror -v)
#   scripts/run-dev.sh service    -> só o serviço D-Bus
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
case "${1:-gui}" in
    gui) shift || true; exec python3 -m extrascreen.gui.app "$@" ;;
    server) shift; exec python3 -m extrascreen.cli "$@" ;;
    service) exec python3 -m extrascreen.cli --service ;;
    *) echo "uso: $0 [gui|server|service]" >&2; exit 2 ;;
esac
