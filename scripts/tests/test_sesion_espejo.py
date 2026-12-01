"""Pruebas unitarias de scripts/sesion_espejo.py preparar-ronda: en
particular, del defecto de la plantilla de reexamen (rama feat/espejo-iterativo,
PR #6) donde A y B recibían el mismo prompt en las rondas 2/3 -con una nota
que presentaba el veredicto de A como si fuera el del propio B- y de su
corrección (ver "Historial de defectos del orquestador" en scripts/README.md).
"""
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO_ROOT / "scripts" / "sesion_espejo.py"


def _escribir_json(path: Path, datos):
    path.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


def _preparar_ronda(tmp_path, ronda, rol, items_csv="ITEM-1"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    lista_original = tmp_path / "lista.json"
    _escribir_json(lista_original, [
        {"id_item": "ITEM-1", "enunciado": "¿ITEM-1?", "clausula": "confidencialidad"},
    ])

    estado = tmp_path / "estado.json"
    _escribir_json(estado, {
        "veredictos_a": {
            "ITEM-1": {"id_item": "ITEM-1", "resultado": "no_cumple", "severidad": 4, "evidencia_ref": "A.java:1"},
        },
        "veredictos_b": {
            "ITEM-1": {"id_item": "ITEM-1", "resultado": "cumple", "severidad": 1, "evidencia_ref": "B.java:2"},
        },
        "ronda_consenso": {},
    })

    salida = tmp_path / f"salida_{rol}.json"
    resultado = subprocess.run(
        [sys.executable, str(SCRIPT), "preparar-ronda", str(lista_original), str(estado),
         str(ronda), rol, items_csv, str(salida)],
        capture_output=True, text=True, timeout=15,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return json.loads(salida.read_text(encoding="utf-8"))


def test_a_y_b_reciben_prompts_distintos_con_su_propio_veredicto(tmp_path):
    # (a) Los prompts de A y B para el mismo ítem difieren, y cada uno
    # contiene su propio veredicto anterior como "tu veredicto" y el del
    # otro como "el otro revisor".
    salida_a = _preparar_ronda(tmp_path / "a", 2, "A")
    salida_b = _preparar_ronda(tmp_path / "b", 2, "B")

    enunciado_a = salida_a[0]["enunciado"]
    enunciado_b = salida_b[0]["enunciado"]

    assert enunciado_a != enunciado_b

    # A: su propio veredicto (no_cumple/4/A.java:1) es "tu veredicto
    # anterior"; el de B (cumple/1/B.java:2) es "el otro revisor".
    idx_tu_a = enunciado_a.index("Tu veredicto anterior fue")
    idx_otro_a = enunciado_a.index("El otro revisor")
    assert "resultado=no_cumple, severidad=4, evidencia_ref=A.java:1" in enunciado_a[idx_tu_a:idx_otro_a]
    assert "resultado=cumple, severidad=1, evidencia_ref=B.java:2" in enunciado_a[idx_otro_a:]

    # B: al revés -su propio veredicto (cumple/1/B.java:2) es "tu
    # veredicto anterior"; el de A es "el otro revisor".
    idx_tu_b = enunciado_b.index("Tu veredicto anterior fue")
    idx_otro_b = enunciado_b.index("El otro revisor")
    assert "resultado=cumple, severidad=1, evidencia_ref=B.java:2" in enunciado_b[idx_tu_b:idx_otro_b]
    assert "resultado=no_cumple, severidad=4, evidencia_ref=A.java:1" in enunciado_b[idx_otro_b:]


def test_ningun_prompt_revela_el_rol(tmp_path):
    # (b) Ninguno de los dos prompts contiene la palabra "revisor A" ni
    # "revisor B": no debe revelarse a cada agente cuál es su rol.
    salida_a = _preparar_ronda(tmp_path / "a", 2, "A")
    salida_b = _preparar_ronda(tmp_path / "b", 2, "B")

    for enunciado in (salida_a[0]["enunciado"], salida_b[0]["enunciado"]):
        assert "revisor A" not in enunciado
        assert "revisor B" not in enunciado


def test_ronda1_es_identica_para_a_y_b(tmp_path):
    # En la ronda 1 no hay veredicto previo que agregar: el enunciado debe
    # ser el mismo para ambos roles (no hay nada que distinguir todavía).
    salida_a = _preparar_ronda(tmp_path / "a", 1, "A")
    salida_b = _preparar_ronda(tmp_path / "b", 1, "B")
    assert salida_a[0]["enunciado"] == salida_b[0]["enunciado"]


def test_termina_con_el_recordatorio_de_formato_unico(tmp_path):
    salida_a = _preparar_ronda(tmp_path, 2, "A")
    enunciado = salida_a[0]["enunciado"]
    assert enunciado.rstrip().endswith(
        "tu respuesta debe ser ÚNICAMENTE el arreglo JSON, sin ninguna frase antes ni después."
    )
