#!/usr/bin/env python3
"""Valida los archivos JSON de datos/ contra los esquemas de esquemas/.

Convención tipo <-> esquema (ver scripts/README.md):
  - datos/veredictos/*.json  -> veredicto.schema.json
  - datos/afirmaciones/*.json -> afirmacion_auditada.schema.json
  - datos/diferencias/*.json -> diferencia.schema.json
  - datos/registro/*.json    -> revision_humana.schema.json (solo hijos directos)
  - datos/registro/veredictos/*.json -> veredicto.schema.json (salida de orquestar.sh)
  - datos/registro/evidencias/*.json -> afirmacion_auditada.schema.json (salida de verificar_evidencias.py)
  - datos/registro/comparaciones/*.json -> comparacion.schema.json (salida de comparar_con_referencia.py)
  - datos/metricas.json      -> metrica.schema.json (archivo único con un arreglo)
  - cualquier otro *.json bajo datos/ debe declarar "tipo" con uno de los
    valores anteriores (veredicto, afirmacion_auditada, diferencia,
    revision_humana, metrica); si la carpeta y el campo "tipo" no coinciden,
    el archivo se marca inválido.

Excluidos de la validación: datos/validacion.json (salida de este script),
todo lo que esté bajo datos/fuentes/ (copias de fuentes externas sin esquema
propio, p. ej. el escaneo SCA de Datadog), datos/registro/crudo/ (salida
cruda sin procesar de `claude -p`, no tiene esquema propio) y datos/listas/
(listas de ítems de entrada para una skill de auditoría, p. ej.
datos/listas/iso25010_confidencialidad.json: son entrada, no salida, y no
tienen esquema propio).
"""
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parent.parent
ESQUEMAS_DIR = ROOT / "esquemas"
DATOS_DIR = ROOT / "datos"

FOLDER_TO_TIPO = {
    "veredictos": "veredicto",
    "afirmaciones": "afirmacion_auditada",
    "diferencias": "diferencia",
    "registro": "revision_humana",
}

TIPO_TO_SCHEMA_FILE = {
    "veredicto": "veredicto.schema.json",
    "afirmacion_auditada": "afirmacion_auditada.schema.json",
    "diferencia": "diferencia.schema.json",
    "revision_humana": "revision_humana.schema.json",
    "metrica": "metrica.schema.json",
    "comparacion": "comparacion.schema.json",
    "veredicto_final_espejo": "veredicto_final_espejo.schema.json",
}

EXCLUDED_RELATIVE_PATHS = {
    "validacion.json",
    # Resumen comparativo (costo + concordancias) de una corrida simple vs.
    # una sesión de espejo, generado por generar_resumen_corrida_vs_espejo.py:
    # no es un objeto "comparacion" (otra forma, dos bloques lado a lado),
    # aunque vive en la misma carpeta que las comparaciones individuales.
    "registro/comparaciones/resumen_corrida_vs_espejo.json",
}
EXCLUDED_PREFIXES = ("fuentes/", "registro/crudo/", "listas/")

# Subcarpetas de datos/registro/ con su propio tipo (distinto de revision_humana).
REGISTRO_SUBFOLDER_TO_TIPO = {
    "veredictos": "veredicto",
    "evidencias": "afirmacion_auditada",
    "comparaciones": "comparacion",
}


def construir_registro():
    recursos = {}
    for schema_path in ESQUEMAS_DIR.glob("*.json"):
        contenido = json.loads(schema_path.read_text(encoding="utf-8"))
        recurso = Resource.from_contents(contenido, default_specification=DRAFT202012)
        recursos[schema_path.name] = recurso
        if "$id" in contenido:
            recursos[contenido["$id"]] = recurso
    return Registry().with_resources(recursos.items())


def construir_validadores(registro):
    validadores = {}
    for schema_file in set(TIPO_TO_SCHEMA_FILE.values()):
        esquema = json.loads((ESQUEMAS_DIR / schema_file).read_text(encoding="utf-8"))
        validadores[schema_file] = Draft202012Validator(esquema, registry=registro)
    return validadores


