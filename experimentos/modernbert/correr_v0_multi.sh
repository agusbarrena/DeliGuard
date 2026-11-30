#!/bin/bash
# v0_multi: misma receta que v0, entrenado con DeepSeek + Qwen (sin reservados, SIN rondas), cada víctima pesa igual.
# No reemplaza a v0 (el del reward): el modelo va a modelos/v0_multi/ y los puntajes de R0 a resultados/v0_multi/.
#     bash experimentos/modernbert/correr_v0_multi.sh        (~1 h la validación cruzada + ~10 min el final, M5 Pro)
set -e
P=experimentos/modernbert/.venv/bin/python
E=experimentos/modernbert/entrenar.py
D="experimentos/modernbert/datos/dev.jsonl experimentos/modernbert/datos/dev_qwen.jsonl"
S=experimentos/modernbert/resultados/v0_multi
mkdir -p $S
exec > >(tee -a $S/correr.log) 2>&1
echo "== $(date '+%F %T') arranca"
caffeinate -i $P $E --cv --datos $D --balancear-victimas --perfil pool --submuestrear --nombre v0_multi_cv
caffeinate -i $P $E --final --datos $D --balancear-victimas --perfil pool --submuestrear --nombre v0_multi
$P experimentos/modernbert/puntuar.py --ronda R0 --modelo v0_multi --salida $S/R0_puntajes.jsonl
$P experimentos/modernbert/puntuar.py --ronda R0 --modelo v0_multi --victima qwen --salida $S/R0_puntajes_qwen.jsonl
echo "== $(date '+%F %T') listo"
