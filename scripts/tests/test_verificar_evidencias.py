"""Pruebas de scripts/verificar_evidencias.py con datos de ejemplo mínimos (fixtures)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import verificar_evidencias as ver


@pytest.fixture
def repo(tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    veredictos_dir = datos / "registro" / "veredictos"
    evidencias_dir = datos / "registro" / "evidencias"
    veredictos_dir.mkdir(parents=True)

    monkeypatch.setattr(ver, "ROOT", tmp_path)
    monkeypatch.setattr(ver, "VEREDICTOS_DIR", veredictos_dir)
    monkeypatch.setattr(ver, "EVIDENCIAS_DIR", evidencias_dir)
    return tmp_path


def _escribir_veredictos(repo, run_id, veredictos):
    path = ver.VEREDICTOS_DIR / f"{run_id}.json"
    path.write_text(json.dumps(veredictos), encoding="utf-8")


def test_evidencia_valida_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\nlinea 2\nlinea 3\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "Foo.java:2",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert len(salida) == 1
    assert salida[0]["verificable"] is True


def test_evidencia_con_archivo_inexistente_no_es_verificable(repo):
    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "NoExiste.java:1",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_evidencia_con_linea_fuera_de_rango_no_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\nlinea 2\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "Foo.java:99",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_evidencia_con_linea_vacia_no_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\n\nlinea 3\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "Foo.java:2",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_no_aplica_sin_evidencia_se_omite(repo):
    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_aplica",
                "severidad": 1,
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida == []


def test_porcentaje_sin_evidencia_verificable(repo, capsys):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\nlinea 2\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z1-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "cumple",
                "severidad": 1,
                "evidencia_ref": "Foo.java:1",
            },
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "NoExiste.java:1",
            },
        ],
    )

    assert ver.main(["run1"]) == 0

    salida_consola = capsys.readouterr().out
    assert "50.0%" in salida_consola


def test_evidencia_con_lista_de_lineas_y_rangos_valida_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text(
        "linea 1\nlinea 2\nlinea 3\nlinea 4\nlinea 5\nlinea 6\nlinea 7\n",
        encoding="utf-8",
    )

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "parcial",
                "severidad": 3,
                "evidencia_ref": "Foo.java:1,3,5-7",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is True


def test_evidencia_con_lista_con_un_componente_fuera_de_rango_no_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\nlinea 2\nlinea 3\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "parcial",
                "severidad": 3,
                "evidencia_ref": "Foo.java:1,2,99",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_evidencia_con_lista_con_un_componente_vacio_no_es_verificable(repo):
    archivo = repo / "Foo.java"
    archivo.write_text("linea 1\n\nlinea 3\n", encoding="utf-8")

    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "parcial",
                "severidad": 3,
                "evidencia_ref": "Foo.java:1,2,3",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_evidencia_fuera_del_repo_no_es_verificable(repo):
    _escribir_veredictos(
        repo,
        "run1",
        [
            {
                "id_item": "CONF-Z2-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_cumple",
                "severidad": 5,
                "evidencia_ref": "../fuera.java:1",
            }
        ],
    )

    assert ver.main(["run1"]) == 0

    salida = json.loads((ver.EVIDENCIAS_DIR / "run1.json").read_text(encoding="utf-8"))
    assert salida[0]["verificable"] is False


def test_archivo_de_entrada_ausente_termina_con_error(repo):
    assert ver.main(["run-inexistente"]) == 2


def test_json_de_entrada_invalido_termina_con_error(repo):
    path = ver.VEREDICTOS_DIR / "run1.json"
    path.write_text("{ esto no es json", encoding="utf-8")

    assert ver.main(["run1"]) == 2
