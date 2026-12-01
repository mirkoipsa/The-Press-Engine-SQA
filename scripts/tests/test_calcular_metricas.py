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
    monkeypatch.setattr(cm, "VALIDACION_JSON", datos_dir / "validacion.json")
    monkeypatch.setattr(cm, "EVIDENCIAS_DIR", datos_dir / "registro" / "evidencias")
    monkeypatch.setattr(cm, "EJECUCIONES_AGENTE_CSV", datos_dir / "registro" / "ejecuciones_agente.csv")
    monkeypatch.setattr(cm, "COMPARACIONES_DIR", datos_dir / "registro" / "comparaciones")
    monkeypatch.setattr(cm, "ESPEJO_DIR", datos_dir / "registro" / "espejo")
    monkeypatch.setattr(cm, "ESPEJO_SESIONES_CSV", datos_dir / "registro" / "espejo_sesiones.csv")
    monkeypatch.setattr(cm, "REVISIONES_CSV", datos_dir / "registro" / "revisiones.csv")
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


def test_m10_desde_validacion_json(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    cm.VALIDACION_JSON.write_text(
        json.dumps({"total": 10, "validos": 9, "invalidos": 1, "porcentaje_valido": 90.0}),
        encoding="utf-8",
    )

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m10 = _metrica_por_id_unidad(resultados, "M10")
    assert m10["estado"] == "calculada"
    assert m10["valor"] == 90.0


def test_m10_sin_dato_sin_validacion_json(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m10 = _metrica_por_id_unidad(resultados, "M10")
    assert m10["estado"] == "sin_dato"
    assert m10["valor"] is None


def test_m11_porcentaje_sin_evidencia_verificable(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    cm.EVIDENCIAS_DIR.mkdir(parents=True)
    (cm.EVIDENCIAS_DIR / "run1.json").write_text(
        json.dumps(
            [
                {"tipo": "afirmacion_auditada", "texto": "a", "evidencia_ref": "x.java:1", "verificable": True},
                {"tipo": "afirmacion_auditada", "texto": "b", "evidencia_ref": "y.java:2", "verificable": False},
                {"tipo": "afirmacion_auditada", "texto": "c", "evidencia_ref": "z.java:3", "verificable": False},
                {"tipo": "afirmacion_auditada", "texto": "d", "evidencia_ref": "w.java:4", "verificable": True},
            ]
        ),
        encoding="utf-8",
    )

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m11 = _metrica_por_id_unidad(resultados, "M11")
    assert m11["estado"] == "calculada"
    assert m11["valor"] == 50.0


def test_m11_sin_dato_sin_evidencias(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m11 = _metrica_por_id_unidad(resultados, "M11")
    assert m11["estado"] == "sin_dato"
    assert m11["valor"] is None


def test_m12_suma_costo_por_skill(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    cm.EJECUCIONES_AGENTE_CSV.parent.mkdir(parents=True)
    import csv as csv_mod

    with cm.EJECUCIONES_AGENTE_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv_mod.writer(f)
        writer.writerow([
            "run_id", "skill", "modelo_solicitado", "modelo", "version_claude", "tope_turnos_aplicado",
            "turnos", "costo_usd", "duracion_ms", "veredictos_total", "veredictos_validos",
            "formato_estricto", "reprocesado",
        ])
        writer.writerow(["r1", "auditor-iso25010-seguridad", "sonnet", "m", "v", "t", 5, "0.10", 1000, 9, 9, "true", "false"])
        writer.writerow(["r2", "auditor-iso25010-seguridad", "sonnet", "m", "v", "t", 5, "0.25", 1000, 9, 8, "false", "false"])
        writer.writerow(["r3", "otra-skill", "sonnet", "m", "v", "t", 5, "1.00", 1000, 5, 5, "true", "false"])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m12_auditor = _metrica_por_id_unidad(resultados, "M12", "costo_usd_auditor-iso25010-seguridad")
    m12_otra = _metrica_por_id_unidad(resultados, "M12", "costo_usd_otra-skill")
    assert m12_auditor["estado"] == "calculada"
    assert m12_auditor["valor"] == pytest.approx(0.35)
    assert m12_otra["valor"] == pytest.approx(1.00)


def test_m12_sin_dato_sin_ejecuciones_agente(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    m12 = _metrica_por_id_unidad(resultados, "M12")
    assert m12["estado"] == "sin_dato"
    assert m12["valor"] is None


def _escribir_comparacion(path, *, exacta, binaria, diff_media, n_problema_ambos):
    path.parent.mkdir(parents=True, exist_ok=True)
    contenido = {
        "tipo": "comparacion",
        "run_id": path.stem,
        "referencia": "datos/referencia/inspeccion_confidencialidad.csv",
        "origen_referencia": "inspección de la fase 1: inspector declarado Claude (IA), decisión del equipo Aprobado",
        "total_items": exacta["total"],
        "concordancia_exacta": exacta,
        "concordancia_binaria": binaria,
        "diferencia_media_severidad": diff_media,
        "items_con_problema_en_ambos": n_problema_ambos,
        "discrepancias": [],
    }
    path.write_text(json.dumps(contenido), encoding="utf-8")


def test_m14_agrega_concordancias_de_varias_comparaciones(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    cm.COMPARACIONES_DIR.mkdir(parents=True)
    _escribir_comparacion(
        cm.COMPARACIONES_DIR / "run1.json",
        exacta={"coincidencias": 7, "total": 9, "porcentaje": 77.78},
        binaria={"coincidencias": 8, "total": 9, "porcentaje": 88.89},
        diff_media=1.0,
        n_problema_ambos=4,
    )
    _escribir_comparacion(
        cm.COMPARACIONES_DIR / "run2.json",
        exacta={"coincidencias": 1, "total": 1, "porcentaje": 100.0},
        binaria={"coincidencias": 1, "total": 1, "porcentaje": 100.0},
        diff_media=3.0,
        n_problema_ambos=1,
    )

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    exacta = _metrica_por_id_unidad(resultados, "M14", "concordancia_exacta_porcentaje")
    binaria = _metrica_por_id_unidad(resultados, "M14", "concordancia_binaria_porcentaje")
    diff = _metrica_por_id_unidad(resultados, "M14", "diferencia_media_severidad")

    assert exacta["estado"] == "calculada"
    assert exacta["valor"] == pytest.approx(round(8 / 10 * 100, 2))  # (7+1)/(9+1)
    assert binaria["valor"] == pytest.approx(round(9 / 10 * 100, 2))  # (8+1)/(9+1)
    # Promedio ponderado por items_con_problema_en_ambos: (1.0*4 + 3.0*1) / 5
    assert diff["valor"] == pytest.approx(round((1.0 * 4 + 3.0 * 1) / 5, 3))


def test_m14_ignora_resumen_corrida_vs_espejo(entorno):
    # resumen_corrida_vs_espejo.json vive en la misma carpeta pero no es un
    # objeto "comparacion" (otra forma, generado por
    # generar_resumen_corrida_vs_espejo.py): no debe romper M14 ni contarse.
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])
    cm.COMPARACIONES_DIR.mkdir(parents=True)
    _escribir_comparacion(
        cm.COMPARACIONES_DIR / "run1.json",
        exacta={"coincidencias": 1, "total": 1, "porcentaje": 100.0},
        binaria={"coincidencias": 1, "total": 1, "porcentaje": 100.0},
        diff_media=1.0,
        n_problema_ambos=1,
    )
    (cm.COMPARACIONES_DIR / cm.RESUMEN_CORRIDA_VS_ESPEJO).write_text(
        json.dumps({"corrida_simple": {}, "sesion_espejo": {}}), encoding="utf-8"
    )

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    exacta = _metrica_por_id_unidad(resultados, "M14", "concordancia_exacta_porcentaje")
    assert exacta["estado"] == "calculada"
    assert exacta["valor"] == pytest.approx(100.0)


def test_m14_sin_dato_sin_comparaciones(entorno):
    _escribir_csv(cm.EJECUCIONES_CSV, [{"fecha_hora": "x", "id_caso": "CP-BE-01", "resultado": "pasa", "nombre_prueba": "t"}])

    cm.main()

    resultados = json.loads(cm.METRICAS_JSON.read_text(encoding="utf-8"))
    for unidad in ("concordancia_exacta_porcentaje", "concordancia_binaria_porcentaje", "diferencia_media_severidad"):
        m14 = _metrica_por_id_unidad(resultados, "M14", unidad)
        assert m14["estado"] == "sin_dato"
        assert m14["valor"] is None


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
