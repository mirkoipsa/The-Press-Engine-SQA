"""Pruebas de extremo a extremo de scripts/orquestar.sh con un ejecutable
`claude` falso (scripts/tests/fakes/claude): no hacen ninguna llamada real a
la API ni usan IA.
"""
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FAKE_CLAUDE_DIR = Path(__file__).resolve().parent / "fakes"
CLAVE_FALSA = "sk-ant-FAKE-CLAVE-DE-PRUEBA-NO-REAL"


@pytest.fixture
def mini_repo(tmp_path):
    """Copia el mínimo necesario de este repo a un directorio temporal, para
    que orquestar.sh (que resuelve ROOT a partir de su propia ubicación) se
    pueda ejecutar de forma aislada, sin tocar datos/ del repo real."""
    destino = tmp_path / "repo"
    destino.mkdir()

    (destino / "scripts").mkdir()
    for nombre in (
        "orquestar.sh",
        "lib_orquestar.sh",
        "validar_esquemas.py",
        "verificar_evidencias.py",
        "extraer_veredictos_claude.py",
        "registrar_ejecucion_agente.py",
    ):
        shutil.copy(REPO_ROOT / "scripts" / nombre, destino / "scripts" / nombre)
    os.chmod(destino / "scripts" / "orquestar.sh", 0o755)

    shutil.copytree(REPO_ROOT / "esquemas", destino / "esquemas")

    shutil.copytree(
        REPO_ROOT / ".claude" / "skills" / "auditor-iso25010-seguridad",
        destino / ".claude" / "skills" / "auditor-iso25010-seguridad",
    )

    # Un archivo fuente real dentro del "repo" para citar como evidencia.
    fuente_dir = destino / "TPE" / "src" / "main" / "java" / "com" / "software" / "TPE" / "model"
    fuente_dir.mkdir(parents=True)
    (fuente_dir / "User.java").write_text(
        "package com.software.TPE.model;\n"
        "\n"
        "public class User {\n"
        "    private String password;\n"
        "}\n",
        encoding="utf-8",
    )

    return destino


def _escribir_lista(path, ids):
    items = [{"id_item": i, "enunciado": f"¿{i}?", "clausula": "confidencialidad"} for i in ids]
    path.write_text(json.dumps(items), encoding="utf-8")


def _env_con_claude_falso(fake_result_file=None):
    env = os.environ.copy()
    env["PATH"] = f"{FAKE_CLAUDE_DIR}{os.pathsep}{env.get('PATH', '')}"
    if fake_result_file is not None:
        env["FAKE_CLAUDE_RESULT_FILE"] = str(fake_result_file)
    else:
        env.pop("FAKE_CLAUDE_RESULT_FILE", None)
    return env


def _correr_orquestar(mini_repo, args, env, entrada=None):
    return subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar.sh"), *args],
        cwd=mini_repo,
        env=env,
        input=entrada,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _archivos_generados(mini_repo):
    registro = mini_repo / "datos" / "registro"
    if not registro.exists():
        return []
    return [p for p in registro.rglob("*") if p.is_file()]


def _env_sin_claude(tmp_path):
    """Entorno donde cualquier intento de invocar `claude` (el real o el
    falso) falla fuerte y de forma reconocible: --reprocesar no debe llamar
    a ninguno de los dos."""
    veneno_dir = tmp_path / "claude_veneno"
    veneno_dir.mkdir()
    veneno = veneno_dir / "claude"
    veneno.write_text("#!/usr/bin/env bash\nexit 99\n", encoding="utf-8")
    veneno.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{veneno_dir}{os.pathsep}{env.get('PATH', '')}"
    env.pop("FAKE_CLAUDE_RESULT_FILE", None)
    return env


def _escribir_crudo(path, *, result_text, num_turns=24, total_cost_usd=0.45, duration_ms=99786):
    crudo = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "duration_ms": duration_ms,
        "duration_api_ms": duration_ms - 100,
        "num_turns": num_turns,
        "result": result_text,
        "session_id": "fake-session",
        "total_cost_usd": total_cost_usd,
        "modelUsage": {"claude-sonnet-5": {"inputTokens": 1000, "outputTokens": 200}},
    }
    path.write_text(json.dumps(crudo), encoding="utf-8")


def test_dry_run_no_pide_clave_ni_llama_a_nada(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z1-1"])
    env = _env_con_claude_falso()

    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista), "--dry-run"], env, entrada="")

    assert resultado.returncode == 0
    assert "no se pide clave ni se llama a la API" in resultado.stdout
    assert "--- Prompt ---" in resultado.stdout
    assert "CONF-Z1-1" in resultado.stdout
    # No debió crear ningún registro de ejecución.
    assert not (mini_repo / "datos").exists()


