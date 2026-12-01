"""Pruebas de scripts/extraer_veredictos_claude.py con datos de ejemplo
mínimos (fixtures). No llama a ninguna API ni usa IA: solo interpreta texto
ya generado (el campo "result" de una salida de `claude -p --output-format
json`)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import extraer_veredictos_claude as ev

VEREDICTO = [
    {
        "id_item": "CONF-Z2-1",
        "norma": "ISO25010",
        "clausula": "confidencialidad",
        "resultado": "no_cumple",
        "severidad": 4,
        "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
    }
]


def _run(tmp_path, result_texto, run_id="run1"):
    crudo = tmp_path / "crudo.json"
    crudo.write_text(
        json.dumps(
            {
                "num_turns": 9,
                "total_cost_usd": 0.2,
                "duration_ms": 1000,
                "modelUsage": {"claude-sonnet-5": {}},
                "result": result_texto,
            }
        ),
        encoding="utf-8",
    )
    salida_dir = tmp_path / "veredictos"
    status = ev.main([str(crudo), run_id, str(salida_dir)])
    return status, salida_dir


# --- desenvolver_resultado (unidad) ---

def test_desenvolver_arreglo_estricto():
    texto, estricto, extra = ev.desenvolver_resultado("[1, 2]")
    assert (texto, estricto, extra) == ("[1, 2]", True, False)


def test_desenvolver_envoltura_unica_sin_texto_extra():
    texto, estricto, extra = ev.desenvolver_resultado("```json\n[1, 2]\n```")
    assert (texto, estricto, extra) == ("[1, 2]", False, False)


def test_desenvolver_texto_antes_del_bloque():
    texto, estricto, extra = ev.desenvolver_resultado(
        "Confirmado, con esta evidencia adicional:\n\n```json\n[1, 2]\n```"
    )
    assert (texto, estricto, extra) == ("[1, 2]", False, True)


def test_desenvolver_texto_despues_del_bloque():
    texto, estricto, extra = ev.desenvolver_resultado("```json\n[1, 2]\n```\n\nEso es todo.")
    assert (texto, estricto, extra) == ("[1, 2]", False, True)


def test_desenvolver_dos_bloques_usa_el_ultimo():
    texto, estricto, extra = ev.desenvolver_resultado(
        "Primer intento:\n```json\n[1]\n```\nCorregido:\n```json\n[2]\n```"
    )
    assert (texto, estricto, extra) == ("[2]", False, True)


def test_desenvolver_sin_bloque_y_con_texto_sigue_invalido():
    texto, estricto, extra = ev.desenvolver_resultado("Aquí está el resultado: [1, 2]\nEso es todo.")
    assert estricto is False
    assert extra is False
    # No hay bloque que extraer: el texto devuelto es el original (sin
    # envoltura), que json.loads no va a poder interpretar como arreglo.
    with pytest.raises(json.JSONDecodeError):
        json.loads(texto)


# --- main() (extremo a extremo sobre un crudo.json de ejemplo) ---

def test_main_texto_antes_del_bloque_se_acepta(tmp_path):
    result_texto = "Confirmado, con esta evidencia adicional:\n\n```json\n" + json.dumps(VEREDICTO) + "\n```"
    status, salida_dir = _run(tmp_path, result_texto)

    assert status == 0
    contenido = json.loads((salida_dir / "run1.json").read_text(encoding="utf-8"))
    assert contenido == VEREDICTO


def test_main_texto_despues_del_bloque_se_acepta(tmp_path):
    result_texto = "```json\n" + json.dumps(VEREDICTO) + "\n```\n\nEso es todo."
    status, salida_dir = _run(tmp_path, result_texto)

    assert status == 0
    contenido = json.loads((salida_dir / "run1.json").read_text(encoding="utf-8"))
    assert contenido == VEREDICTO


def test_main_dos_bloques_usa_el_ultimo(tmp_path):
    otro_veredicto = [dict(VEREDICTO[0], id_item="CONF-Z2-2")]
    result_texto = (
        "Primer intento:\n```json\n" + json.dumps(VEREDICTO) + "\n```\n"
        "Corregido:\n```json\n" + json.dumps(otro_veredicto) + "\n```"
    )
    status, salida_dir = _run(tmp_path, result_texto)

    assert status == 0
    contenido = json.loads((salida_dir / "run1.json").read_text(encoding="utf-8"))
    assert contenido == otro_veredicto


def test_main_sin_bloque_y_con_texto_sigue_invalido(tmp_path):
    result_texto = "Aquí está el resultado:\n" + json.dumps(VEREDICTO) + "\nEso es todo."
    status, salida_dir = _run(tmp_path, result_texto)

    assert status == 1
    assert not salida_dir.exists()
