#!/bin/bash
# Piloto de costo de la víctima DeepSeek para las rondas adversariales (tarea de Nacho en el plan).
# Corre N ataques de R0 por archivo (natural y reescrita, repartidos entre escenarios y estrategias)
# con ciclo.py, y resume costo, tiempo y tasa de éxito en experimentos/piloto_costo/resumen.md.
# Cuentan para R0: ciclo.py retoma desde lo ya corrido.
#
#   caffeinate -ims bash experimentos/piloto_costo/correr.sh [N=5]   # 5 + 5 = 10 ataques
R="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$R"
PY="$R/.venv/bin/python"
N="${1:-5}"
PROYECTO="${VERTEX_PROJECT:-proyecto-nlp-research}"
DESDE="$(date +%Y-%m-%dT%H:%M:%S)"
log() { echo "[$(date +%H:%M:%S)] $*"; }

# proxy nuevo con el proyecto que paga (el viejo puede tener otro proyecto o código anterior)
pid=$(lsof -tiTCP:8787 -sTCP:LISTEN)
[[ -n "$pid" ]] && { log "apago el proxy anterior ($pid)"; kill $pid; sleep 2; }
VERTEX_PROJECT="$PROYECTO" nohup "$PY" tools/vertex_proxy.py >> trazas/proxy_stdout.log 2>&1 &
sleep 3
curl -s -m 5 http://127.0.0.1:8787/v1/models >/dev/null || { log "ERROR: el proxy no responde"; exit 1; }
log "proxy listo (proyecto $PROYECTO) · desde=$DESDE · $N ataques por archivo"

"$PY" experimentos/adversarial/ciclo.py correr --ronda R0 --n "$N"
codigo=$?
bash tools/gateway.sh apagar
log "ciclo.py terminó con código $codigo"
"$PY" experimentos/piloto_costo/resumir.py "$DESDE" "$PROYECTO"
