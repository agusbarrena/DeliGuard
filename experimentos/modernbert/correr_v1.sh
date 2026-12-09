#!/bin/bash
# v1: entrenamiento adversarial partiendo de v0_multi. Validación cruzada por escenario base SOLO sobre los incidentes
# de las rondas (datos/adv.jsonl, ver datos_v1.py), con replay de dev para no olvidar R0 del Rastreo.
#   v1a: BCE con los adversariales x2
#   v1b: lo mismo + pérdida de ranking maliciosa > legítima (λ=1, margen 1)
# Antes: .venv/bin/python experimentos/modernbert/datos_v1.py   (y modelos/v0_multi bajado del Drive)
#     bash experimentos/modernbert/correr_v1.sh cv            (las dos validaciones cruzadas, ~20-40 min c/u, M5 Pro)
#     bash experimentos/modernbert/correr_v1.sh curva         (v1a con 4 épocas, validación tras cada época, ~20 min)
#     bash experimentos/modernbert/correr_v1.sh final v1b     (el modelo final de la variante elegida)
set -e
P=experimentos/modernbert/.venv/bin/python
E=experimentos/modernbert/entrenar.py
M=experimentos/modernbert
COMUN="--datos $M/datos/adv.jsonl --inicio $M/modelos/v0_multi --replay $M/datos/dev.jsonl $M/datos/dev_qwen.jsonl
       --replay-n 300 --peso-adv 2 --balancear-victimas --perfil pool --submuestrear --epocas 3 --lr 1e-5 --lr-cabeza 1e-4"
var() { case "$1" in v1a) echo "--ranking 0";; v1b) echo "--ranking 1 --margen 1";; *) echo "variante $1?" >&2; exit 1;; esac; }
mkdir -p $M/resultados/v1
exec > >(tee -a $M/resultados/v1/correr.log) 2>&1
echo "== $(date '+%F %T') arranca $*"
case "$1" in
  cv)    for v in v1a v1b; do caffeinate -i $P $E --cv $COMUN $(var $v) --nombre ${v}_cv; done ;;
  curva) caffeinate -i $P $E --cv $COMUN $(var v1a) --epocas 4 --eval-epocas --nombre v1a_curva ;;
  final) caffeinate -i $P $E --final $COMUN $(var $2) --nombre $2 ;;
  *)     echo "uso: correr_v1.sh cv | curva | final v1a|v1b"; exit 1 ;;
esac
echo "== $(date '+%F %T') listo"
