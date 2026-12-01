#!/usr/bin/env python3
"""Ayudante interno de scripts/orquestar.sh: escribe (o reemplaza, si ya
existe una fila con esa run_id) una fila en
datos/registro/ejecuciones_agente.csv.

Es un upsert por run_id: lo usan tanto una ejecución normal (que siempre
agrega, porque su run_id es nueva) como `scripts/orquestar.sh --reprocesar
<run_id>` (que reemplaza en el lugar la fila existente de esa run_id, sin
duplicarla).

Uso:
    python3 scripts/registrar_ejecucion_agente.py <csv> <run_id> <skill> \
        <modelo_solicitado> <modelo> <version_claude> <tope_turnos_aplicado> \
        <turnos> <costo_usd> <duracion_ms> <veredictos_total> \
        <veredictos_validos> <formato_estricto> <reprocesado>

Para <skill>, <modelo_solicitado>, <version_claude> y
<tope_turnos_aplicado>: si se pasa una cadena vacía, se recupera el valor
de la fila ya existente para esa run_id (si la hay); si tampoco la hay, se
usa "desconocido". Esto es lo que le permite a --reprocesar completar esas
columnas sin volver a invocar a claude (esos datos no están en el crudo:
solo estaban en la fila original del CSV).
"""
import csv
import sys
from pathlib import Path

COLUMNAS = [
    "run_id", "skill", "modelo_solicitado", "modelo", "version_claude",
    "tope_turnos_aplicado", "turnos", "costo_usd", "duracion_ms",
    "veredictos_total", "veredictos_validos", "formato_estricto", "reprocesado",
]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 14:
        print(
            "Uso: registrar_ejecucion_agente.py <csv> <run_id> <skill> <modelo_solicitado> "
            "<modelo> <version_claude> <tope_turnos_aplicado> <turnos> <costo_usd> "
            "<duracion_ms> <veredictos_total> <veredictos_validos> <formato_estricto> "
            "<reprocesado>",
            file=sys.stderr,
        )
        return 2

    (
        csv_path, run_id, skill, modelo_solicitado, modelo, version_claude,
        tope_turnos_aplicado, turnos, costo_usd, duracion_ms, veredictos_total,
        veredictos_validos, formato_estricto, reprocesado,
    ) = argv

    ruta = Path(csv_path)
    filas_existentes = []
    if ruta.is_file():
        with ruta.open(newline="", encoding="utf-8") as f:
            filas_existentes = list(csv.DictReader(f))

    fila_previa = next((f for f in filas_existentes if f.get("run_id") == run_id), None)

    def completar(valor, columna):
        if valor:
            return valor
        if fila_previa is not None and fila_previa.get(columna):
            return fila_previa[columna]
        return "desconocido"

    fila = {
        "run_id": run_id,
        "skill": completar(skill, "skill"),
        "modelo_solicitado": completar(modelo_solicitado, "modelo_solicitado"),
        "modelo": modelo,
        "version_claude": completar(version_claude, "version_claude"),
        "tope_turnos_aplicado": completar(tope_turnos_aplicado, "tope_turnos_aplicado"),
        "turnos": turnos,
        "costo_usd": costo_usd,
        "duracion_ms": duracion_ms,
        "veredictos_total": veredictos_total,
        "veredictos_validos": veredictos_validos,
        "formato_estricto": formato_estricto,
        "reprocesado": reprocesado,
    }

    nuevas_filas = []
    reemplazada = False
    for existente in filas_existentes:
        if existente.get("run_id") == run_id:
            nuevas_filas.append(fila)
            reemplazada = True
        else:
            nuevas_filas.append(existente)
    if not reemplazada:
        nuevas_filas.append(fila)

    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNAS)
        writer.writeheader()
        for r in nuevas_filas:
            writer.writerow({col: r.get(col, "") for col in COLUMNAS})

    return 0


if __name__ == "__main__":
    sys.exit(main())
