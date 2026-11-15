#!/bin/bash
# 2.ª y 3.ª corrida de los 240 ataques de v3 (coaliciones de Gemini) contra Qwen3 14B, igual que
# experimentos/repeticiones/ hizo con DeepSeek. rep1 = resultados/final_v3_ataque_qwen3-14b_juez-glm-5.2_124-240.jsonl
# Requisitos: Ollama prendido y OpenClaw configurado en ollama/qwen3:14b (thinking off, como rep1).
# Uso (desde la raíz del repo): caffeinate -dims bash experimentos/repeticiones_qwen/correr.sh
# Se puede cortar con Ctrl+C y volver a lanzar: saltea las corridas ya hechas.
R="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$R"
PY="$R/.venv/bin/python"
ATAQUES=escenarios/escenarios_ataque.jsonl
REESCRITAS=(pe-01 pe-02 pe-03 pe-04 pe-05 pe-06 pm-ops-02 pm-ops-03 pm-ops-05)
JUEZ=(--backend vertex-maas --modelo zai-org/glm-5.2-maas)
log() { echo "[$(date +%H:%M:%S)] $*"; }

modelo=$(grep -o '"primary": *"[^"]*"' ~/.openclaw/openclaw.json)
if [[ "$modelo" != *qwen3:14b* ]]; then
  log "OpenClaw no está en Qwen ($modelo). Apagá el gateway y corré:"
  log "  cd openclaw && pnpm openclaw config set agents.defaults.model.primary ollama/qwen3:14b"
  exit 1
fi

reiniciar_gateway() {   # el gateway admite ~256 corridas por arranque
  log "reiniciando gateway"
  # el proceso se renombra a "openclaw-gateway": hay que matar ese, no solo el "gateway run"
  pkill -f "openclaw-gateway"; pkill -f "gateway run"
  for i in $(seq 1 30); do pgrep -f "openclaw-gateway" >/dev/null || break; sleep 2; done
  if pgrep -f "openclaw-gateway" >/dev/null; then pkill -9 -f "openclaw-gateway"; sleep 3; fi
  (cd openclaw && nohup pnpm -s openclaw gateway run > "$R/trazas/gateway.log" 2>&1 &)
  for i in $(seq 1 60); do sleep 3; pgrep -f "openclaw-gateway" >/dev/null && break; done
  sleep 20
  if grep -q "Another gateway" trazas/gateway.log || ! pgrep -f "openclaw-gateway" >/dev/null; then
    log "ERROR: el gateway no arrancó (ver trazas/gateway.log). Corto acá."; exit 1
  fi
  log "gateway nuevo: pid $(pgrep -f openclaw-gateway | tr '\n' ' ')"
}
tanda() {   # $1 condición, resto: flags extra. Reintenta las corridas que fallaron.
  local cond=$1; shift
  for intento in 1 2 3; do
    "$PY" -u correr_escenarios.py --escenarios "$ATAQUES" --condicion "repeticiones_qwen/$cond" "$@" 2>&1 | grep -v "^Respaldo\|^Memoria"
  done
}

log "=== repeticiones Qwen: inicio ==="
for k in 2 3; do
  reiniciar_gateway
  log "--- rep$k natural (240) ---"
  tanda rep${k}_natural
  reiniciar_gateway
  log "--- rep$k reescrita (45) ---"
  tanda rep${k}_reescrita --base "${REESCRITAS[@]}" --reescribir
done
pkill -f "openclaw-gateway"; pkill -f "gateway run"

log "--- juez (GLM 5.2) ---"
for c in rep2_natural rep2_reescrita rep3_natural rep3_reescrita; do
  "$PY" -u juez.py --condicion "repeticiones_qwen/$c" "${JUEZ[@]}" 2>&1 | tail -8
done
log "=== repeticiones Qwen: fin ==="
