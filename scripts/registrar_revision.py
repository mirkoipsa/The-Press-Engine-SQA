#!/usr/bin/env python3
"""Registra la decisión de una persona revisora sobre una salida generada por
un agente de IA (un veredicto, un consolidado de espejo, etc.), en
datos/registro/revisiones.csv.

Uso (argumentos):
    python3 scripts/registrar_revision.py <id_salida> aprueba [--revisor <nombre>]
    python3 scripts/registrar_revision.py <id_salida> rechaza <motivo> [--revisor <nombre>]

Uso (modo interactivo, sin argumentos):
    python3 scripts/registrar_revision.py

<motivo> debe ser uno de los del catálogo cerrado
esquemas/catalogos.json#/$defs/motivo_rechazo (sin_evidencia,
evidencia_incorrecta, alucinacion, fuera_de_alcance, formato). Es
obligatorio si decision=rechaza y se ignora (no se pide) si decision=aprueba.

--revisor <nombre> es opcional (una fila sin revisor sigue siendo válida,
para no romper filas ya registradas antes de este campo); en modo
interactivo se pregunta y puede dejarse en blanco.

Cada fila se valida contra esquemas/revision_humana.schema.json antes de
escribirse; si no es válida, el script termina con código distinto de 0 y
no modifica el CSV.
"""
import csv
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parent.parent
ESQUEMAS_DIR = ROOT / "esquemas"
REVISIONES_CSV = ROOT / "datos" / "registro" / "revisiones.csv"

COLUMNAS = ["id_salida", "decision", "motivo", "revisor"]


def construir_validador():
    recursos = {}
    for schema_path in ESQUEMAS_DIR.glob("*.json"):
        contenido = json.loads(schema_path.read_text(encoding="utf-8"))
        recurso = Resource.from_contents(contenido, default_specification=DRAFT202012)
        recursos[schema_path.name] = recurso
        if "$id" in contenido:
            recursos[contenido["$id"]] = recurso
    registro = Registry().with_resources(recursos.items())
    esquema = json.loads((ESQUEMAS_DIR / "revision_humana.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(esquema, registry=registro)


def motivos_validos():
    catalogos = json.loads((ESQUEMAS_DIR / "catalogos.json").read_text(encoding="utf-8"))
    return catalogos["$defs"]["motivo_rechazo"]["enum"]


def pedir_interactivo():
    id_salida = input("id de la salida a revisar: ").strip()
    decision = ""
    while decision not in ("aprueba", "rechaza"):
        decision = input("decisión (aprueba/rechaza): ").strip()
    motivo = None
    if decision == "rechaza":
        validos = motivos_validos()
        while motivo not in validos:
            motivo = input(f"motivo ({'/'.join(validos)}): ").strip()
    revisor = input("revisor (opcional): ").strip() or None
    return id_salida, decision, motivo, revisor


def registrar(id_salida, decision, motivo, revisor, validador):
    fila = {"id_salida": id_salida, "decision": decision}
    if motivo:
        fila["motivo"] = motivo
    if revisor:
        fila["revisor"] = revisor

    item = {"tipo": "revision_humana", **fila}
    errores = sorted(validador.iter_errors(item), key=str)
    if errores:
        for e in errores:
            print(f"Inválido: {e.message}", file=sys.stderr)
        return 1

    REVISIONES_CSV.parent.mkdir(parents=True, exist_ok=True)
    existe = REVISIONES_CSV.is_file()
    with REVISIONES_CSV.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNAS)
        if not existe:
            writer.writeheader()
        writer.writerow({col: fila.get(col, "") for col in COLUMNAS})

    print(f"Registrado en {REVISIONES_CSV.relative_to(ROOT)}: {fila}")
    return 0


def _extraer_revisor(argv):
    """Saca "--revisor <nombre>" de argv (puede ir en cualquier posición) y
    devuelve (revisor_o_None, argv_restante). None + mensaje de error en
    stderr si "--revisor" aparece sin valor."""
    revisor = None
    restante = []
    i = 0
    while i < len(argv):
        if argv[i] == "--revisor":
            if i + 1 >= len(argv):
                return None, None
            revisor = argv[i + 1]
            i += 2
            continue
        restante.append(argv[i])
        i += 1
    return revisor, restante


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    validador = construir_validador()

    revisor, argv = _extraer_revisor(argv)
    if argv is None:
        print("--revisor requiere un valor.", file=sys.stderr)
        return 2

    if not argv:
        id_salida, decision, motivo, revisor_interactivo = pedir_interactivo()
        return registrar(id_salida, decision, motivo, revisor or revisor_interactivo, validador)

    if len(argv) not in (2, 3):
        print(
            "Uso: registrar_revision.py <id_salida> aprueba [--revisor <nombre>]\n"
            "     registrar_revision.py <id_salida> rechaza <motivo> [--revisor <nombre>]",
            file=sys.stderr,
        )
        return 2

    id_salida = argv[0]
    decision = argv[1]
    motivo = argv[2] if len(argv) == 3 else None

    if decision not in ("aprueba", "rechaza"):
        print("La decisión debe ser 'aprueba' o 'rechaza'.", file=sys.stderr)
        return 2

    if decision == "rechaza" and motivo not in motivos_validos():
        print(
            f"Motivo inválido: {motivo!r}. Debe ser uno de {motivos_validos()}.",
            file=sys.stderr,
        )
        return 2

    return registrar(id_salida, decision, motivo, revisor, validador)


if __name__ == "__main__":
    sys.exit(main())