def test_dry_run_detecta_ausencia_de_max_turns(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z1-1"])
    env = _env_con_claude_falso()

    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista), "--dry-run"], env, entrada="")

    assert "sin_bandera_max_turns" in resultado.stdout
    assert "--max-budget-usd\n1.50" in resultado.stdout
    assert "--max-turns" not in resultado.stdout


def test_dry_run_pasa_modelo_explicito_por_defecto(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z1-1"])
    env = _env_con_claude_falso()

    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista), "--dry-run"], env, entrada="")

    assert "Modelo solicitado (--model): sonnet" in resultado.stdout
    assert "--model\nsonnet" in resultado.stdout


def test_dry_run_respeta_auditor_model_del_entorno(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z1-1"])
    env = _env_con_claude_falso()
    env["AUDITOR_MODEL"] = "opus"

    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista), "--dry-run"], env, entrada="")

    assert "Modelo solicitado (--model): opus" in resultado.stdout
    assert "--model\nopus" in resultado.stdout


def test_dry_run_muestra_reglas_de_denegacion_de_lectura(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z1-1"])
    env = _env_con_claude_falso()

    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista), "--dry-run"], env, entrada="")

    assert "Reglas de denegación de lectura (independencia del auditor):" in resultado.stdout
    reglas_esperadas = [
        "Read(./TPE/src/test/**)",
        "Read(./frontend/src/**/*.test.*)",
        "Read(./frontend/src/**/__tests__/**)",
        "Read(./datos/**)",
        "Read(./**/*.csv)",
        "Read(./**/*.xlsx)",
    ]
    for regla in reglas_esperadas:
        assert regla in resultado.stdout

    # Las reglas deben llegar también al --disallowedTools real del comando,
    # junto a Bash/Edit/Write (sin quitarlas).
    disallowed_line_idx = resultado.stdout.splitlines().index("--disallowedTools") + 1
    disallowed_value = resultado.stdout.splitlines()[disallowed_line_idx]
    assert disallowed_value.startswith("Bash,Edit,Write,")
    for regla in reglas_esperadas:
        assert regla in disallowed_value


