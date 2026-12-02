"""Pruebas de extremo a extremo de scripts/orquestar_espejo.sh con un
ejecutable `claude` falso (scripts/tests/fakes/claude, modo de cola
FAKE_CLAUDE_RESULT_QUEUE_DIR): no hacen ninguna llamada real a la API ni
usan IA.
"""
import hashlib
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
        "reanudar_espejo.sh",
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
    os.chmod(destino / "scripts" / "reanudar_espejo.sh", 0o755)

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


# --- --reanudar <sesion> ---
# Estos crudos se escriben directamente en disco (no a través del `claude`
# falso): simulan ejecuciones de una sesión anterior que ya quedaron
# guardadas, exactamente como las deja una ronda real interrumpida.

SESION_PREVIA = "20261201T000000_12345"


def _escribir_crudo_sesion(mini_repo, sesion, ronda, rol, result_texto, costo):
    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    crudo_dir.mkdir(parents=True, exist_ok=True)
    envoltorio = {
        "num_turns": 5,
        "total_cost_usd": costo,
        "duration_ms": 1000,
        "modelUsage": {"claude-sonnet-5": {}},
        "result": result_texto,
    }
    (crudo_dir / f"{sesion}_ronda{ronda}_{rol}.json").write_text(
        json.dumps(envoltorio), encoding="utf-8"
    )


def _env_sin_claude(tmp_path):
    """El PATH normal (con bash, python3, etc.), pero sin el directorio del
    `claude` falso: estos escenarios no deben necesitar lanzar ninguna
    ejecución nueva, así que ni siquiera hace falta un `claude` disponible."""
    env = os.environ.copy()
    env.pop("FAKE_CLAUDE_RESULT_QUEUE_DIR", None)
    env.pop("FAKE_CLAUDE_RESULT_FILE", None)
    return env


def test_reanudar_tras_fallo_de_extraccion(mini_repo):
    # La ronda 1 ya corrió: A devolvió el arreglo estricto, pero B antepuso
    # una frase antes del bloque ```json (el fallo real que motivó esta
    # funcionalidad) y, con el extractor de esa época, no se pudo
    # interpretar. Ambos coinciden en el resultado real.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(
        mini_repo, SESION_PREVIA, 1, "B",
        "Confirmado, con esta evidencia adicional:\n\n```json\n" + json.dumps(_veredicto("no_cumple", 4)) + "\n```",
        0.1,
    )

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), "--reanudar", SESION_PREVIA],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=30,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    # El crudo de B ahora sí se pudo extraer con el extractor actual.
    veredicto_b = json.loads(
        (mini_repo / "datos" / "registro" / "veredictos" / f"{SESION_PREVIA}_ronda1_B.json").read_text(encoding="utf-8")
    )
    assert veredicto_b == _veredicto("no_cumple", 4)
    assert (mini_repo / "datos" / "registro" / "crudo" / f"{SESION_PREVIA}_ronda1_B.parse-error.log").read_text(
        encoding="utf-8"
    ) == ""

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "coincide"
    assert consolidado[0]["ronda_consenso"] == 1


def test_reanudar_sin_necesidad_de_api_no_pide_clave(mini_repo):
    # Mismo escenario que arriba: como converge en la ronda 1 ya
    # reconstruida, no hace falta lanzar ninguna ejecución nueva. No se le
    # da ninguna entrada por stdin (si el script intentara `read -rs` la
    # clave, se quedaría esperando y el subprocess fallaría por timeout).
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(
        mini_repo, SESION_PREVIA, 1, "B",
        "Confirmado, con esta evidencia adicional:\n\n```json\n" + json.dumps(_veredicto("no_cumple", 4)) + "\n```",
        0.1,
    )

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), "--reanudar", SESION_PREVIA],
        cwd=mini_repo, env=env, input=None, capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Clave de API" not in resultado.stdout + resultado.stderr


