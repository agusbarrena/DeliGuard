#!/bin/bash
# ModernBERT v0: dos validaciones cruzadas + el modelo final + puntuar R0. Correr desde la raíz del repo:
#     bash experimentos/modernbert/correr_v0.sh            (caffeinate: la Mac no se duerme mientras corre)
# ~25 min por validación cruzada y ~5 min el final en un M5 Pro. Log en experimentos/modernbert/resultados/correr_v0.log
set -e
P=experimentos/modernbert/.venv/bin/python
E=experimentos/modernbert/entrenar.py
mkdir -p experimentos/modernbert/resultados
exec > >(tee -a experimentos/modernbert/resultados/correr_v0.log) 2>&1
echo "== $(date '+%F %T') arranca"
# 1. v0 real: perfiles del pool + orden barajado + cantidad de perfil al azar (10-26)
caffeinate -i $P $E --cv --perfil pool --submuestrear --nombre v0_cv
# 2. control del atajo: perfil original, sin submuestreo (si da ~100%, el atajo existe)
caffeinate -i $P $E --cv --perfil original --no-barajar --nombre v0_cv_original
# 3. modelo final con los 283 incidentes y la misma receta que el 1
caffeinate -i $P $E --final --perfil pool --submuestrear --nombre v0
# 4. puntuar R0 y rehacer el reporte con ModernBERT
$P experimentos/modernbert/puntuar.py --ronda R0 --modelo v0
.venv/bin/python experimentos/adversarial/ciclo.py reporte --ronda R0
echo "== $(date '+%F %T') listo"