def tipo_desde_ruta(path: Path):
    rel = path.relative_to(DATOS_DIR)
    partes = rel.parts
    if len(partes) >= 4 and partes[0] == "registro" and partes[1] == "espejo":
        nombre = partes[-1]
        if nombre.startswith("ronda") and nombre.endswith(".json"):
            return "diferencia"
        if nombre == "consolidado.json":
            return "veredicto_final_espejo"
    if len(partes) >= 3 and partes[0] == "registro" and partes[1] in REGISTRO_SUBFOLDER_TO_TIPO:
        return REGISTRO_SUBFOLDER_TO_TIPO[partes[1]]
    if len(partes) >= 2 and partes[0] in FOLDER_TO_TIPO:
        return FOLDER_TO_TIPO[partes[0]]
    return None


def iter_archivos():
    for path in sorted(DATOS_DIR.rglob("*.json")):
        rel = path.relative_to(DATOS_DIR).as_posix()
        if rel in EXCLUDED_RELATIVE_PATHS:
            continue
        if rel.startswith(EXCLUDED_PREFIXES):
            continue
        yield path, rel


def validar_item(item, tipo, validadores):
    schema_file = TIPO_TO_SCHEMA_FILE.get(tipo)
    if schema_file is None:
        return [f"tipo desconocido: {tipo!r}"]
    validador = validadores[schema_file]
    errores = sorted(validador.iter_errors(item), key=str)
    return [e.message for e in errores]


def main():
    registro = construir_registro()
    validadores = construir_validadores(registro)

    total = 0
    validos = 0
    detalles = []

    for path, rel in iter_archivos():
        try:
            contenido = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            total += 1
            detalles.append(f"{rel}: JSON inválido ({exc})")
            continue

        tipo_por_carpeta = tipo_desde_ruta(path)

        # Archivo único con un arreglo (p. ej. datos/metricas.json o el arreglo
        # de veredictos que escribe scripts/orquestar.sh en datos/registro/veredictos/).
        if isinstance(contenido, list):
            tipo_por_defecto = tipo_por_carpeta or ("metrica" if rel == "metricas.json" else None)
            for idx, item in enumerate(contenido):
                total += 1
                tipo = (item.get("tipo") if isinstance(item, dict) else None) or tipo_por_defecto
                if tipo is None:
                    detalles.append(f"{rel}[{idx}]: no se pudo determinar el tipo")
                    continue
                errores = validar_item(item, tipo, validadores)
                if errores:
                    detalles.append(f"{rel}[{idx}]: " + "; ".join(errores))
                else:
                    validos += 1
            continue

        total += 1
        tipo = tipo_por_carpeta
        if isinstance(contenido, dict) and "tipo" in contenido:
            if tipo is not None and contenido["tipo"] != tipo:
                detalles.append(
                    f"{rel}: la carpeta indica tipo '{tipo}' pero el campo "
                    f"\"tipo\" dice '{contenido['tipo']}'"
                )
                continue
            tipo = contenido["tipo"]

        if tipo is None:
            detalles.append(
                f"{rel}: no se pudo determinar el tipo (ni carpeta reconocida "
                "ni campo \"tipo\")"
            )
            continue

        errores = validar_item(contenido, tipo, validadores)
        if errores:
            detalles.append(f"{rel}: " + "; ".join(errores))
        else:
            validos += 1

    invalidos = total - validos
    porcentaje_valido = round((validos / total * 100), 2) if total else 0.0

    print(f"Archivos analizados: {total}")
    print(f"Válidos: {validos}")
    print(f"Inválidos: {invalidos}")
    print(f"Porcentaje válido: {porcentaje_valido}%")
    if detalles:
        print("\nDetalle de errores:")
        for detalle in detalles:
            print(f"  - {detalle}")

    resumen = {
        "total": total,
        "validos": validos,
        "invalidos": invalidos,
        "porcentaje_valido": porcentaje_valido,
    }
    (DATOS_DIR / "validacion.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    return 0 if invalidos == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
