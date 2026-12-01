#!/usr/bin/env python3
"""Ayudante interno de scripts/orquestar.sh: interpreta la salida JSON de
`claude -p --output-format json` y extrae el arreglo de veredictos que
(según la skill) el agente debe devolver en el campo "result".

Uso:
    python3 scripts/extraer_veredictos_claude.py <crudo.json> <run_id> <dir_salida_veredictos>

No hace llamadas de red ni usa IA: solo interpreta texto ya generado.

Comportamiento y códigos de salida:
  - 2: el archivo crudo no es JSON válido (no se puede interpretar nada).
    No se imprime ninguna línea de datos.
  - 1: el JSON crudo es válido, pero el campo "result" no es un arreglo JSON
    (el agente no devolvió lo que pedía la skill). Se imprimen igual las 6
    líneas de datos (con veredictos_total=0 y veredictos_validos=0) porque
    turnos/costo/duración/modelo sí se conocen; no se escribe el archivo de
    veredictos.
  - 0: el "result" es un arreglo JSON. Se escribe
    <dir_salida_veredictos>/<run_id>.json con ese arreglo tal cual lo
    devolvió el agente (sin filtrar), y se imprimen las 6 líneas de datos.

Líneas impresas en stdout, en este orden fijo (una por línea, sin más
texto): turnos, costo_usd, duracion_ms, modelo, veredictos_total,
veredictos_validos.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESQUEMA_VEREDICTO = ROOT / "esquemas" / "veredicto.schema.json"


def contar_validos(veredictos):
    from jsonschema import Draft202012Validator

    esquema = json.loads(ESQUEMA_VEREDICTO.read_text(encoding="utf-8"))
    validador = Draft202012Validator(esquema)
    validos = 0
    for item in veredictos:
        if not isinstance(item, dict):
            continue
        if validador.is_valid(item):
            validos += 1
    return validos


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        print("Uso: extraer_veredictos_claude.py <crudo.json> <run_id> <dir_salida_veredictos>", file=sys.stderr)
        return 2

    crudo_path, run_id, dir_salida = Path(argv[0]), argv[1], Path(argv[2])

    try:
        contenido_crudo = crudo_path.read_text(encoding="utf-8")
        envoltorio = json.loads(contenido_crudo)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{crudo_path}: JSON crudo inválido ({exc})", file=sys.stderr)
        return 2

    turnos = envoltorio.get("num_turns", 0) if isinstance(envoltorio, dict) else 0
    costo_usd = envoltorio.get("total_cost_usd", 0.0) if isinstance(envoltorio, dict) else 0.0
    duracion_ms = envoltorio.get("duration_ms", 0) if isinstance(envoltorio, dict) else 0
    model_usage = envoltorio.get("modelUsage") if isinstance(envoltorio, dict) else None
    modelo = "+".join(sorted(model_usage.keys())) if model_usage else "desconocido"

    resultado_texto = envoltorio.get("result", "") if isinstance(envoltorio, dict) else ""

    try:
        veredictos = json.loads(resultado_texto)
        if not isinstance(veredictos, list):
            raise ValueError("el campo \"result\" no es un arreglo JSON")
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"El campo \"result\" de la salida de claude no es un arreglo JSON válido: {exc}", file=sys.stderr)
        print(turnos)
        print(costo_usd)
        print(duracion_ms)
        print(modelo)
        print(0)
        print(0)
        return 1

    validos = contar_validos(veredictos)

    dir_salida.mkdir(parents=True, exist_ok=True)
    (dir_salida / f"{run_id}.json").write_text(
        json.dumps(veredictos, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(turnos)
    print(costo_usd)
    print(duracion_ms)
    print(modelo)
    print(len(veredictos))
    print(validos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
