#!/usr/bin/env python3
"""Verifica, sin red y de forma determinista, que cada evidencia_ref citada en
un arreglo de veredictos apunta a un archivo y línea reales del repositorio.

Uso:
    python3 scripts/verificar_evidencias.py <run_id>
    python3 scripts/verificar_evidencias.py --entrada <veredictos.json> --salida <evidencias.json>

La segunda forma (usada por scripts/orquestar_espejo.sh sobre el
consolidado final de una sesión de espejo) se salta por completo la
convención de carpetas por run_id: lee el arreglo de veredictos de
<veredictos.json> y escribe el arreglo de afirmacion_auditada en
<salida.json>, con las mismas reglas de verificación.

Lee datos/registro/veredictos/<run_id>.json (arreglo de veredictos, ver
esquemas/veredicto.schema.json) y escribe datos/registro/evidencias/<run_id>.json
(arreglo de afirmacion_auditada, ver esquemas/afirmacion_auditada.schema.json).

Un veredicto con resultado "no_aplica" puede no traer evidencia_ref (lo
permite el esquema) y no se audita aquí: no hay nada que verificar. Todos los
demás veredictos deben traer evidencia_ref y se verifican.

Una evidencia_ref puede citar varios números de línea y/o rangos separados
por coma sobre el mismo archivo (p. ej. "Foo.java:40,62,69-70"). Es
verificable solo si TODOS sus componentes lo son.

Reglas de verificación (verificable = true solo si las tres se cumplen para
CADA componente de la lista):
  1. El archivo referenciado existe dentro del repositorio (no se permite
     salir del repo, p. ej. con "../").
  2. El número de línea (o el inicio del rango "N-M") está dentro del
     archivo (entre 1 y la cantidad de líneas).
  3. Esa línea no está vacía (ni solo espacios en blanco).

Imprime el porcentaje de afirmaciones sin evidencia verificable (alimenta
M11) y termina con código 0. Un código distinto de 0 solo indica un problema
estructural (archivo de entrada ausente o JSON inválido), no hallazgos de
evidencia no verificable: esos se reportan dentro del JSON de salida.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
VEREDICTOS_DIR = DATOS_DIR / "registro" / "veredictos"
EVIDENCIAS_DIR = DATOS_DIR / "registro" / "evidencias"

EVIDENCIA_RE = re.compile(
    r"^([^:\s]+):([0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*)$"
)
COMPONENTE_RE = re.compile(r"^([0-9]+)(?:-([0-9]+))?$")


def parsear_evidencia_ref(ref):
    m = EVIDENCIA_RE.match(ref)
    if not m:
        return None
    ruta, lista_componentes = m.group(1), m.group(2)
    componentes = []
    for componente in lista_componentes.split(","):
        cm = COMPONENTE_RE.match(componente)
        inicio = int(cm.group(1))
        fin = int(cm.group(2)) if cm.group(2) else inicio
        componentes.append((inicio, fin))
    return ruta, componentes


def _componente_verificable(lineas, inicio, fin):
    total_lineas = len(lineas)
    if inicio < 1 or fin < inicio or fin > total_lineas:
        return False
    return lineas[inicio - 1].strip() != ""


def verificar(evidencia_ref):
    parsed = parsear_evidencia_ref(evidencia_ref)
    if parsed is None:
        return False

    ruta_rel, componentes = parsed
    ruta_abs = (ROOT / ruta_rel).resolve()
    try:
        ruta_abs.relative_to(ROOT)
    except ValueError:
        return False  # evidencia_ref apunta fuera del repositorio.

    if not ruta_abs.is_file():
        return False

    lineas = ruta_abs.read_text(encoding="utf-8", errors="replace").splitlines()

    return all(_componente_verificable(lineas, inicio, fin) for inicio, fin in componentes)


def construir_afirmaciones(veredictos):
    afirmaciones = []
    for v in veredictos:
        if not isinstance(v, dict):
            continue
        evidencia_ref = v.get("evidencia_ref")
        if evidencia_ref is None:
            continue  # p. ej. resultado "no_aplica": no hay nada que verificar.

        id_item = v.get("id_item", "?")
        resultado = v.get("resultado", "?")
        afirmaciones.append(
            {
                "tipo": "afirmacion_auditada",
                "texto": f"Veredicto {id_item} ({resultado}) cita evidencia_ref {evidencia_ref}",
                "evidencia_ref": evidencia_ref,
                "verificable": verificar(evidencia_ref),
            }
        )
    return afirmaciones


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    if argv[:1] == ["--entrada"]:
        if len(argv) != 4 or argv[2] != "--salida":
            print(
                "Uso: verificar_evidencias.py --entrada <veredictos.json> --salida <evidencias.json>",
                file=sys.stderr,
            )
            return 2
        entrada = Path(argv[1])
        salida = Path(argv[3])
    else:
        if len(argv) != 1:
            print(
                "Uso: verificar_evidencias.py <run_id>\n"
                "     verificar_evidencias.py --entrada <veredictos.json> --salida <evidencias.json>",
                file=sys.stderr,
            )
            return 2
        run_id = argv[0]
        entrada = VEREDICTOS_DIR / f"{run_id}.json"
        salida = EVIDENCIAS_DIR / f"{run_id}.json"

    if not entrada.is_file():
        print(f"No existe {entrada}", file=sys.stderr)
        return 2

    try:
        veredictos = json.loads(entrada.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"{entrada}: JSON inválido ({exc})", file=sys.stderr)
        return 2

    if not isinstance(veredictos, list):
        print(f"{entrada}: se esperaba un arreglo de veredictos", file=sys.stderr)
        return 2

    afirmaciones = construir_afirmaciones(veredictos)

    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(
        json.dumps(afirmaciones, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    total = len(afirmaciones)
    sin_verificar = sum(1 for a in afirmaciones if not a["verificable"])
    porcentaje = round(sin_verificar / total * 100, 2) if total else 0.0

    try:
        salida_mostrada = salida.relative_to(ROOT)
    except ValueError:
        salida_mostrada = salida
    print(f"Escrito {salida_mostrada} con {total} afirmaciones.")
    print(f"Sin evidencia verificable: {sin_verificar}/{total} ({porcentaje}%)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
