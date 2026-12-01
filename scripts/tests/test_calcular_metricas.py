"""Pruebas de scripts/calcular_metricas.py con datos de ejemplo mínimos (fixtures)."""
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import calcular_metricas as cm


def _escribir_csv(path, filas):
    import csv

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["fecha_hora", "id_caso", "resultado", "nombre_prueba"])
        writer.writeheader()
        writer.writerows(filas)


def _escribir_jacoco(path, instr_covered, instr_missed, branch_covered, branch_missed):
    report = ET.Element("report", name="fixture")
    ET.SubElement(report, "counter", type="INSTRUCTION", missed=str(instr_missed), covered=str(instr_covered))
    ET.SubElement(report, "counter", type="BRANCH", missed=str(branch_missed), covered=str(branch_covered))
    ET.ElementTree(report).write(path, encoding="UTF-8", xml_declaration=True)


def _escribir_coverage_summary(path, stmts_pct, branches_pct):
    contenido = {
        "total": {
            "statements": {"total": 100, "covered": stmts_pct, "pct": stmts_pct},
            "branches": {"total": 100, "covered": branches_pct, "pct": branches_pct},
        }
    }
    path.write_text(json.dumps(contenido), encoding="utf-8")


def _escribir_dd_scan2(path, hallazgos_sca):
    contenido = {
        "summary": {"total": len(hallazgos_sca)},
        "results": {
            "sca": hallazgos_sca,
            "sast": [],
            "iac": [],
            "secrets": [],
        },
    }
    path.write_text(json.dumps(contenido), encoding="utf-8")


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Redirige todas las rutas de entrada/salida del módulo a un directorio temporal."""
    datos_dir = tmp_path / "datos"
    datos_dir.mkdir()
    (datos_dir / "fuentes").mkdir()

    monkeypatch.setattr(cm, "ROOT", tmp_path)
    monkeypatch.setattr(cm, "DATOS_DIR", datos_dir)
    monkeypatch.setattr(cm, "EJECUCIONES_CSV", datos_dir / "ejecuciones.csv")
    monkeypatch.setattr(cm, "JACOCO_XML", tmp_path / "jacoco.xml")
    monkeypatch.setattr(cm, "JEST_COVERAGE_SUMMARY", tmp_path / "coverage-summary.json")
    monkeypatch.setattr(cm, "DD_SCAN2", datos_dir / "fuentes" / "dd-scan2.json")
    monkeypatch.setattr(cm, "METRICAS_JSON", datos_dir / "metricas.json")
    return tmp_path


def _metrica_por_id_unidad(resultados, id_, unidad=None):
    candidatos = [m for m in resultados if m["id"] == id_ and (unidad is None or m["unidad"] == unidad)]
    assert candidatos, f"no se encontró métrica {id_} ({unidad})"
    return candidatos[0]


def test_m1_tasa_aprobacion(entorno):
    filas = [{"fecha_hora": "x", "id_caso": f"CP-BE-{i:02d}", "resultado": "pasa", "nombre_prueba": "t"} for i in range(1, 63)]
    filas += [
        {"fecha_hora": "x", "id_caso": f"CP-BE-{i:02d}", "resultado": "falla por defecto conocido", "nombre_prueba": "t"}
        for i in range(63, 101)
    ]
    _escribir_csv(cm.EJECUCIONES_CSV, filas)

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m1 = _metrica_por_id_unidad(resultados, "M1")
    assert m1["estado"] == "calculada"
    assert m1["valor"] == 62.0


def test_m5_sin_dato_sin_casos_corregidos(entorno):
    filas = [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}]
    _escribir_csv(cm.EJECUCIONES_CSV, filas)

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m5 = _metrica_por_id_unidad(resultados, "M5")
    assert m5["estado"] == "sin_dato"
    assert m5["valor"] is None


def test_m2_backend_y_frontend(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    _escribir_jacoco(cm.JACOCO_XML, instr_covered=746, instr_missed=254, branch_covered=464, branch_missed=536)
    _escribir_coverage_summary(cm.JEST_COVERAGE_SUMMARY, stmts_pct=60.9, branches_pct=47.9)

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    backend_instr = _metrica_por_id_unidad(resultados, "M2", "porcentaje_instrucciones_backend")
    backend_branch = _metrica_por_id_unidad(resultados, "M2", "porcentaje_ramas_backend")
    frontend_instr = _metrica_por_id_unidad(resultados, "M2", "porcentaje_instrucciones_frontend")
    frontend_branch = _metrica_por_id_unidad(resultados, "M2", "porcentaje_ramas_frontend")

    assert backend_instr["valor"] == 74.6
    assert backend_branch["valor"] == 46.4
    assert frontend_instr["valor"] == 60.9
    assert frontend_branch["valor"] == 47.9
    assert all(m["estado"] == "calculada" for m in (backend_instr, backend_branch, frontend_instr, frontend_branch))


def test_m13_hallazgos_sca_criticos_y_altos(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    hallazgos = [
        {"severity": "CRITICAL", "rule": "CVE-1", "file": "a@1.0.0"},
        {"severity": "HIGH", "rule": "CVE-2", "file": "b@1.0.0"},
        {"severity": "HIGH", "rule": "CVE-3", "file": "c@1.0.0"},
        {"severity": "MEDIUM", "rule": "CVE-4", "file": "d@1.0.0"},
        {"severity": "LOW", "rule": "CVE-5", "file": "e@1.0.0"},
    ]
    _escribir_dd_scan2(cm.DD_SCAN2, hallazgos)

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m13 = _metrica_por_id_unidad(resultados, "M13")
    assert m13["estado"] == "calculada"
    assert m13["valor"] == 3


def test_metricas_sin_fuente_quedan_sin_dato(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    for id_ in cm.METRICAS_SIN_FUENTE:
        m = _metrica_por_id_unidad(resultados, id_)
        assert m["estado"] == "sin_dato"
        assert m["valor"] is None
        assert m["fuente"] == []


def test_dos_ejecuciones_producen_archivo_identico(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    _escribir_jacoco(cm.JACOCO_XML, instr_covered=1, instr_missed=1, branch_covered=1, branch_missed=1)
    _escribir_coverage_summary(cm.JEST_COVERAGE_SUMMARY, stmts_pct=50.0, branches_pct=50.0)
    _escribir_dd_scan2(cm.DD_SCAN2, [{"severity": "HIGH", "rule": "CVE-1", "file": "a@1.0.0"}])

    cm.main()
    primera = cm.METRICAS_JSON.read_bytes()

    cm.main()
    segunda = cm.METRICAS_JSON.read_bytes()

    assert primera == segunda
