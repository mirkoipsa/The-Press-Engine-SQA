#!/usr/bin/env python3
"""Compara los veredictos de una ejecución del agente (o de una sesión de
revisión espejo iterativa) contra una referencia externa en CSV (por
defecto, datos/referencia/inspeccion_confidencialidad.csv), de forma
determinista y sin red.

Uso:
    python3 scripts/comparar_con_referencia.py <run_id> [ruta_referencia.csv]
    python3 scripts/comparar_con_referencia.py --sesion <sesion> [ruta_referencia.csv]

La segunda forma compara el consolidado final de una sesión de
`orquestar_espejo.sh` (datos/registro/espejo/<sesion>/consolidado.json, ver
veredicto_final_espejo.schema.json) en vez del arreglo de veredictos de una
`run_id` de `orquestar.sh`: para cada ítem `coincide` se usa el `veredicto`
(el de A, que es el que coincidió); para cada ítem `sin_consenso` se usa
`veredicto_a` (documentado aquí: A y B discreparon, se elige A por
convención, igual que `veredicto_final_espejo.schema.json` usa el de A
cuando sí coinciden). Escribe
datos/registro/comparaciones/espejo_<sesion>.json en vez de
datos/registro/comparaciones/<run_id>.json, con `run_id` = `<sesion>` en el
JSON de salida, y los mismos indicadores que la primera forma.

Lee datos/registro/veredictos/<run_id>.json (ver veredicto.schema.json) y el
CSV de referencia (columnas id_item, resultado_ref, severidad_ref) y escribe
datos/registro/comparaciones/<run_id>.json (ver comparacion.schema.json) con:

  - concordancia_exacta: coincidencia en los tres niveles (cumple / parcial /
    no_cumple). Un veredicto con no_aplica o no_determinable, o un ítem de
    referencia sin veredicto, nunca cuenta como coincidencia exacta (no son
    ninguno de los tres niveles).
  - concordancia_binaria: coincidencia tratando "cumple" contra "no cumple
    del todo" (donde parcial y no_cumple caen del lado de "no cumple del
    todo"). Mismo criterio que arriba para no_aplica/no_determinable/ausente.
  - diferencia_media_severidad: promedio de |severidad_veredicto -
    severidad_ref| solo en los ítems donde AMBOS ven un problema (resultado
    parcial o no_cumple a la vez en la referencia y en el veredicto). None
    si ningún ítem cumple esa condición.
  - discrepancias: un objeto por cada ítem de la referencia donde el
    resultado del veredicto no coincide exactamente con el de referencia.
  - origen_referencia: de dónde sale la referencia (ver abajo). Esta
    comparación NO es una inspección humana independiente: es la fase 1 de
    este mismo proyecto, donde el inspector principal declarado también fue
    una IA (Claude) y el equipo aprobó los resultados.

Esta referencia (datos/referencia/*.csv) está deliberadamente fuera del
alcance de lectura del agente auditor: scripts/orquestar.sh bloquea
Read(./datos/**) y Read(./**/*.csv) en --disallowedTools. Este script se
corre después, nunca antes ni durante la auditoría.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
VEREDICTOS_DIR = DATOS_DIR / "registro" / "veredictos"
ESPEJO_DIR = DATOS_DIR / "registro" / "espejo"
COMPARACIONES_DIR = DATOS_DIR / "registro" / "comparaciones"
REFERENCIA_POR_DEFECTO = DATOS_DIR / "referencia" / "inspeccion_confidencialidad.csv"

ORIGEN_REFERENCIA = (
    "inspección de la fase 1: inspector declarado Claude (IA), decisión del equipo Aprobado"
)

# cumple vs. "no cumple del todo" (parcial cuenta como no cumple del todo).
NIVEL_BINARIO = {
    "cumple": "cumple",
    "parcial": "no_cumple_del_todo",
    "no_cumple": "no_cumple_del_todo",
}

ES_PROBLEMA = {"parcial", "no_cumple"}


def leer_referencia(path):
    referencia = {}
    with path.open(newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            referencia[fila["id_item"]] = {
                "resultado_ref": fila["resultado_ref"],
                "severidad_ref": int(fila["severidad_ref"]),
            }
    return referencia


def leer_veredictos(run_id):
    path = VEREDICTOS_DIR / f"{run_id}.json"
    if not path.is_file():
        return None
    veredictos = json.loads(path.read_text(encoding="utf-8"))
    por_id = {}
    for v in veredictos:
        if isinstance(v, dict) and "id_item" in v:
            por_id[v["id_item"]] = v
    return por_id


def leer_veredictos_sesion(sesion):
    path = ESPEJO_DIR / sesion / "consolidado.json"
    if not path.is_file():
        return None
    consolidado = json.loads(path.read_text(encoding="utf-8"))
    por_id = {}
    for item in consolidado:
        if not isinstance(item, dict) or "id_item" not in item:
            continue
        if item.get("estado") == "coincide":
            por_id[item["id_item"]] = item["veredicto"]
        else:
            por_id[item["id_item"]] = item["veredicto_a"]
    return por_id


def comparar(veredictos_por_id, referencia):
    discrepancias = []
    exacta_coincide = 0
    binaria_coincide = 0
    diffs_severidad = []

    for id_item in sorted(referencia):
        ref = referencia[id_item]
        resultado_ref = ref["resultado_ref"]
        severidad_ref = ref["severidad_ref"]

        veredicto = veredictos_por_id.get(id_item)
        resultado_v = veredicto.get("resultado") if veredicto else None
        severidad_v = veredicto.get("severidad") if veredicto else None

        exacta_ok = resultado_v == resultado_ref
        if exacta_ok:
            exacta_coincide += 1

        nivel_ref_bin = NIVEL_BINARIO.get(resultado_ref)
        nivel_v_bin = NIVEL_BINARIO.get(resultado_v)
        binaria_ok = nivel_ref_bin is not None and nivel_ref_bin == nivel_v_bin
        if binaria_ok:
            binaria_coincide += 1

        if resultado_ref in ES_PROBLEMA and resultado_v in ES_PROBLEMA and isinstance(severidad_v, int):
            diffs_severidad.append(abs(severidad_v - severidad_ref))

        if not exacta_ok:
            discrepancias.append(
                {
                    "id_item": id_item,
                    "resultado_ref": resultado_ref,
                    "resultado_veredicto": resultado_v,
                    "severidad_ref": severidad_ref,
                    "severidad_veredicto": severidad_v,
                }
            )

    total = len(referencia)
    concordancia_exacta = {
        "coincidencias": exacta_coincide,
        "total": total,
        "porcentaje": round(exacta_coincide / total * 100, 2) if total else None,
    }
    concordancia_binaria = {
        "coincidencias": binaria_coincide,
        "total": total,
        "porcentaje": round(binaria_coincide / total * 100, 2) if total else None,
    }
    diferencia_media_severidad = (
        round(sum(diffs_severidad) / len(diffs_severidad), 3) if diffs_severidad else None
    )

    return {
        "total_items": total,
        "concordancia_exacta": concordancia_exacta,
        "concordancia_binaria": concordancia_binaria,
        "diferencia_media_severidad": diferencia_media_severidad,
        "items_con_problema_en_ambos": len(diffs_severidad),
        "discrepancias": discrepancias,
    }


def _ruta_relativa_o_absoluta(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    sesion = None
    run_id = None
    resto = list(argv)
    if resto[:1] == ["--sesion"]:
        if len(resto) < 2:
            print("Uso: comparar_con_referencia.py --sesion <sesion> [ruta_referencia.csv]", file=sys.stderr)
            return 2
        sesion = resto[1]
        resto = resto[2:]
    elif resto:
        run_id = resto[0]
        resto = resto[1:]

    if (sesion is None and run_id is None) or len(resto) > 1:
        print(
            "Uso: comparar_con_referencia.py <run_id> [ruta_referencia.csv]\n"
            "     comparar_con_referencia.py --sesion <sesion> [ruta_referencia.csv]",
            file=sys.stderr,
        )
        return 2

    referencia_path = Path(resto[0]) if resto else REFERENCIA_POR_DEFECTO

    if not referencia_path.is_file():
        print(f"No existe el archivo de referencia: {referencia_path}", file=sys.stderr)
        return 2

    if sesion is not None:
        veredictos_por_id = leer_veredictos_sesion(sesion)
        if veredictos_por_id is None:
            print(
                f"No existe {ESPEJO_DIR / sesion / 'consolidado.json'}: corré primero "
                "orquestar_espejo.sh (o --reanudar) para esa sesión.",
                file=sys.stderr,
            )
            return 2
        id_salida = f"espejo_{sesion}"
        run_id_salida = sesion
    else:
        veredictos_por_id = leer_veredictos(run_id)
        if veredictos_por_id is None:
            print(
                f"No existe {VEREDICTOS_DIR / (run_id + '.json')}: corré primero "
                "orquestar.sh (o --reprocesar) para esa run_id.",
                file=sys.stderr,
            )
            return 2
        id_salida = run_id
        run_id_salida = run_id

    referencia = leer_referencia(referencia_path)
    resultado = comparar(veredictos_por_id, referencia)

    salida = {
        "tipo": "comparacion",
        "run_id": run_id_salida,
        "referencia": _ruta_relativa_o_absoluta(referencia_path),
        "origen_referencia": ORIGEN_REFERENCIA,
        **resultado,
    }

    COMPARACIONES_DIR.mkdir(parents=True, exist_ok=True)
    salida_path = COMPARACIONES_DIR / f"{id_salida}.json"
    salida_path.write_text(
        json.dumps(salida, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    ce = resultado["concordancia_exacta"]
    cb = resultado["concordancia_binaria"]
    print(f"Escrito {_ruta_relativa_o_absoluta(salida_path)}")
    print(f"Concordancia exacta (cumple/parcial/no_cumple): {ce['coincidencias']}/{ce['total']} ({ce['porcentaje']}%)")
    print(f"Concordancia binaria (cumple vs. no cumple del todo): {cb['coincidencias']}/{cb['total']} ({cb['porcentaje']}%)")
    print(
        f"Diferencia media de severidad (ítems con problema en ambos, n={resultado['items_con_problema_en_ambos']}): "
        f"{resultado['diferencia_media_severidad']}"
    )
    if resultado["discrepancias"]:
        print("Discrepancias:")
        for d in resultado["discrepancias"]:
            print(
                f"  - {d['id_item']}: ref={d['resultado_ref']} (sev {d['severidad_ref']}) "
                f"vs veredicto={d['resultado_veredicto']} (sev {d['severidad_veredicto']})"
            )

    return 0


if __name__ == "__main__":
    sys.exit(main())
