"""Pruebas de scripts/generar_resumen_corrida_vs_espejo.py con datos de
ejemplo mínimos (fixtures, sin tocar los datos reales del repo)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import generar_resumen_corrida_vs_espejo as resumen


@pytest.fixture
def repo(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    comparaciones_dir = datos / "registro" / "comparaciones"
    comparaciones_dir.mkdir(parents=True)
    ejecuciones_csv = datos / "registro" / "ejecuciones_agente.csv"
    espejo_sesiones_csv = datos / "registro" / "espejo_sesiones.csv"

    monkeypatch.setattr(resumen, "ROOT", tmp_path)
    monkeypatch.setattr(resumen, "DATOS_DIR", datos)
    monkeypatch.setattr(resumen, "COMPARACIONES_DIR", comparaciones_dir)
    monkeypatch.setattr(resumen, "EJECUCIONES_AGENTE_CSV", ejecuciones_csv)
    monkeypatch.setattr(resumen, "ESPEJO_SESIONES_CSV", espejo_sesiones_csv)
    return tmp_path


def _comparacion(coincidencias_exacta, coincidencias_binaria, diferencia):
    return {
        "concordancia_exacta": {"coincidencias": coincidencias_exacta, "total": 9, "porcentaje": 55.56},
        "concordancia_binaria": {"coincidencias": coincidencias_binaria, "total": 9, "porcentaje": 88.89},
        "diferencia_media_severidad": diferencia,
    }


def _escribir_fixture(repo):
    (resumen.COMPARACIONES_DIR / "run1.json").write_text(
        json.dumps(_comparacion(5, 8, 1.0)), encoding="utf-8"
    )
    (resumen.COMPARACIONES_DIR / "espejo_sesion1.json").write_text(
        json.dumps(_comparacion(5, 6, 1.0)), encoding="utf-8"
    )
    resumen.EJECUCIONES_AGENTE_CSV.write_text(
        "run_id,skill,costo_usd\nrun1,auditor-iso25010-seguridad,0.451\n",
        encoding="utf-8",
    )
    resumen.ESPEJO_SESIONES_CSV.write_text(
        "sesion,rondas_usadas,items_total,items_coinciden_ronda1,items_consenso_final,items_sin_consenso,costo_total_usd\n"
        "sesion1,3,9,7,9,0,2.7\n",
        encoding="utf-8",
    )


def test_resumen_trae_costo_y_concordancias_de_ambos_lados(repo):
    _escribir_fixture(repo)

    assert resumen.main(["run1", "sesion1"]) == 0

    salida = json.loads(
        (resumen.COMPARACIONES_DIR / "resumen_corrida_vs_espejo.json").read_text(encoding="utf-8")
    )
    assert salida["corrida_simple"]["run_id"] == "run1"
    assert salida["corrida_simple"]["costo_usd"] == 0.451
    assert salida["corrida_simple"]["concordancia_binaria_porcentaje"] == 88.89
    assert salida["sesion_espejo"]["sesion"] == "sesion1"
    assert salida["sesion_espejo"]["costo_usd"] == 2.7
    assert salida["sesion_espejo"]["concordancia_binaria_porcentaje"] == 88.89


def test_falla_con_mensaje_claro_si_falta_la_comparacion_de_la_corrida(repo):
    _escribir_fixture(repo)
    (resumen.COMPARACIONES_DIR / "run1.json").unlink()

    assert resumen.main(["run1", "sesion1"]) == 2


def test_falla_con_mensaje_claro_si_falta_la_comparacion_de_la_sesion(repo):
    _escribir_fixture(repo)
    (resumen.COMPARACIONES_DIR / "espejo_sesion1.json").unlink()

    assert resumen.main(["run1", "sesion1"]) == 2


def test_falla_con_mensaje_claro_si_falta_el_costo_de_la_corrida(repo):
    _escribir_fixture(repo)
    resumen.EJECUCIONES_AGENTE_CSV.write_text("run_id,skill,costo_usd\n", encoding="utf-8")

    assert resumen.main(["run1", "sesion1"]) == 2


def test_falla_con_mensaje_claro_si_falta_el_costo_de_la_sesion(repo):
    _escribir_fixture(repo)
    resumen.ESPEJO_SESIONES_CSV.write_text(
        "sesion,rondas_usadas,items_total,items_coinciden_ronda1,items_consenso_final,items_sin_consenso,costo_total_usd\n",
        encoding="utf-8",
    )

    assert resumen.main(["run1", "sesion1"]) == 2
