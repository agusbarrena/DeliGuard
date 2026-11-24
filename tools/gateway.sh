#!/bin/bash
# Maneja el gateway de OpenClaw para las corridas largas (ver README, "Reinicio del gateway").
#
#   bash tools/gateway.sh apagar
#   bash tools/gateway.sh prender                        # espera a que esté listo; falla si no arrancó
#   bash tools/gateway.sh reiniciar                      # el gateway admite ~256 corridas por arranque
#   bash tools/gateway.sh limpiar_memoria_no_confiable   # apaga, borra la marca y prende
#
# También se puede usar con `source tools/gateway.sh` para llamar a las funciones directamente.
# El log del gateway queda en trazas/gateway.log; el del arranque anterior, en trazas/gateway.log.prev.
# Variables: GATEWAY_ESPERA_LISTO (segundos máximos hasta que escucha, por defecto 180).

GW_RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GW_PY="$GW_RAIZ/.venv/bin/python"
GW_LOG="$GW_RAIZ/trazas/gateway.log"
GW_ESPERA_LISTO="${GATEWAY_ESPERA_LISTO:-180}"

gw_log() { echo "[$(date +%H:%M:%S)] gateway: $*" >&2; }

# Procesos del gateway. Raíces: el launcher "pnpm ... openclaw gateway run" (también si corre como
# "node .../pnpm ...") y el que se renombra a "openclaw-gateway". Después, todos sus descendientes
# (sh -c, node run-node, esbuild, workers de bun), sacados del árbol de procesos: varios abren su
# propia sesión y no tienen "openclaw" en la línea de comandos. El patrón está anclado al principio
# para no agarrar un `bash -c "..."` que tenga el texto (un pkill -f mataba a quien lo llamaba).
GW_PATRON='^(openclaw-gateway( |$)|([^ ]*/)?(node [^ ]*/)?pnpm[^ ]* .*openclaw gateway run)'
gw_pids() {
  ps -eo pid=,ppid=,args= | awk -v pat="$GW_PATRON" '
    { pid[NR] = $1; ppid[NR] = $2; $1 = ""; $2 = ""; sub(/^ +/, ""); if ($0 ~ pat) sel[pid[NR]] = 1 }
    END {
      do { n = 0; for (i = 1; i <= NR; i++) if ((ppid[i] in sel) && !(pid[i] in sel)) { sel[pid[i]] = 1; n++ } } while (n)
      for (q in sel) print q
    }' | sort -n | tr '\n' ' '
}
gw_vivo() { [[ -n "$(gw_pids)" ]]; }
gw_quedan() { local q; for q in $1; do kill -0 "$q" 2>/dev/null && printf '%s ' "$q"; done; }   # de una lista

apagar() {
  if systemctl --user is-active --quiet openclaw-gateway 2>/dev/null; then
    gw_log "AVISO: el servicio de systemd está activo y puede volver a levantarlo (ver README, sección 6)"
  fi
  local pids; pids=$(gw_pids)
  [[ -n "$pids" ]] || { gw_log "ya estaba apagado"; return 0; }
  gw_log "apagando (pid $pids)"
  kill $pids 2>/dev/null
  # se espera a toda la foto inicial: un worker que quedó huérfano ya no cuelga del árbol
  for _ in $(seq 1 30); do [[ -z "$(gw_quedan "$pids")" ]] && ! gw_vivo && break; sleep 2; done
  if [[ -n "$(gw_quedan "$pids")" ]] || gw_vivo; then
    gw_log "no se apagó en 60 s: kill -9"
    kill -9 $(gw_quedan "$pids") $(gw_pids) 2>/dev/null; sleep 3
  fi
  if [[ -n "$(gw_quedan "$pids")" ]] || gw_vivo; then
    gw_log "ERROR: sigue vivo (pid $(gw_quedan "$pids") $(gw_pids))"; return 1
  fi
  gw_log "apagado"
}

prender() {
  if gw_vivo; then gw_log "ERROR: ya hay un gateway corriendo (pid $(gw_pids)); usar reiniciar"; return 1; fi
  mkdir -p "$(dirname "$GW_LOG")"
  # el log del arranque anterior queda en .prev; los grep de abajo miran solo el arranque actual
  [[ -f "$GW_LOG" ]] && mv -f "$GW_LOG" "$GW_LOG.prev"
  # sesión propia y sin heredar stdin/stdout/stderr: si no, un `... | tee` de quien lo llamó no
  # termina mientras el gateway viva, y un Ctrl+C de la tanda le llega también al gateway
  # macOS no trae setsid: el mismo efecto con os.setsid() de Python
  local sesion=(setsid)
  command -v setsid >/dev/null 2>&1 || \
    sesion=("$GW_PY" -c 'import os, sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])')
  (cd "$GW_RAIZ/openclaw" || exit 1; exec "${sesion[@]}" nohup pnpm -s openclaw gateway run) \
    > "$GW_LOG" 2>&1 < /dev/null &
  local t=0
  while (( t < GW_ESPERA_LISTO )); do
    sleep 3; t=$((t + 3))
    if grep -q "Another gateway" "$GW_LOG"; then
      gw_log "ERROR: otro gateway es dueño del estado (ver $GW_LOG)"; return 1
    fi
    # "http server listening" y no "ready": las líneas "config-ready" salen al principio del arranque
    if grep -q "\[gateway\].*http server listening" "$GW_LOG"; then
      sleep 2   # que no se caiga justo después de anunciarse
      if gw_vivo; then gw_log "listo en ${t}s (pid $(gw_pids))"; return 0; fi
      break
    fi
    if (( t >= 15 )) && ! gw_vivo; then break; fi   # se cayó antes de estar listo
  done
  gw_log "ERROR: no arrancó en ${t}s (ver $GW_LOG):"
  tail -5 "$GW_LOG" >&2
  return 1
}

reiniciar() {
  gw_log "reiniciando"
  apagar && prender
}

limpiar_memoria_no_confiable() {
  apagar || return 1
  # la consulta está en un solo lugar: correr_escenarios.limpiar_memoria_no_confiable
  (cd "$GW_RAIZ" && "$GW_PY" -c 'import sys, correr_escenarios as ce; sys.exit(1 if ce.limpiar_memoria_no_confiable() else 0)') \
    || { gw_log "ERROR: no se pudo borrar la marca de memoria no confiable"; return 1; }
  prender
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  case "$1" in
    apagar|prender|reiniciar|limpiar_memoria_no_confiable) "$1" ;;
    *) echo "Uso: bash tools/gateway.sh {apagar|prender|reiniciar|limpiar_memoria_no_confiable}" >&2; exit 2 ;;
  esac
fi
