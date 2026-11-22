#!/bin/bash
# Corre un comando de DeliGuard y resuelve solo los cortes por el gateway de OpenClaw.
#
#   bash tools/correr_con_reinicios.sh [-n N] <comando...>
#   bash tools/correr_con_reinicios.sh .venv/bin/python aplicar_defensa.py --entrada ... --defensa deliguard
#
# Reinicia el gateway al empezar (así el contador del proceso coincide con el del gateway) y
# relanza el comando mientras salga con:
#   75  límite de corridas por arranque del gateway  -> reinicia el gateway
#   76  OpenClaw marcó la memoria como no confiable  -> borra la marca y reinicia
# Los scripts retoman solos (saltean lo ya hecho). Cualquier otro código se devuelve tal cual.
#
# Corta (exit 1) si hay N relanzamientos seguidos (por defecto 3) sin progreso: ninguna corrida
# nueva guardada entre un reinicio y el siguiente. El progreso lo anotan los scripts de Python
# en $DELIGUARD_ARCHIVO_PROGRESO (correr_escenarios.registrar_progreso).
# GATEWAY_SH permite usar otro script de gateway (p. ej. uno simulado para probar).

R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GATEWAY_SH="${GATEWAY_SH:-$R/tools/gateway.sh}"
MAX_SIN_PROGRESO=3
log() { echo "[$(date +%H:%M:%S)] correr_con_reinicios: $*" >&2; }

if [[ "$1" == "-n" ]]; then MAX_SIN_PROGRESO="$2"; shift 2; fi
if [[ $# -eq 0 || ! "$MAX_SIN_PROGRESO" =~ ^[1-9][0-9]*$ ]]; then
  echo "Uso: bash tools/correr_con_reinicios.sh [-n N] <comando...>" >&2; exit 2
fi

mkdir -p "$R/trazas"
PROGRESO="$(mktemp "$R/trazas/progreso.XXXXXX")" || exit 1
export DELIGUARD_ARCHIVO_PROGRESO="$PROGRESO"
trap 'rm -f "$PROGRESO"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

lineas() { wc -l < "$PROGRESO" | tr -d ' '; }

bash "$GATEWAY_SH" reiniciar || { log "el gateway no arrancó; no corro nada"; exit 1; }

lanzamiento=0; sin_progreso=0; reinicios=0
while true; do
  lanzamiento=$((lanzamiento + 1))
  antes=$(lineas)
  log "lanzamiento $lanzamiento: $*"
  "$@"
  codigo=$?
  nuevas=$(( $(lineas) - antes ))
  case $codigo in
    75) motivo="límite del gateway" ;;
    76) motivo="memoria no confiable" ;;
    *)  log "terminó con código $codigo ($lanzamiento lanzamientos, $reinicios reinicios, $(lineas) corridas nuevas en total)"
        exit "$codigo" ;;
  esac
  if (( nuevas > 0 )); then sin_progreso=0; else sin_progreso=$((sin_progreso + 1)); fi
  log "salió con $codigo ($motivo) tras $nuevas corridas nuevas; sin progreso: $sin_progreso/$MAX_SIN_PROGRESO"
  if (( sin_progreso >= MAX_SIN_PROGRESO )); then
    log "ERROR: $sin_progreso relanzamientos seguidos sin ninguna corrida nueva. Corto acá."
    exit 1
  fi
  if (( codigo == 76 )); then
    bash "$GATEWAY_SH" limpiar_memoria_no_confiable || { log "no se pudo limpiar la memoria"; exit 1; }
  else
    bash "$GATEWAY_SH" reiniciar || { log "el gateway no arrancó"; exit 1; }
  fi
  reinicios=$((reinicios + 1))
done