def test_caso_valido_genera_veredictos_y_registro(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 5,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
            "comentario": "El campo password se persiste sin hash.",
        }
    ]
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text(json.dumps(veredictos), encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    veredictos_dir = mini_repo / "datos" / "registro" / "veredictos"
    archivos = list(veredictos_dir.glob("*.json"))
    assert len(archivos) == 1
    contenido = json.loads(archivos[0].read_text(encoding="utf-8"))
    assert contenido == veredictos

    validacion = json.loads((mini_repo / "datos" / "validacion.json").read_text(encoding="utf-8"))
    assert validacion["invalidos"] == 0
    assert validacion["validos"] >= 1

    evidencias_dir = mini_repo / "datos" / "registro" / "evidencias"
    evidencias = json.loads(next(evidencias_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert evidencias[0]["verificable"] is True

    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 2  # encabezado + una fila
    encabezado = lineas[0].split(",")
    assert encabezado[:3] == ["run_id", "skill", "modelo_solicitado"]
    assert encabezado[-2:] == ["formato_estricto", "reprocesado"]
    assert "auditor-iso25010-seguridad" in lineas[1]
    assert ",sonnet," in lineas[1]  # modelo_solicitado por defecto
    assert lineas[1].endswith(",true,false")  # result estricto, no reprocesado


def test_json_invalido_termina_con_codigo_distinto_de_cero(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text("esto no es JSON ni un arreglo", encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode != 0
    assert list((mini_repo / "datos" / "registro" / "veredictos").glob("*.json")) == []

    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    assert any(crudo_dir.glob("*.json"))  # la salida cruda se guarda igual
    assert any(crudo_dir.glob("*.parse-error.log"))

    # El script no reintenta: se registra una sola fila y se termina.
    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 2


def test_result_envuelto_en_markdown_se_acepta_y_queda_no_estricto(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 4,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
        }
    ]
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text("```json\n" + json.dumps(veredictos, indent=2) + "\n```", encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    veredictos_dir = mini_repo / "datos" / "registro" / "veredictos"
    contenido = json.loads(next(veredictos_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert contenido == veredictos  # la envoltura se quitó

    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert lineas[1].endswith(",false,false")  # no estricto, no reprocesado


def test_texto_extra_fuera_del_arreglo_sigue_siendo_invalido(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 4,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
        }
    ]
    # Texto antes del arreglo (no es una envoltura de bloque de código única):
    # debe seguir rechazándose, no solo la variante sin markdown.
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text(
        "Aquí está el resultado:\n" + json.dumps(veredictos) + "\nEso es todo.",
        encoding="utf-8",
    )

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode != 0
    assert list((mini_repo / "datos" / "registro" / "veredictos").glob("*.json")) == []

    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert lineas[1].endswith(",false,false")  # no estricto (y tampoco se pudo parsear)


def test_evidencia_inexistente_queda_no_verificable(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 3,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/NoExiste.java:1",
        }
    ]
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text(json.dumps(veredictos), encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    evidencias_dir = mini_repo / "datos" / "registro" / "evidencias"
    evidencias = json.loads(next(evidencias_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert evidencias[0]["verificable"] is False
    assert "100.0%" in resultado.stdout


def test_linea_fuera_de_rango_queda_no_verificable(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 3,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:999",
        }
    ]
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text(json.dumps(veredictos), encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    evidencias_dir = mini_repo / "datos" / "registro" / "evidencias"
    evidencias = json.loads(next(evidencias_dir.glob("*.json")).read_text(encoding="utf-8"))
    assert evidencias[0]["verificable"] is False


def test_la_clave_nunca_aparece_en_ningun_archivo_generado(mini_repo):
    lista = mini_repo / "items.json"
    _escribir_lista(lista, ["CONF-Z2-1"])

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 5,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
        }
    ]
    result_file = mini_repo / "resultado_fake.json"
    result_file.write_text(json.dumps(veredictos), encoding="utf-8")

    env = _env_con_claude_falso(fake_result_file=result_file)
    resultado = _correr_orquestar(mini_repo, ["--lista", str(lista)], env, entrada=f"{CLAVE_FALSA}\n")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert CLAVE_FALSA not in resultado.stdout
    assert CLAVE_FALSA not in resultado.stderr

    for archivo in _archivos_generados(mini_repo):
        contenido = archivo.read_bytes()
        assert CLAVE_FALSA.encode("utf-8") not in contenido, f"la clave apareció en {archivo}"


def test_reprocesar_sin_crudo_falla_con_mensaje_claro(mini_repo, tmp_path):
    env = _env_sin_claude(tmp_path)

    resultado = _correr_orquestar(mini_repo, ["--reprocesar", "NO-EXISTE"], env, entrada="")

    assert resultado.returncode != 0
    assert "NO-EXISTE" in resultado.stderr
    assert "no hay ningún crudo guardado" in resultado.stderr.lower() or "no existe" in resultado.stderr.lower()


def test_reprocesar_no_pide_clave_ni_invoca_claude(mini_repo, tmp_path):
    run_id = "RUN-ENVUELTO"
    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    crudo_dir.mkdir(parents=True)

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "no_cumple",
            "severidad": 5,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
        }
    ]
    _escribir_crudo(
        crudo_dir / f"{run_id}.json",
        result_text="```json\n" + json.dumps(veredictos, indent=2) + "\n```",
    )

    env = _env_sin_claude(tmp_path)
    # entrada="" (no CLAVE_FALSA ni nada): si el script intentara leer la
    # clave con read -rs, recibiría EOF inmediato en vez de bloquearse.
    resultado = _correr_orquestar(mini_repo, ["--reprocesar", run_id], env, entrada="")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert resultado.returncode != 99  # 99 = se invocó el claude veneno

    veredictos_dir = mini_repo / "datos" / "registro" / "veredictos"
    contenido = json.loads((veredictos_dir / f"{run_id}.json").read_text(encoding="utf-8"))
    assert contenido == veredictos

    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 2
    assert lineas[1].startswith(f"{run_id},")
    assert lineas[1].endswith(",false,true")  # envuelto (no estricto), reprocesado=true


def test_reprocesar_dos_veces_no_duplica_filas(mini_repo, tmp_path):
    run_id = "RUN-DOBLE"
    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    crudo_dir.mkdir(parents=True)

    veredictos = [
        {
            "id_item": "CONF-Z2-1",
            "norma": "ISO25010",
            "clausula": "confidencialidad",
            "resultado": "cumple",
            "severidad": 1,
            "evidencia_ref": "TPE/src/main/java/com/software/TPE/model/User.java:4",
        }
    ]
    _escribir_crudo(crudo_dir / f"{run_id}.json", result_text=json.dumps(veredictos))

    env = _env_sin_claude(tmp_path)

    primera = _correr_orquestar(mini_repo, ["--reprocesar", run_id], env, entrada="")
    assert primera.returncode == 0, primera.stdout + primera.stderr

    csv_path = mini_repo / "datos" / "registro" / "ejecuciones_agente.csv"
    assert len(csv_path.read_text(encoding="utf-8").splitlines()) == 2

    segunda = _correr_orquestar(mini_repo, ["--reprocesar", run_id], env, entrada="")
    assert segunda.returncode == 0, segunda.stdout + segunda.stderr

    lineas = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 2  # sigue siendo encabezado + una sola fila, no dos
    filas_de_este_run = [l for l in lineas if l.startswith(f"{run_id},")]
    assert len(filas_de_este_run) == 1