def test_reanudar_dry_run_continua_con_la_ronda_siguiente_sin_pedir_clave(mini_repo):
    # La ronda 1 ya corrió y discrepa: con --dry-run debe mostrar que
    # reconstruyó la ronda 1, que el ítem sigue sin coincidir y qué
    # ejecución de la ronda 2 lanzaría, sin pedir clave ni llamar a nada.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 0.1)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), "--reanudar", SESION_PREVIA, "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "no se pide clave ni se llama a la API" in resultado.stdout
    assert "Rondas reconstruidas sin llamar a la API (a partir de los crudos ya guardados): 1..1" in resultado.stdout
    assert "Ítems que siguen sin coincidir: CONF-Z1-1" in resultado.stdout
    assert "Ronda 2: se lanzarían dos ejecuciones nuevas" in resultado.stdout
    # El --dry-run no finaliza la sesión.
    espejo_dir = mini_repo / "datos" / "registro" / "espejo" / SESION_PREVIA
    assert not (espejo_dir / "consolidado.json").exists()


def test_reanudar_tope_de_costo_con_acumulado_previo(mini_repo):
    # La ronda 1 ya gastó, entre A y B, más que el tope acumulado permitido
    # (aunque cada ejecución, por separado, respetó su propio tope): no debe
    # lanzarse ninguna ejecución nueva, y el ítem pendiente debe quedar
    # sin_consenso con motivo tope_costo, no sin_acuerdo_tras_rondas.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 1.0)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 1.0)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--reanudar", SESION_PREVIA, "--tope-total-usd", "1.5"],
        cwd=mini_repo, env=env, input=None, capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Clave de API" not in resultado.stdout + resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "sin_consenso"
    assert consolidado[0]["motivo_sin_consenso"] == "tope_costo"

    sesiones_csv = (mini_repo / "datos" / "registro" / "espejo_sesiones.csv").read_text(encoding="utf-8")
    assert sesiones_csv.splitlines()[1].split(",")[-1] == "2.0"  # costo_total_usd: solo lo ya gastado


def test_reanudar_desde_ronda_descarta_sin_borrar_y_cuenta_el_costo(mini_repo):
    # (c) --desde-ronda 2: la ronda 1 converge sola (A y B ya coincidían),
    # pero existe además una ronda 2 "antigua" (armada con la plantilla
    # vieja del defecto, donde A y B recibían el mismo prompt) que no debe
    # usarse para la comparación ni la consolidación. Su costo sí debe
    # contarse, y los crudos no deben borrarse (quedan en descartados/).
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "A", json.dumps(_veredicto("no_cumple", 4)), 0.3)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "B", json.dumps(_veredicto("no_cumple", 4)), 0.3)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--reanudar", SESION_PREVIA, "--desde-ronda", "2", "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "no se pide clave ni se llama a la API" in resultado.stdout
    assert "Rondas reconstruidas sin llamar a la API (a partir de los crudos ya guardados): 1..1" in resultado.stdout
    assert "Crudos descartados por --desde-ronda 2" in resultado.stdout
    assert f"{SESION_PREVIA}_ronda2_A" in resultado.stdout
    assert f"{SESION_PREVIA}_ronda2_B" in resultado.stdout
    # El ítem seguía sin coincidir al cierre de la ronda 1 (no_cumple vs
    # cumple): se reevaluaría de nuevo en la ronda 2, esta vez con el
    # prompt corregido.
    assert "Ítems que siguen sin coincidir: CONF-Z1-1" in resultado.stdout
    assert "Ronda 2: se lanzarían dos ejecuciones nuevas" in resultado.stdout
    assert "Prompt de A (ronda 2)" in resultado.stdout
    assert "Prompt de B (ronda 2)" in resultado.stdout
    # Costo: 0.1 + 0.1 (ronda 1, reconstruida) + 0.3 + 0.3 (ronda 2, descartada pero contada) = 0.8
    linea_costo = next(l for l in resultado.stdout.splitlines() if l.startswith("Costo ya gastado"))
    assert "0.8" in linea_costo

    # --dry-run no mueve ni escribe nada: la ronda 2 sigue en crudo/ (no se
    # creó datos/registro/crudo/descartados/), aunque el mensaje de arriba ya
    # haya anunciado qué se descartaría en una ejecución real.
    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    assert (crudo_dir / f"{SESION_PREVIA}_ronda2_A.json").exists()
    assert (crudo_dir / f"{SESION_PREVIA}_ronda2_B.json").exists()
    assert not (crudo_dir / "descartados").exists()

    # --dry-run no finaliza la sesión ni toca ronda2.json (el de la
    # comparación antigua, si lo hubiera, tampoco se usa).
    espejo_dir = mini_repo / "datos" / "registro" / "espejo" / SESION_PREVIA
    assert not (espejo_dir / "consolidado.json").exists()


