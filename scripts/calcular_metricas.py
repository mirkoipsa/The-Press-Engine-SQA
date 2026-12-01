#!/usr/bin/env python3
"""Calcula las métricas de la fase 2 a partir de datos ya existentes en el repo.

No usa red, modelos de lenguaje ni la hora actual. Para que la salida sea
determinista (misma entrada -> mismo archivo byte a byte), cada "fuente" de
cada métrica incluye el sha256 del archivo leído en vez de una fecha, con el
formato "<ruta_relativa>#sha256:<hex>".

Fuentes leídas (ver scripts/README.md para cómo generarlas):
  - datos/ejecuciones.csv                    -> M1, M5
  - TPE/target/site/jacoco/jacoco.xml         -> M2 (backend)
  - frontend/coverage/coverage-summary.json   -> M2 (frontend)
  - datos/validacion.json                     -> M10 (salida de validar_esquemas.py)
  - datos/registro/evidencias/*.json          -> M11 (salida de verificar_evidencias.py)
  - datos/registro/ejecuciones_agente.csv     -> M12 (salida de orquestar.sh, por skill)
  - datos/fuentes/dd-scan2.json               -> M13
  - datos/registro/comparaciones/*.json       -> M14 (salida de comparar_con_referencia.py)

Las métricas sin fuente todavía (M3, M4, M6 a M9, M15, M16) se escriben con
estado "sin_dato" y valor null: no se inventan valores.
"""
import csv
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
ESQUEMAS_DIR = ROOT / "esquemas"

EJECUCIONES_CSV = DATOS_DIR / "ejecuciones.csv"
JACOCO_XML = ROOT / "TPE" / "target" / "site" / "jacoco" / "jacoco.xml"
JEST_COVERAGE_SUMMARY = ROOT / "frontend" / "coverage" / "coverage-summary.json"
DD_SCAN2 = DATOS_DIR / "fuentes" / "dd-scan2.json"
VALIDACION_JSON = DATOS_DIR / "validacion.json"
EVIDENCIAS_DIR = DATOS_DIR / "registro" / "evidencias"
EJECUCIONES_AGENTE_CSV = DATOS_DIR / "registro" / "ejecuciones_agente.csv"
COMPARACIONES_DIR = DATOS_DIR / "registro" / "comparaciones"
# No es un objeto "comparacion" (otra forma, dos bloques lado a lado); ver
# generar_resumen_corrida_vs_espejo.py y la misma exclusión en
# validar_esquemas.py.
RESUMEN_CORRIDA_VS_ESPEJO = "resumen_corrida_vs_espejo.json"
ESPEJO_DIR = DATOS_DIR / "registro" / "espejo"
ESPEJO_SESIONES_CSV = DATOS_DIR / "registro" / "espejo_sesiones.csv"
REVISIONES_CSV = DATOS_DIR / "registro" / "revisiones.csv"

METRICAS_JSON = DATOS_DIR / "metricas.json"

# Métricas de las que, en este momento, no existe fuente de datos en el repo.
METRICAS_SIN_FUENTE = ["M3", "M4", "M6", "M7", "M8", "M16"]


