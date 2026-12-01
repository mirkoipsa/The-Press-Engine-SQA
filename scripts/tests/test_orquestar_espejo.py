"""Pruebas de extremo a extremo de scripts/orquestar_espejo.sh con un
ejecutable `claude` falso (scripts/tests/fakes/claude, modo de cola
FAKE_CLAUDE_RESULT_QUEUE_DIR): no hacen ninguna llamada real a la API ni
usan IA.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FAKE_CLAUDE_DIR = Path(__file__).resolve().parent / "fakes"
CLAVE_FALSA = "sk-ant-FAKE-CLAVE-DE-PRUEBA-NO-REAL"


@pytest.fixture
def mini_repo(tmp_path):
    destino = tmp_path / "repo"
    destino.mkdir()

    (destino / "scripts").mkdir()
    for nombre in (
        "orquestar_espejo.sh",
        "lib_orquestar.sh",
        "sesion_espejo.py",
        "comparar_espejo.py",
        "extraer_veredictos_claude.py",
        "verificar_evidencias.py",
        "validar_esquemas.py",
        "registrar_ejecucion_agente.py",
    ):
        shutil.copy(REPO_ROOT / "scripts" / nombre, destino / "scripts" / nombre)
    os.chmod(destino / "scripts" / "orquestar_espejo.sh", 0o755)

    shutil.copytree(REPO_ROOT / "esquemas", destino / "esquemas")
    shutil.copytree(
        REPO_ROOT / ".claude" / "skills" / "auditor-iso25010-seguridad",
        destino / ".claude" / "skills" / "auditor-iso25010-seguridad",
    )

    fuente_dir = destino / "TPE" / "src" / "main" / "java" / "com" / "software" / "TPE" / "model"
    fuente_dir.mkdir(parents=True)
    (fuente_dir / "User.java").write_text(
        "package com.software.TPE.model;\n\npublic class User {\n    private String password;\n}\n",
        encoding="utf-8",
    )

    (destino / "datos" / "listas").mkdir(parents=True)
    (destino / "datos" / "listas" / "mini.json").write_text(
        json.dumps([{"id_item": "CONF-Z1-1", "enunciado": "¿CONF-Z1-1?", "clausula": "confidencialidad"}]),
        encoding="utf-8",
    )

    return destino


def _veredicto(resultado, severidad, evidencia="TPE/src/main/java/com/software/TPE/model/User.java:4"):
    return [
        {
            "id_item": "CONF-Z1-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": resultado,
            "severidad": severidad,
            "evidencia_ref": evidencia,
        }
    ]


def _escribir_cola(tmp_path, guiones):
    """guiones: lista de (resultado, severidad, costo_usd). Arma la cola de
    resultados que consumirá el claude falso, uno por invocación, en orden."""
    cola_dir = tmp_path / "cola"
    cola_dir.mkdir()
    for idx, (resultado, severidad, costo) in enumerate(guiones, start=1):
        envoltorio = {
            "result": json.dumps(_veredicto(resultado, severidad)),
            "total_cost_usd": costo,
        }
        (cola_dir / f"{idx:02d}.json").write_text(json.dumps(envoltorio), encoding="utf-8")
    return cola_dir


def _env(cola_dir):
    env = os.environ.copy()
    env["PATH"] = f"{FAKE_CLAUDE_DIR}{os.pathsep}{env.get('PATH', '')}"
    env["FAKE_CLAUDE_RESULT_QUEUE_DIR"] = str(cola_dir)
    env.pop("FAKE_CLAUDE_RESULT_FILE", None)
    return env


def _correr(mini_repo, args, env):
    return subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), *args],
        cwd=mini_repo,
        env=env,
        input=f"{CLAVE_FALSA}\n",
        capture_output=True,
        text=True,
        timeout=60,
    )


def _consolidado(mini_repo):
    espejo_dir = mini_repo / "datos" / "registro" / "espejo"
    sesiones = list(espejo_dir.iterdir())
    assert len(sesiones) == 1
    return json.loads((sesiones[0] / "consolidado.json").read_text(encoding="utf-8"))


def _archivos_generados(mini_repo):
    datos = mini_repo / "datos"
    if not datos.exists():
        return []
    return [p for p in datos.rglob("*") if p.is_file()]


def test_dry_run_no_pide_clave_ni_llama_a_nada(mini_repo):
    env = _env(mini_repo / "cola_inexistente")
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--dry-run", "--lista", str(mini_repo / "datos" / "listas" / "mini.json")],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=30,
    )
    assert resultado.returncode == 0
    assert "no se pide clave ni se llama a la API" in resultado.stdout
    assert "Ronda 1: dos ejecuciones independientes (A y B)" in resultado.stdout
    assert not (mini_repo / "datos" / "registro").exists()


def test_a_y_b_coinciden_en_ronda1(mini_repo):
    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 0.1),  # ronda1 A
        ("no_cumple", 4, 0.1),  # ronda1 B
    ])
    env = _env(cola_dir)
    resultado = _correr(mini_repo, ["--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
                                     "--rondas", "3", "--tope-total-usd", "4.00"], env)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert len(consolidado) == 1
    assert consolidado[0]["estado"] == "coincide"
    assert consolidado[0]["ronda_consenso"] == 1
    assert consolidado[0]["veredicto"]["resultado"] == "no_cumple"

    sesiones_csv = (mini_repo / "datos" / "registro" / "espejo_sesiones.csv").read_text(encoding="utf-8")
    lineas = sesiones_csv.splitlines()
    assert len(lineas) == 2
    assert lineas[1].split(",")[1] == "1"  # rondas_usadas


def test_discrepan_y_convergen_en_ronda2(mini_repo):
    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 0.1),  # ronda1 A
        ("cumple", 1, 0.1),     # ronda1 B (discrepa)
        ("no_cumple", 4, 0.1),  # ronda2 A
        ("no_cumple", 5, 0.1),  # ronda2 B (converge, |4-5|<=1)
    ])
    env = _env(cola_dir)
    resultado = _correr(mini_repo, ["--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
                                     "--rondas", "3", "--tope-total-usd", "4.00"], env)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "coincide"
    assert consolidado[0]["ronda_consenso"] == 2

    espejo_dir = next((mini_repo / "datos" / "registro" / "espejo").iterdir())
    ronda1 = json.loads((espejo_dir / "ronda1.json").read_text(encoding="utf-8"))
    ronda2 = json.loads((espejo_dir / "ronda2.json").read_text(encoding="utf-8"))
    assert ronda1[0]["coincide"] is False
    assert ronda2[0]["coincide"] is True
    assert not (espejo_dir / "ronda3.json").exists()


def test_no_convergen_tras_ronda3_queda_sin_consenso(mini_repo):
    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 0.1), ("cumple", 1, 0.1),
        ("no_cumple", 4, 0.1), ("cumple", 1, 0.1),
        ("no_cumple", 4, 0.1), ("cumple", 1, 0.1),
    ])
    env = _env(cola_dir)
    resultado = _correr(mini_repo, ["--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
                                     "--rondas", "3", "--tope-total-usd", "4.00"], env)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "sin_consenso"
    assert consolidado[0]["ronda_consenso"] is None
    assert consolidado[0]["motivo_sin_consenso"] == "sin_acuerdo_tras_rondas"
    assert consolidado[0]["veredicto_a"]["resultado"] == "no_cumple"
    assert consolidado[0]["veredicto_b"]["resultado"] == "cumple"

    espejo_dir = next((mini_repo / "datos" / "registro" / "espejo").iterdir())
    assert (espejo_dir / "ronda3.json").exists()


def test_se_alcanza_el_tope_de_costo(mini_repo):
    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 1.0),  # ronda1 A
        ("cumple", 1, 1.0),     # ronda1 B (discrepa; costo acumulado 2.0)
    ])
    env = _env(cola_dir)
    resultado = _correr(mini_repo, ["--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
                                     "--rondas", "3", "--tope-total-usd", "1.5"], env)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Tope de costo acumulado" in resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "sin_consenso"
    assert consolidado[0]["motivo_sin_consenso"] == "tope_costo"
    assert consolidado[0]["veredicto_a"]["resultado"] == "no_cumple"
    assert consolidado[0]["veredicto_b"]["resultado"] == "cumple"

    espejo_dir = next((mini_repo / "datos" / "registro" / "espejo").iterdir())
    assert not (espejo_dir / "ronda2.json").exists()


def test_la_clave_nunca_aparece_en_ningun_archivo_generado(mini_repo):
    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 0.1),
        ("no_cumple", 4, 0.1),
    ])
    env = _env(cola_dir)
    resultado = _correr(mini_repo, ["--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
                                     "--rondas", "3", "--tope-total-usd", "4.00"], env)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert CLAVE_FALSA not in resultado.stdout
    assert CLAVE_FALSA not in resultado.stderr

    for archivo in _archivos_generados(mini_repo):
        contenido = archivo.read_bytes()
        assert CLAVE_FALSA.encode("utf-8") not in contenido, f"la clave apareció en {archivo}"