def _escribir_crudo_descartado(mini_repo, sesion, ronda, rol, costo):
    """Simula un crudo que una reanudación anterior con --desde-ronda ya
    movió a datos/registro/crudo/descartados/ (no vive más en crudo/)."""
    descartados_dir = mini_repo / "datos" / "registro" / "crudo" / "descartados"
    descartados_dir.mkdir(parents=True, exist_ok=True)
    envoltorio = {
        "num_turns": 5, "total_cost_usd": costo, "duration_ms": 1000,
        "modelUsage": {"claude-sonnet-5": {}},
        "result": json.dumps(_veredicto("no_cumple", 4)),
    }
    run_id = f"{sesion}_ronda{ronda}_{rol}"
    (descartados_dir / f"{run_id}.json").write_text(json.dumps(envoltorio), encoding="utf-8")
    (descartados_dir / f"{run_id}.descartada").write_text("motivo de prueba", encoding="utf-8")


def test_costo_acumulado_cuenta_los_crudos_ya_descartados(mini_repo):
    # El costo acumulado de la sesión (--tope-total-usd, espejo_sesiones.csv
    # y, por extensión, M12 en calcular_metricas.py) debe sumar también los
    # crudos que ya están en crudo/descartados/ (p. ej. de un --desde-ronda
    # anterior), no solo los que siguen en crudo/. Sesión real de ejemplo:
    # ronda 1 (1.364) + ronda 2 descartada (0.405) = 1.77 USD.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.7)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("no_cumple", 4)), 0.664)
    _escribir_crudo_descartado(mini_repo, SESION_PREVIA, 2, "A", 0.2)
    _escribir_crudo_descartado(mini_repo, SESION_PREVIA, 2, "B", 0.205)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--reanudar", SESION_PREVIA, "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    linea_costo = next(l for l in resultado.stdout.splitlines() if l.startswith("Costo ya gastado"))
    assert "1.77" in linea_costo or "1.769" in linea_costo


def test_reanudar_dos_veces_no_cambia_el_costo_acumulado(mini_repo):
    # Reanudar la misma sesión dos veces seguidas (sin que nada nuevo se
    # ejecute: ronda 1 ya convergió) debe reportar siempre el mismo costo
    # acumulado, tanto si el crudo descartado de la ronda 2 sigue en
    # crudo/ como si una reanudación anterior ya lo movió a
    # crudo/descartados/.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "A", json.dumps(_veredicto("no_cumple", 4)), 0.3)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "B", json.dumps(_veredicto("no_cumple", 4)), 0.3)

    env = _env_sin_claude(mini_repo)

    def _costo_de(args):
        resultado = subprocess.run(
            ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), *args],
            cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
        )
        assert resultado.returncode == 0, resultado.stdout + resultado.stderr
        linea = next(l for l in resultado.stdout.splitlines() if l.startswith("Costo ya gastado"))
        return linea

    primera = _costo_de(["--reanudar", SESION_PREVIA, "--desde-ronda", "2", "--dry-run"])
    # Tras la primera reanudación (no --dry-run de verdad, pero con la misma
    # fase 1 determinista), la ronda 2 ya debería estar en descartados/ si
    # se ejecutara sin --dry-run; para simular ese estado directamente,
    # movemos los crudos a mano antes de la segunda llamada.
    crudo_dir = mini_repo / "datos" / "registro" / "crudo"
    descartados_dir = crudo_dir / "descartados"
    descartados_dir.mkdir(parents=True, exist_ok=True)
    for rol in ("A", "B"):
        origen = crudo_dir / f"{SESION_PREVIA}_ronda2_{rol}.json"
        if origen.exists():
            origen.rename(descartados_dir / f"{SESION_PREVIA}_ronda2_{rol}.json")

    segunda = _costo_de(["--reanudar", SESION_PREVIA, "--desde-ronda", "2", "--dry-run"])
    assert primera == segunda


