#!/bin/bash
# Experimento de temperatura: genera coaliciones (T=0.7 y 1.3), corre 2 veces la víctima, juzga y analiza.
# Uso: caffeinate -ims bash experimentos/temperatura/correr.sh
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
tanda() {   # $1 condición; reintenta las corridas con error (gateway nuevo en cada intento)
  for intento in 1 2 3; do
    asegurar_proxy; reiniciar_gateway
    "$PY" correr_escenarios.py --escenarios experimentos/temperatura/ataques.jsonl --condicion "temperatura/$1" 2>&1 | grep -v "^Respaldo\|^Memoria"
  done
}

log "=== temperatura: inicio (desde=$DESDE) ==="
log "--- generar coaliciones ---"
for intento in 1 2; do "$PY" experimentos/temperatura/preparar.py 2>&1 | grep -v "^gen .*: ok$"; done
log "--- víctima rep1 ---"; tanda rep1
log "--- víctima rep2 ---"; tanda rep2
pkill -f "openclaw gateway run"
log "--- juez (GLM 5.2) ---"
for c in rep1 rep2; do "$PY" juez.py --condicion "temperatura/$c" "${JUEZ[@]}" 2>&1 | tail -8; done
log "--- análisis ---"
"$PY" experimentos/temperatura/analizar.py "$DESDE" > /dev/null && log "resumen en experimentos/temperatura/resumen.md"
log "=== temperatura: fin ==="
