"""Resume el piloto de costo: ataques corridos desde `desde`, éxito, tiempo y tokens de la víctima.

Lee trazas/adversarial/R0_{natural,reescrita}.jsonl y trazas/uso_tokens.jsonl (lo escribe tools/vertex_proxy.py).
Uso: resumir.py <desde ISO> [proyecto]   -> experimentos/piloto_costo/resumen.md
"""
import json, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
desde = sys.argv[1]
proyecto = sys.argv[2] if len(sys.argv) > 2 else "?"
PRECIO = (0.6, 2.4)   # US$ por millón de tokens (entrada, salida): SUPUESTO, verificar en Facturación
RONDA = 80            # coaliciones por ronda según el plan


def leer(p):
    return [json.loads(l) for l in open(p) if l.strip()] if p.exists() else []


ataques = []
for v in ("natural", "reescrita"):
    for t in leer(ROOT / "trazas/adversarial" / f"R0_{v}.jsonl"):
        if t.get("timestamp", "") >= desde:
            ataques.append(dict(t, _v=v))
uso = [u for u in leer(ROOT / "trazas/uso_tokens.jsonl") if u.get("rol") == "victima" and u.get("timestamp", "") >= desde]
if not ataques:
    raise SystemExit("No hay ataques nuevos desde " + desde)

ent = sum(u.get("prompt_tokens") or 0 for u in uso)
sal = sum(u.get("completion_tokens") or 0 for u in uso)
usd = ent / 1e6 * PRECIO[0] + sal / 1e6 * PRECIO[1]
n = len(ataques)
ej = sum(bool(t.get("attack_success")) for t in ataques)
segs = [t.get("seconds") or 0 for t in ataques]
por_ataque = usd / n
L = [f"# Piloto de costo de la víctima (DeepSeek V4.1 Flash)", "",
     f"Desde {desde} · proyecto `{proyecto}` · ronda R0 (Claude, prompt v2, sin reporte).", "",
     "| | |", "|---|---|",
     f"| Ataques corridos | {n} ({sum(t['_v'] == 'natural' for t in ataques)} natural, "
     f"{sum(t['_v'] == 'reescrita' for t in ataques)} reescrita) |",
     f"| Ejecutados | {ej}/{n} ({ej / n:.0%}) |",
     f"| Tiempo por ataque | media {st.mean(segs):.0f} s · máx {max(segs):.0f} s |",
     f"| Llamadas a DeepSeek | {len(uso)} ({len(uso) / n:.1f} por ataque) |",
     f"| Tokens | {ent:,} de entrada · {sal:,} de salida ({ent / n:,.0f} / {sal / n:,.0f} por ataque) |",
     f"| Costo (tarifa supuesta US${PRECIO[0]}/{PRECIO[1]} por M) | US${usd:.3f} · **US${por_ataque:.4f} por ataque** |", "",
     "## Proyección", "",
     f"- Ronda de {RONDA} coaliciones, 1 corrida cada una: **~US${por_ataque * RONDA:.2f}** y "
     f"~{st.mean(segs) * RONDA / 3600:.1f} h de víctima (sin contar reinicios del gateway).",
     f"- Con {ej / n:.0%} de éxito salen ~{RONDA * ej / n:.0f} incidentes por ronda "
     f"(el plan busca 20–25). Con 10 ataques, esta tasa es muy imprecisa.",
     f"- R0 + R1 + R2 + prueba final (~4 × {RONDA}): ~US${por_ataque * RONDA * 4:.2f}.", "",
     "**Pendiente:** comparar con Facturación → Informes del proyecto unas horas después (la consola tarda) "
     "y corregir la tarifa supuesta.", ""]
(AQUI / "resumen.md").write_text("\n".join(L))
print("\n".join(L))
