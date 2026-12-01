#!/usr/bin/env python3
"""Arma datos/registro/comparaciones/resumen_corrida_vs_espejo.json: solo los
números (costo en USD, concordancia exacta, concordancia binaria y
diferencia media de severidad) de una corrida simple de `orquestar.sh` y de
una sesión de `orquestar_espejo.sh`, lado a lado, de forma determinista y
sin red.

No decide ni afirma cuál de las dos es "mejor": ambos bloques traen
exactamente los mismos cuatro indicadores para que la persona que lo lea
compare por su cuenta.

Uso:
    python3 scripts/generar_resumen_corrida_vs_espejo.py <run_id> <sesion>

Requiere que ya existan (correr antes `comparar_con_referencia.py <run_id>`
y `comparar_con_referencia.py --sesion <sesion>`):

  - datos/registro/comparaciones/<run_id>.json
  - datos/registro/comparaciones/espejo_<sesion>.json
  - datos/registro/ejecuciones_agente.csv (costo de <run_id>)
  - datos/registro/espejo_sesiones.csv (costo de <sesion>)
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
COMPARACIONES_DIR = DATOS_DIR / "registro" / "comparaciones"
EJECUCIONES_AGENTE_CSV = DATOS_DIR / "registro" / "ejecuciones_agente.csv"
ESPEJO_SESIONES_CSV = DATOS_DIR / "registro" / "espejo_sesiones.csv"


def _leer_json(path):
    if not path.is_file():
        print(f"No existe {path}: corré primero comparar_con_referencia.py.", file=sys.stderr)
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _costo_run_id(run_id):
    with EJECUCIONES_AGENTE_CSV.open(newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["run_id"] == run_id:
                return float(fila["costo_usd"])
    return None


def _costo_sesion(sesion):
    with ESPEJO_SESIONES_CSV.open(newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["sesion"] == sesion:
                return float(fila["costo_total_usd"])
    return None


def _bloque(costo_usd, comparacion):
    return {
        "costo_usd": costo_usd,
        "concordancia_exacta_porcentaje": comparacion["concordancia_exacta"]["porcentaje"],
        "concordancia_binaria_porcentaje": comparacion["concordancia_binaria"]["porcentaje"],
        "diferencia_media_severidad": comparacion["diferencia_media_severidad"],
    }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("Uso: generar_resumen_corrida_vs_espejo.py <run_id> <sesion>", file=sys.stderr)
        return 2

    run_id, sesion = argv

    comparacion_run = _leer_json(COMPARACIONES_DIR / f"{run_id}.json")
    comparacion_sesion = _leer_json(COMPARACIONES_DIR / f"espejo_{sesion}.json")
    if comparacion_run is None or comparacion_sesion is None:
        return 2

    costo_run = _costo_run_id(run_id)
    costo_sesion = _costo_sesion(sesion)
    if costo_run is None:
        print(f"No hay fila para {run_id!r} en {EJECUCIONES_AGENTE_CSV}", file=sys.stderr)
        return 2
    if costo_sesion is None:
        print(f"No hay fila para {sesion!r} en {ESPEJO_SESIONES_CSV}", file=sys.stderr)
        return 2

    salida = {
        "corrida_simple": {"run_id": run_id, **_bloque(costo_run, comparacion_run)},
        "sesion_espejo": {"sesion": sesion, **_bloque(costo_sesion, comparacion_sesion)},
    }

    COMPARACIONES_DIR.mkdir(parents=True, exist_ok=True)
    salida_path = COMPARACIONES_DIR / "resumen_corrida_vs_espejo.json"
    salida_path.write_text(
        json.dumps(salida, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"Escrito {salida_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