def sha256_de(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fuente_de(path: Path) -> str:
    relativa = path.relative_to(ROOT).as_posix()
    return f"{relativa}#sha256:{sha256_de(path)}"


def metrica(id_, valor, unidad, fuente, estado):
    return {
        "id": id_,
        "valor": valor,
        "unidad": unidad,
        "fuente": fuente,
        "estado": estado,
    }


def metrica_sin_dato(id_, unidad=""):
    return metrica(id_, None, unidad, [], "sin_dato")


def calcular_m1_m5(filas):
    total = len(filas)
    pasan = sum(1 for f in filas if f["resultado"] == "pasa")
    m1_valor = round(pasan / total * 100, 2) if total else None
    m1_estado = "calculada" if total else "sin_dato"

    # M5: promedio de intentos de los casos "corregidos". El CSV actual no
    # registra número de intentos ni un resultado "corregido", así que no hay
    # forma de calcularlo sin inventar datos.
    m5_valor = None
    m5_estado = "sin_dato"

    return m1_valor, m1_estado, m5_valor, m5_estado


def contador_jacoco(path: Path):
    root = ET.parse(path).getroot()
    counters = {c.attrib["type"]: c.attrib for c in root if c.tag == "counter"}
    return counters


def pct(covered, missed):
    total = covered + missed
    return round(covered / total * 100, 2) if total else None


def calcular_m2(resultados_metricas):
    fuentes_backend = []
    fuentes_frontend = []

    if JACOCO_XML.exists():
        counters = contador_jacoco(JACOCO_XML)
        instr = counters["INSTRUCTION"]
        branch = counters["BRANCH"]
        backend_instr = pct(int(instr["covered"]), int(instr["missed"]))
        backend_branch = pct(int(branch["covered"]), int(branch["missed"]))
        fuentes_backend = [fuente_de(JACOCO_XML)]
        resultados_metricas.append(
            metrica("M2", backend_instr, "porcentaje_instrucciones_backend", fuentes_backend, "calculada")
        )
        resultados_metricas.append(
            metrica("M2", backend_branch, "porcentaje_ramas_backend", fuentes_backend, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M2", "porcentaje_instrucciones_backend"))
        resultados_metricas.append(metrica_sin_dato("M2", "porcentaje_ramas_backend"))

    if JEST_COVERAGE_SUMMARY.exists():
        resumen = json.loads(JEST_COVERAGE_SUMMARY.read_text(encoding="utf-8"))
        total = resumen["total"]
        frontend_instr = total["statements"]["pct"]
        frontend_branch = total["branches"]["pct"]
        fuentes_frontend = [fuente_de(JEST_COVERAGE_SUMMARY)]
        resultados_metricas.append(
            metrica("M2", frontend_instr, "porcentaje_instrucciones_frontend", fuentes_frontend, "calculada")
        )
        resultados_metricas.append(
            metrica("M2", frontend_branch, "porcentaje_ramas_frontend", fuentes_frontend, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M2", "porcentaje_instrucciones_frontend"))
        resultados_metricas.append(metrica_sin_dato("M2", "porcentaje_ramas_frontend"))


def calcular_m13():
    if not DD_SCAN2.exists():
        return metrica_sin_dato("M13", "hallazgos")

    datos = json.loads(DD_SCAN2.read_text(encoding="utf-8"))
    sca = datos.get("results", {}).get("sca", [])
    severidades = Counter(h["severity"] for h in sca)
    criticos_y_altos = severidades.get("CRITICAL", 0) + severidades.get("HIGH", 0)
    return metrica("M13", criticos_y_altos, "hallazgos", [fuente_de(DD_SCAN2)], "calculada")


def calcular_m10():
    if not VALIDACION_JSON.exists():
        return metrica_sin_dato("M10", "porcentaje_valido")

    datos = json.loads(VALIDACION_JSON.read_text(encoding="utf-8"))
    valor = datos.get("porcentaje_valido")
    return metrica("M10", valor, "porcentaje_valido", [fuente_de(VALIDACION_JSON)], "calculada")


def calcular_m11():
    if not EVIDENCIAS_DIR.exists():
        return metrica_sin_dato("M11", "porcentaje_sin_evidencia_verificable")

    archivos = sorted(EVIDENCIAS_DIR.glob("*.json"))
    if not archivos:
        return metrica_sin_dato("M11", "porcentaje_sin_evidencia_verificable")

    total = 0
    sin_verificar = 0
    fuentes = []
    for path in archivos:
        afirmaciones = json.loads(path.read_text(encoding="utf-8"))
        fuentes.append(fuente_de(path))
        for afirmacion in afirmaciones:
            total += 1
            if not afirmacion.get("verificable", False):
                sin_verificar += 1

    if total == 0:
        return metrica_sin_dato("M11", "porcentaje_sin_evidencia_verificable")

    valor = round(sin_verificar / total * 100, 2)
    return metrica("M11", valor, "porcentaje_sin_evidencia_verificable", fuentes, "calculada")


def calcular_m12(resultados_metricas):
    if not EJECUCIONES_AGENTE_CSV.exists():
        resultados_metricas.append(metrica_sin_dato("M12", "costo_usd_total"))
        return

    with EJECUCIONES_AGENTE_CSV.open(newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    if not filas:
        resultados_metricas.append(metrica_sin_dato("M12", "costo_usd_total"))
        return

    costo_por_skill = {}
    for fila in filas:
        skill = fila["skill"]
        costo_por_skill[skill] = costo_por_skill.get(skill, 0.0) + float(fila["costo_usd"])

    fuente = [fuente_de(EJECUCIONES_AGENTE_CSV)]
    for skill in sorted(costo_por_skill):
        resultados_metricas.append(
            metrica("M12", round(costo_por_skill[skill], 6), f"costo_usd_{skill}", fuente, "calculada")
        )


def calcular_m12_espejo(resultados_metricas):
    if not ESPEJO_SESIONES_CSV.exists():
        resultados_metricas.append(metrica_sin_dato("M12", "costo_usd_espejo"))
        return

    with ESPEJO_SESIONES_CSV.open(newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    if not filas:
        resultados_metricas.append(metrica_sin_dato("M12", "costo_usd_espejo"))
        return

    costo_total = sum(float(fila["costo_total_usd"]) for fila in filas)
    resultados_metricas.append(
        metrica("M12", round(costo_total, 6), "costo_usd_espejo", [fuente_de(ESPEJO_SESIONES_CSV)], "calculada")
    )


def calcular_m9(resultados_metricas):
    if not REVISIONES_CSV.exists():
        resultados_metricas.append(metrica_sin_dato("M9", "porcentaje_rechazo"))
        return

    with REVISIONES_CSV.open(newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    if not filas:
        resultados_metricas.append(metrica_sin_dato("M9", "porcentaje_rechazo"))
        return

    total = len(filas)
    rechazadas = sum(1 for fila in filas if fila["decision"] == "rechaza")
    valor = round(rechazadas / total * 100, 2)
    resultados_metricas.append(
        metrica("M9", valor, "porcentaje_rechazo", [fuente_de(REVISIONES_CSV)], "calculada")
    )


def calcular_m15(resultados_metricas):
    archivos = sorted(ESPEJO_DIR.glob("*/consolidado.json")) if ESPEJO_DIR.exists() else []
    if not archivos:
        resultados_metricas.append(metrica_sin_dato("M15", "promedio_rondas_hasta_coincidir"))
        resultados_metricas.append(metrica_sin_dato("M15", "items_sin_consenso"))
        return

    fuentes = [fuente_de(p) for p in archivos]

    rondas_hasta_coincidir = []
    items_sin_consenso = 0
    for path in archivos:
        items = json.loads(path.read_text(encoding="utf-8"))
        for item in items:
            if item.get("estado") == "coincide":
                rondas_hasta_coincidir.append(item["ronda_consenso"])
            elif item.get("estado") == "sin_consenso":
                items_sin_consenso += 1

    if rondas_hasta_coincidir:
        promedio = round(sum(rondas_hasta_coincidir) / len(rondas_hasta_coincidir), 3)
        resultados_metricas.append(
            metrica("M15", promedio, "promedio_rondas_hasta_coincidir", fuentes, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M15", "promedio_rondas_hasta_coincidir"))

    resultados_metricas.append(
        metrica("M15", items_sin_consenso, "items_sin_consenso", fuentes, "calculada")
    )


def calcular_m14(resultados_metricas):
    archivos = (
        sorted(
            p for p in COMPARACIONES_DIR.glob("*.json")
            if p.name != RESUMEN_CORRIDA_VS_ESPEJO
        )
        if COMPARACIONES_DIR.exists()
        else []
    )
    if not archivos:
        resultados_metricas.append(metrica_sin_dato("M14", "concordancia_exacta_porcentaje"))
        resultados_metricas.append(metrica_sin_dato("M14", "concordancia_binaria_porcentaje"))
        resultados_metricas.append(metrica_sin_dato("M14", "diferencia_media_severidad"))
        return

    fuentes = [fuente_de(p) for p in archivos]

    exacta_coinciden = exacta_total = 0
    binaria_coinciden = binaria_total = 0
    suma_diffs_ponderada = 0.0
    n_diffs_total = 0

    for path in archivos:
        datos = json.loads(path.read_text(encoding="utf-8"))
        ce = datos["concordancia_exacta"]
        cb = datos["concordancia_binaria"]
        exacta_coinciden += ce["coincidencias"]
        exacta_total += ce["total"]
        binaria_coinciden += cb["coincidencias"]
        binaria_total += cb["total"]

        n = datos.get("items_con_problema_en_ambos", 0)
        diff_media = datos.get("diferencia_media_severidad")
        if n and diff_media is not None:
            suma_diffs_ponderada += diff_media * n
            n_diffs_total += n

    if exacta_total:
        resultados_metricas.append(
            metrica("M14", round(exacta_coinciden / exacta_total * 100, 2), "concordancia_exacta_porcentaje", fuentes, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M14", "concordancia_exacta_porcentaje"))

    if binaria_total:
        resultados_metricas.append(
            metrica("M14", round(binaria_coinciden / binaria_total * 100, 2), "concordancia_binaria_porcentaje", fuentes, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M14", "concordancia_binaria_porcentaje"))

    if n_diffs_total:
        resultados_metricas.append(
            metrica("M14", round(suma_diffs_ponderada / n_diffs_total, 3), "diferencia_media_severidad", fuentes, "calculada")
        )
    else:
        resultados_metricas.append(metrica_sin_dato("M14", "diferencia_media_severidad"))


def main():
    resultados = []

    if EJECUCIONES_CSV.exists():
        with EJECUCIONES_CSV.open(newline="", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        m1_valor, m1_estado, m5_valor, m5_estado = calcular_m1_m5(filas)
        fuente_csv = [fuente_de(EJECUCIONES_CSV)]
        resultados.append(metrica("M1", m1_valor, "porcentaje", fuente_csv, m1_estado))
        resultados.append(metrica("M5", m5_valor, "promedio_intentos", fuente_csv if m5_estado == "calculada" else [], m5_estado))
    else:
        resultados.append(metrica_sin_dato("M1", "porcentaje"))
        resultados.append(metrica_sin_dato("M5", "promedio_intentos"))

    calcular_m2(resultados)

    for id_ in METRICAS_SIN_FUENTE:
        resultados.append(metrica_sin_dato(id_))

    resultados.append(calcular_m10())
    resultados.append(calcular_m11())
    calcular_m12(resultados)
    calcular_m12_espejo(resultados)

    resultados.append(calcular_m13())
    calcular_m14(resultados)
    calcular_m15(resultados)
    calcular_m9(resultados)

    resultados.sort(key=lambda m: (int(m["id"][1:]), m["unidad"]))

    contenido = json.dumps(resultados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    METRICAS_JSON.write_text(contenido, encoding="utf-8")

    print(f"Escrito {METRICAS_JSON.relative_to(ROOT)} con {len(resultados)} métricas.")
    for r in resultados:
        print(f"  - {r['id']} ({r['unidad']}): {r['valor']} [{r['estado']}]")

    return 0


if __name__ == "__main__":
    sys.exit(main())
