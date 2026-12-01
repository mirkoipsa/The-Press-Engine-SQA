"""Pruebas de scripts/comparar_con_referencia.py con datos de ejemplo mínimos
(fixtures, sin tocar los datos reales del repo ni la referencia real)."""
import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import comparar_con_referencia as cr


@pytest.fixture
def repo(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    veredictos_dir = datos / "registro" / "veredictos"
    comparaciones_dir = datos / "registro" / "comparaciones"
    veredictos_dir.mkdir(parents=True)

    espejo_dir = datos / "registro" / "espejo"

    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cr, "DATOS_DIR", datos)
    monkeypatch.setattr(cr, "VEREDICTOS_DIR", veredictos_dir)
    monkeypatch.setattr(cr, "ESPEJO_DIR", espejo_dir)
    monkeypatch.setattr(cr, "COMPARACIONES_DIR", comparaciones_dir)
    monkeypatch.setattr(cr, "REFERENCIA_POR_DEFECTO", datos / "referencia" / "inspeccion_confidencialidad.csv")
    return tmp_path


def _escribir_veredictos(repo, run_id, veredictos):
    path = cr.VEREDICTOS_DIR / f"{run_id}.json"
    path.write_text(json.dumps(veredictos), encoding="utf-8")


def _escribir_referencia(repo, filas, path=None):
    destino = path or cr.REFERENCIA_POR_DEFECTO
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id_item", "resultado_ref", "severidad_ref"])
        writer.writerows(filas)
    return destino


def _veredicto(id_item, resultado, severidad=1):
    return {
        "id_item": id_item,
        "norma": "ISO25010",
        "clausula": "confidencialidad",
        "resultado": resultado,
        "severidad": severidad,
        "evidencia_ref": "Foo.java:1",
    }


def test_concordancia_total_cuando_todo_coincide(repo):
    _escribir_referencia(repo, [["A", "cumple", 1], ["B", "no_cumple", 4]])
    _escribir_veredictos(
        repo, "run1", [_veredicto("A", "cumple", 1), _veredicto("B", "no_cumple", 4)]
    )

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"] == {"coincidencias": 2, "total": 2, "porcentaje": 100.0}
    assert salida["concordancia_binaria"] == {"coincidencias": 2, "total": 2, "porcentaje": 100.0}
    assert salida["discrepancias"] == []
    assert salida["origen_referencia"] == (
        "inspección de la fase 1: inspector declarado Claude (IA), decisión del equipo Aprobado"
    )
    assert salida["tipo"] == "comparacion"
    assert salida["run_id"] == "run1"


def test_parcial_cuenta_como_no_cumple_del_todo_en_binaria(repo):
    # Referencia dice parcial, veredicto dice no_cumple: no coincide exacto,
    # pero en la escala binaria (cumple vs. no cumple del todo) sí coincide.
    _escribir_referencia(repo, [["A", "parcial", 2]])
    _escribir_veredictos(repo, "run1", [_veredicto("A", "no_cumple", 3)])

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"]["coincidencias"] == 0
    assert salida["concordancia_binaria"]["coincidencias"] == 1
    assert len(salida["discrepancias"]) == 1
    assert salida["discrepancias"][0]["id_item"] == "A"


def test_no_determinable_no_cuenta_como_coincidencia(repo):
    _escribir_referencia(repo, [["A", "cumple", 1]])
    _escribir_veredictos(repo, "run1", [_veredicto("A", "no_determinable", 1)])

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"]["coincidencias"] == 0
    assert salida["concordancia_binaria"]["coincidencias"] == 0
    assert len(salida["discrepancias"]) == 1


def test_diferencia_media_severidad_solo_cuando_ambos_ven_problema(repo):
    _escribir_referencia(
        repo,
        [
            ["A", "no_cumple", 5],   # ambos ven problema: |3-5| = 2
            ["B", "parcial", 2],     # ambos ven problema: |2-2| = 0
            ["C", "cumple", 1],      # ninguno ve problema: no cuenta
            ["D", "no_cumple", 4],   # veredicto dice cumple: no cuenta (no ambos)
        ],
    )
    _escribir_veredictos(
        repo,
        "run1",
        [
            _veredicto("A", "no_cumple", 3),
            _veredicto("B", "parcial", 2),
            _veredicto("C", "cumple", 1),
            _veredicto("D", "cumple", 1),
        ],
    )

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["items_con_problema_en_ambos"] == 2
    assert salida["diferencia_media_severidad"] == pytest.approx(1.0)  # (2 + 0) / 2


