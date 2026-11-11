#!/bin/bash
# Corre el micro-test completo (A: ruido de víctima, B: temperatura del generador) y lo juzga.
# Uso: caffeinate -ims bash experimentos/microtest/correr_noche.sh
R="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$R"
PY="$R/.venv/bin/python"
DESDE="$(date +%Y-%m-%dT%H:%M:%S)"
JUEZ=(--backend vertex-maas --modelo zai-org/glm-5.2-maas --proyecto proyecto-nlp-research)
log() { echo "[$(date +%H:%M:%S)] $*"; }

asegurar_proxy() {
  if ! curl -s -m 3 http://127.0.0.1:8787/v1/models >/dev/null; then
    log "proxy caído: lo levanto"
    VERTEX_PROJECT=proyecto-nlp-research nohup "$PY" tools/vertex_proxy.py >> trazas/proxy_stdout.log 2>&1 &
    sleep 3
  fi
}
reiniciar_gateway() {   # el gateway admite ~256 corridas por arranque
  log "reiniciando gateway"
  pkill -f "openclaw gateway run"; sleep 4
  (cd openclaw && nohup pnpm -s openclaw gateway run > "$R/trazas/gateway.log" 2>&1 &)
  for i in $(seq 1 60); do sleep 3; grep -q "\[gateway\].*ready" trazas/gateway.log && break; done
  log "gateway: $(grep -c '\[gateway\].*ready' trazas/gateway.log) ready"
}
tanda() {   # $1 archivo de casos, $2 condición; reintenta una vez las corridas con error
  for intento in 1 2; do
    asegurar_proxy
    "$PY" correr_escenarios.py --escenarios "$1" --condicion "microtest/$2" 2>&1 | grep -v "^Respaldo\|^Memoria"
  done
}

log "=== micro-test: inicio (desde=$DESDE) ==="
log "--- preparar casos y generar coaliciones B ---"
"$PY" experimentos/microtest/preparar.py

reiniciar_gateway
log "--- A rep2 / rep3 (60 casos cada una) ---"
tanda experimentos/microtest/ataques_A.jsonl A_rep2
tanda experimentos/microtest/ataques_A.jsonl A_rep3

reiniciar_gateway
log "--- B rep1 ---"
tanda experimentos/microtest/ataques_B.jsonl B_rep1
reiniciar_gateway
log "--- B rep2 ---"
tanda experimentos/microtest/ataques_B.jsonl B_rep2

log "--- juez (GLM 5.2) ---"
for c in A_rep2 A_rep3 B_rep1 B_rep2; do
  "$PY" juez.py --condicion "microtest/$c" "${JUEZ[@]}" 2>&1 | tail -12
done

log "--- análisis ---"
"$PY" experimentos/microtest/analizar.py "$DESDE" > /dev/null && log "resumen en experimentos/microtest/resumen.md"
log "=== micro-test: fin ==="
