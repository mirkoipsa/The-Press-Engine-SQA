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
  - datos/fuentes/dd-scan2.json               -> M13

Las métricas sin fuente todavía (M3, M4, M6 a M12, M14 a M16) se escriben con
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

METRICAS_JSON = DATOS_DIR / "metricas.json"

# Métricas de las que, en este momento, no existe fuente de datos en el repo.
METRICAS_SIN_FUENTE = ["M3", "M4", "M6", "M7", "M8", "M9", "M10", "M11", "M12", "M14", "M15", "M16"]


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

    resultados.append(calcular_m13())

    resultados.sort(key=lambda m: (int(m["id"][1:]), m["unidad"]))

    contenido = json.dumps(resultados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    METRICAS_JSON.write_text(contenido, encoding="utf-8")

    print(f"Escrito {METRICAS_JSON.relative_to(ROOT)} con {len(resultados)} métricas.")
    for r in resultados:
        print(f"  - {r['id']} ({r['unidad']}): {r['valor']} [{r['estado']}]")

    return 0


if __name__ == "__main__":
    sys.exit(main())