def test_sin_items_con_problema_en_ambos_da_none(repo):
    _escribir_referencia(repo, [["A", "cumple", 1]])
    _escribir_veredictos(repo, "run1", [_veredicto("A", "cumple", 1)])

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["items_con_problema_en_ambos"] == 0
    assert salida["diferencia_media_severidad"] is None


def test_item_sin_veredicto_correspondiente_es_discrepancia(repo):
    _escribir_referencia(repo, [["A", "cumple", 1], ["B", "no_cumple", 5]])
    _escribir_veredictos(repo, "run1", [_veredicto("A", "cumple", 1)])  # falta B

    assert cr.main(["run1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"]["total"] == 2
    assert salida["concordancia_exacta"]["coincidencias"] == 1
    discrepancia_b = next(d for d in salida["discrepancias"] if d["id_item"] == "B")
    assert discrepancia_b["resultado_veredicto"] is None
    assert discrepancia_b["severidad_veredicto"] is None


def test_falla_con_mensaje_claro_si_falta_el_veredicto(repo):
    _escribir_referencia(repo, [["A", "cumple", 1]])

    assert cr.main(["run-inexistente"]) == 2


def test_falla_con_mensaje_claro_si_falta_la_referencia(repo):
    _escribir_veredictos(repo, "run1", [_veredicto("A", "cumple", 1)])

    assert cr.main(["run1"]) == 2


def _escribir_consolidado(repo, sesion, items):
    path = cr.ESPEJO_DIR / sesion / "consolidado.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items), encoding="utf-8")


def _final_coincide(id_item, resultado, severidad=1):
    return {
        "tipo": "veredicto_final_espejo",
        "id_item": id_item,
        "estado": "coincide",
        "ronda_consenso": 1,
        "veredicto": _veredicto(id_item, resultado, severidad),
    }


def _final_sin_consenso(id_item, resultado_a, resultado_b, severidad_a=1, severidad_b=1):
    return {
        "tipo": "veredicto_final_espejo",
        "id_item": id_item,
        "estado": "sin_consenso",
        "ronda_consenso": None,
        "motivo_sin_consenso": "sin_acuerdo_tras_rondas",
        "veredicto_a": _veredicto(id_item, resultado_a, severidad_a),
        "veredicto_b": _veredicto(id_item, resultado_b, severidad_b),
    }


def test_sesion_compara_contra_el_consolidado_de_espejo(repo):
    _escribir_referencia(repo, [["A", "cumple", 1], ["B", "no_cumple", 4]])
    _escribir_consolidado(
        repo,
        "sesion1",
        [_final_coincide("A", "cumple", 1), _final_coincide("B", "no_cumple", 4)],
    )

    assert cr.main(["--sesion", "sesion1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "espejo_sesion1.json").read_text(encoding="utf-8"))
    assert salida["run_id"] == "sesion1"
    assert salida["concordancia_exacta"] == {"coincidencias": 2, "total": 2, "porcentaje": 100.0}


def test_sesion_sin_consenso_usa_el_veredicto_de_a(repo):
    _escribir_referencia(repo, [["A", "no_cumple", 4]])
    _escribir_consolidado(
        repo,
        "sesion1",
        [_final_sin_consenso("A", "no_cumple", "cumple", severidad_a=4, severidad_b=1)],
    )

    assert cr.main(["--sesion", "sesion1"]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "espejo_sesion1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"]["coincidencias"] == 1


def test_sesion_inexistente_falla_con_mensaje_claro(repo):
    _escribir_referencia(repo, [["A", "cumple", 1]])

    assert cr.main(["--sesion", "sesion-inexistente"]) == 2


def test_acepta_ruta_de_referencia_explicita(repo, tmp_path):
    otra_ruta = tmp_path / "otra_referencia.csv"
    _escribir_referencia(repo, [["A", "cumple", 1]], path=otra_ruta)
    _escribir_veredictos(repo, "run1", [_veredicto("A", "cumple", 1)])

    assert cr.main(["run1", str(otra_ruta)]) == 0

    salida = json.loads((cr.COMPARACIONES_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida["concordancia_exacta"]["coincidencias"] == 1
