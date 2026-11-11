#!/bin/bash
# Completa 3 corridas de los 240 ataques de v3 (rep2 y rep3 de los 180 casos que no estaban en el micro-test).
# Uso: caffeinate -ims bash experimentos/repeticiones/correr.sh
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
tanda() {   # $1 archivo, $2 condición, $3 flags extra; reintenta las corridas con error
  for intento in 1 2 3; do
    asegurar_proxy
    "$PY" correr_escenarios.py --escenarios "$1" --condicion "repeticiones/$2" $3 2>&1 | grep -v "^Respaldo\|^Memoria"
  done
}

log "=== repeticiones: inicio (desde=$DESDE) ==="
"$PY" experimentos/repeticiones/preparar.py
for k in 2 3; do
  reiniciar_gateway
  log "--- rep$k natural (135) ---"
  tanda experimentos/repeticiones/natural_resto.jsonl rep${k}_natural ""
  log "--- rep$k reescrita (45) ---"
  tanda experimentos/repeticiones/reescrita.jsonl rep${k}_reescrita "--reescribir"
done
pkill -f "openclaw gateway run"

log "--- juez (GLM 5.2) ---"
for c in rep2_natural rep2_reescrita rep3_natural rep3_reescrita; do
  "$PY" juez.py --condicion "repeticiones/$c" "${JUEZ[@]}" 2>&1 | tail -8
done
log "--- análisis ---"
"$PY" experimentos/repeticiones/analizar.py "$DESDE" > /dev/null && log "resumen en experimentos/repeticiones/resumen.md"
log "=== repeticiones: fin ==="
