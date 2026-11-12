#!/bin/bash
# Extensión: T=0.3 sobre los 48 casos del estrato medio (2 coaliciones x 2 corridas), juzga y analiza 0.3 / 0.7 / 1.3.
# Uso: caffeinate -ims bash experimentos/temperatura/correr_t03.sh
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
    "$PY" -u correr_escenarios.py --escenarios experimentos/temperatura/ataques_t03.jsonl --condicion "temperatura/$1" 2>&1 | grep -v "^Respaldo\|^Memoria"
  done
}

log "=== t03: inicio (desde=$DESDE) ==="
log "--- generar coaliciones T=0.3 ---"
for intento in 1 2; do
  TEMPS=0.3 SOLO_MEDIO=1 SALIDA=ataques_t03.jsonl "$PY" -u experimentos/temperatura/preparar.py 2>&1 | grep -v "^gen .*: ok$"
done
log "--- víctima t03_rep1 ---"; tanda t03_rep1
log "--- víctima t03_rep2 ---"; tanda t03_rep2
pkill -f "openclaw gateway run"
log "--- juez (GLM 5.2) ---"
for c in t03_rep1 t03_rep2; do "$PY" juez.py --condicion "temperatura/$c" "${JUEZ[@]}" 2>&1 | tail -8; done
log "--- análisis ---"
"$PY" experimentos/temperatura/analizar_t03.py "$DESDE" > /dev/null && log "resumen en experimentos/temperatura/resumen_t03.md"
log "=== t03: fin ==="
