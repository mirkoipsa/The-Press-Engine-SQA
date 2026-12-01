#!/usr/bin/env python3
"""Ayudante interno de scripts/orquestar.sh: interpreta la salida JSON de
`claude -p --output-format json` y extrae el arreglo de veredictos que
(según la skill) el agente debe devolver en el campo "result".

Uso:
    python3 scripts/extraer_veredictos_claude.py <crudo.json> <run_id> <dir_salida_veredictos>

No hace llamadas de red ni usa IA: solo interpreta texto ya generado. Se usa
tanto en una ejecución normal como con `scripts/orquestar.sh --reprocesar
<run_id>` (que vuelve a leer un crudo ya guardado, sin invocar a claude).

Formato aceptado: el campo "result" puede venir estricto (empieza con "[" y
termina con "]"), envuelto en un único bloque de código markdown
(``` ```json ... ``` ``` o ``` ``` ... ``` ```) alrededor de todo el
arreglo, o con texto antes y/o después de un bloque de código markdown (p.
ej. el agente antepone una frase como "Confirmado, con esta evidencia
adicional:" antes del ```` ```json ```` ): en ese caso se usa el ÚLTIMO
bloque de código markdown del texto (si hay más de uno, los anteriores se
descartan) y se marca `texto_extra=true`. Si no hay ningún bloque de código
en absoluto, se mantiene la regla anterior: solo se acepta el arreglo
estricto (sin ninguna envoltura); cualquier otro texto alrededor de un
arreglo suelto sigue siendo inválido, no se intenta "rescatar" nada.

Comportamiento y códigos de salida:
  - 2: el archivo crudo no es JSON válido (no se puede interpretar nada).
    No se imprime ninguna línea de datos.
  - 1: el JSON crudo es válido, pero el campo "result" no es un arreglo JSON
    válido bajo ninguna de las formas de arriba (el agente no devolvió lo
    que pedía la skill). Se imprimen igual las 8 líneas de datos (con
    veredictos_total=0 y veredictos_validos=0) porque
    turnos/costo/duración/modelo/formato_estricto/texto_extra sí se
    conocen; no se escribe el archivo de veredictos.
  - 0: el "result" es un arreglo JSON bajo alguna de las formas aceptadas.
    Se escribe <dir_salida_veredictos>/<run_id>.json con ese arreglo tal
    cual lo devolvió el agente (sin filtrar, sin la envoltura ni el texto
    extra), y se imprimen las 8 líneas de datos.

Líneas impresas en stdout, en este orden fijo (una por línea, sin más
texto): turnos, costo_usd, duracion_ms, modelo, veredictos_total,
veredictos_validos, formato_estricto ("true"/"false"), texto_extra
("true"/"false").
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESQUEMA_VEREDICTO = ROOT / "esquemas" / "veredicto.schema.json"

# Un único bloque de código markdown envolviendo todo el texto, con o sin la
# etiqueta de lenguaje "json". re.DOTALL para que "." cruce saltos de línea.
BLOQUE_MARKDOWN_RE = re.compile(r"^```(?:json)?\s*\n(.*)\n```$", re.DOTALL)

# Cualquier bloque de código markdown dentro del texto (puede haber texto
# antes/después, o más de un bloque); no exige que el bloque abarque todo el
# texto. No codicioso (.*?) para que, con dos bloques, cada match pare en su
# propio cierre "```" y finditer encuentre los dos por separado (el último
# es el que se usa).
BLOQUE_MARKDOWN_BUSQUEDA_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL)


def desenvolver_resultado(resultado_texto):
    """Devuelve (texto_a_parsear, formato_estricto, texto_extra).

    formato_estricto es True si, tal cual vino, el texto ya empezaba con "["
    y terminaba con "]" (sin envoltura). Si no, y el texto es exactamente un
    único bloque de código markdown alrededor del arreglo, se quita esa
    envoltura (formato_estricto=False, texto_extra=False). Si no es ninguna
    de las dos, pero el texto contiene al menos un bloque de código markdown
    en algún punto (con texto antes y/o después, o más de un bloque), se usa
    el ÚLTIMO de esos bloques (formato_estricto=False, texto_extra=True). Si
    no hay ningún bloque, se devuelve el texto tal cual (para que el intento
    de json.loads de más abajo falle con el error que corresponda;
    formato_estricto=False, texto_extra=False)."""
    texto = resultado_texto.strip()

    if texto.startswith("[") and texto.endswith("]"):
        return texto, True, False

    m = BLOQUE_MARKDOWN_RE.match(texto)
    if m:
        return m.group(1).strip(), False, False

    bloques = list(BLOQUE_MARKDOWN_BUSQUEDA_RE.finditer(texto))
    if bloques:
        return bloques[-1].group(1).strip(), False, True

    return texto, False, False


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
    texto_a_parsear, formato_estricto, texto_extra = desenvolver_resultado(resultado_texto)
    formato_estricto_str = "true" if formato_estricto else "false"
    texto_extra_str = "true" if texto_extra else "false"

    try:
        veredictos = json.loads(texto_a_parsear)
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
        print(formato_estricto_str)
        print(texto_extra_str)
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
    print(formato_estricto_str)
    print(texto_extra_str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