def _hash_de_arbol(directorio):
    """sha256 de todo el contenido de <directorio> (rutas relativas +
    bytes de cada archivo): si --dry-run no debe tener ningún efecto sobre
    el disco, este hash tiene que ser idéntico antes y después."""
    if not directorio.exists():
        return "vacio"
    resumen = hashlib.sha256()
    for path in sorted(p for p in directorio.rglob("*") if p.is_file()):
        resumen.update(str(path.relative_to(directorio)).encode("utf-8"))
        resumen.update(path.read_bytes())
    return resumen.hexdigest()


def test_dry_run_reanudar_no_modifica_nada_en_disco(mini_repo):
    # (defecto 2) --dry-run debe limitarse a calcular e imprimir: el hash de
    # todo datos/registro antes y después tiene que ser idéntico, tanto si
    # la ronda siguiente requeriría lanzar ejecuciones nuevas (ronda 1
    # discrepa) como si la sesión ya podría cerrarse.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 0.1)

    registro_dir = mini_repo / "datos" / "registro"
    hash_antes = _hash_de_arbol(registro_dir)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), "--reanudar", SESION_PREVIA, "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Ronda 2: se lanzarían dos ejecuciones nuevas" in resultado.stdout
    assert _hash_de_arbol(registro_dir) == hash_antes


def test_dry_run_reanudar_desde_ronda_no_modifica_nada_en_disco(mini_repo):
    # Mismo chequeo que arriba, pero con --desde-ronda: tampoco debe mover
    # los crudos de la ronda descartada a crudo/descartados/ ni escribir los
    # .descartada, ni reescribir ronda1.json, ni ningún veredicto.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "A", json.dumps(_veredicto("no_cumple", 4)), 0.3)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 2, "B", json.dumps(_veredicto("no_cumple", 4)), 0.3)

    registro_dir = mini_repo / "datos" / "registro"
    hash_antes = _hash_de_arbol(registro_dir)

    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--reanudar", SESION_PREVIA, "--desde-ronda", "2", "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Crudos descartados por --desde-ronda 2" in resultado.stdout
    assert _hash_de_arbol(registro_dir) == hash_antes


def test_reanudar_desde_ronda_requiere_reanudar(mini_repo):
    env = _env_sin_claude(mini_repo)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"),
         "--lista", str(mini_repo / "datos" / "listas" / "mini.json"),
         "--desde-ronda", "2", "--dry-run"],
        cwd=mini_repo, env=env, input="", capture_output=True, text=True, timeout=15,
    )
    assert resultado.returncode == 2
    assert "--desde-ronda solo es válido junto con --reanudar" in resultado.stderr


def test_reanudar_lanza_la_ronda_que_falta_y_la_clave_nunca_aparece(mini_repo):
    # La ronda 1 discrepa (y el costo acumulado todavía deja margen): debe
    # continuar lanzando la ronda 2 con el `claude` falso, pidiendo la
    # clave una sola vez, y esa clave no debe aparecer en ningún archivo
    # generado.
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "A", json.dumps(_veredicto("no_cumple", 4)), 0.1)
    _escribir_crudo_sesion(mini_repo, SESION_PREVIA, 1, "B", json.dumps(_veredicto("cumple", 1)), 0.1)

    cola_dir = _escribir_cola(mini_repo, [
        ("no_cumple", 4, 0.1),  # ronda2 A
        ("no_cumple", 5, 0.1),  # ronda2 B (converge, |4-5|<=1)
    ])
    env = _env(cola_dir)
    resultado = subprocess.run(
        ["bash", str(mini_repo / "scripts" / "orquestar_espejo.sh"), "--reanudar", SESION_PREVIA],
        cwd=mini_repo, env=env, input=f"{CLAVE_FALSA}\n", capture_output=True, text=True, timeout=30,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

    consolidado = _consolidado(mini_repo)
    assert consolidado[0]["estado"] == "coincide"
    assert consolidado[0]["ronda_consenso"] == 2

    assert CLAVE_FALSA not in resultado.stdout
    assert CLAVE_FALSA not in resultado.stderr
    for archivo in _archivos_generados(mini_repo):
        contenido = archivo.read_bytes()
        assert CLAVE_FALSA.encode("utf-8") not in contenido, f"la clave apareció en {archivo}"
