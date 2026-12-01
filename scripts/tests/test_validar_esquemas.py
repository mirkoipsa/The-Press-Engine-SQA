"""Pruebas de scripts/validar_esquemas.py con datos de ejemplo mínimos (fixtures)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import validar_esquemas as ve


@pytest.fixture
def datos_dir(tmp_path, monkeypatch):
    d = tmp_path / "datos"
    d.mkdir()
    monkeypatch.setattr(ve, "DATOS_DIR", d)
    return d


def test_json_invalido_hace_fallar_el_validador(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    # Falta "severidad" (requerido) y "resultado" no es uno de los permitidos.
    (veredictos / "v1.json").write_text(
        json.dumps({"id_item": "CP-BE-01", "norma": "ISO25010", "clausula": "x", "resultado": "no_valido"}),
        encoding="utf-8",
    )

    assert ve.main() == 1

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 1
    assert resumen["validos"] == 0
    assert resumen["total"] == 1


def test_json_valido_pasa_la_validacion(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    (veredictos / "v1.json").write_text(
        json.dumps(
            {
                "id_item": "CP-BE-01",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "cumple",
                "severidad": 2,
                "evidencia_ref": "TPE/src/main/java/com/software/TPE/Foo.java:42",
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 0
    assert resumen["validos"] == 1
    assert resumen["porcentaje_valido"] == 100.0


def test_no_determinable_con_evidencia_pasa_la_validacion(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    (veredictos / "v1.json").write_text(
        json.dumps(
            {
                "id_item": "CONF-Z1-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_determinable",
                "severidad": 1,
                "evidencia_ref": "TPE/src/main/java/com/software/TPE/Foo.java:42",
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 0
    assert resumen["validos"] == 1


def test_no_determinable_sin_evidencia_falla_la_validacion(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    # no_determinable no exime de citar evidencia_ref (solo no_aplica lo hace).
    (veredictos / "v1.json").write_text(
        json.dumps(
            {
                "id_item": "CONF-Z1-1",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "no_determinable",
                "severidad": 1,
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 1

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 1


def test_parcial_con_evidencia_pasa_la_validacion(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    (veredictos / "v1.json").write_text(
        json.dumps(
            {
                "id_item": "CONF-Z2-4",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "parcial",
                "severidad": 3,
                "evidencia_ref": "TPE/src/main/java/com/software/TPE/Foo.java:10",
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 0
    assert resumen["validos"] == 1


def test_parcial_sin_evidencia_falla_la_validacion(datos_dir):
    veredictos = datos_dir / "veredictos"
    veredictos.mkdir()
    # parcial no exime de citar evidencia_ref (solo no_aplica lo hace).
    (veredictos / "v1.json").write_text(
        json.dumps(
            {
                "id_item": "CONF-Z2-4",
                "norma": "ISO25010",
                "clausula": "confidencialidad",
                "resultado": "parcial",
                "severidad": 3,
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 1

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 1


def test_motivo_de_revision_humana_se_valida_contra_catalogos(datos_dir):
    registro = datos_dir / "registro"
    registro.mkdir()
    (registro / "r1.json").write_text(
        json.dumps({"id_salida": "s1", "decision": "rechaza", "motivo": "no_existe_este_motivo"}),
        encoding="utf-8",
    )

    assert ve.main() == 1

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["invalidos"] == 1


def test_registro_veredictos_se_valida_como_veredicto(datos_dir):
    carpeta = datos_dir / "registro" / "veredictos"
    carpeta.mkdir(parents=True)
    (carpeta / "run1.json").write_text(
        json.dumps({"id_item": "CONF-Z1-1", "norma": "ISO25010", "clausula": "x", "resultado": "no_valido"}),
        encoding="utf-8",
    )

    assert ve.main() == 1

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 1
    assert resumen["invalidos"] == 1


def test_registro_veredictos_acepta_un_arreglo_en_un_solo_archivo(datos_dir):
    carpeta = datos_dir / "registro" / "veredictos"
    carpeta.mkdir(parents=True)
    (carpeta / "run1.json").write_text(
        json.dumps(
            [
                {
                    "id_item": "CONF-Z1-1",
                    "norma": "ISO25010",
                    "clausula": "confidencialidad",
                    "resultado": "no_determinable",
                    "severidad": 1,
                    "evidencia_ref": "TPE/src/main/java/com/software/TPE/Foo.java:1",
                },
                {
                    "id_item": "CONF-Z2-1",
                    "norma": "ISO25010",
                    "clausula": "confidencialidad",
                    "resultado": "no_cumple",
                    "severidad": 5,
                    "evidencia_ref": "TPE/src/main/java/com/software/TPE/Bar.java:2",
                },
            ]
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 2
    assert resumen["validos"] == 2


def test_registro_evidencias_se_valida_como_afirmacion_auditada(datos_dir):
    carpeta = datos_dir / "registro" / "evidencias"
    carpeta.mkdir(parents=True)
    (carpeta / "run1.json").write_text(
        json.dumps(
            {
                "texto": "CONF-Z1-1 cita TPE/.../Foo.java:42",
                "evidencia_ref": "TPE/src/main/java/com/software/TPE/Foo.java:42",
                "verificable": True,
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 1
    assert resumen["validos"] == 1


def test_registro_comparaciones_se_valida_como_comparacion(datos_dir):
    carpeta = datos_dir / "registro" / "comparaciones"
    carpeta.mkdir(parents=True)
    (carpeta / "run1.json").write_text(
        json.dumps(
            {
                "run_id": "run1",
                "referencia": "datos/referencia/inspeccion_confidencialidad.csv",
                "origen_referencia": "inspección de la fase 1: inspector declarado Claude (IA), decisión del equipo Aprobado",
                "total_items": 1,
                "concordancia_exacta": {"coincidencias": 1, "total": 1, "porcentaje": 100.0},
                "concordancia_binaria": {"coincidencias": 1, "total": 1, "porcentaje": 100.0},
                "diferencia_media_severidad": None,
                "items_con_problema_en_ambos": 0,
                "discrepancias": [],
            }
        ),
        encoding="utf-8",
    )

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 1
    assert resumen["validos"] == 1


def test_registro_crudo_se_excluye(datos_dir):
    carpeta = datos_dir / "registro" / "crudo"
    carpeta.mkdir(parents=True)
    (carpeta / "run1.json").write_text(json.dumps({"cualquier_cosa": True}), encoding="utf-8")

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 0


def test_archivos_bajo_listas_se_excluyen(datos_dir):
    # Regresión: datos/listas/ son ítems de entrada para una skill de
    # auditoría (arreglos de objetos sin "tipo"), no salidas con esquema
    # propio. Si esta exclusión se pierde, el validador generalizado de
    # "archivo = arreglo" los marca inválidos uno por uno ("no se pudo
    # determinar el tipo"), como pasó de verdad con
    # datos/listas/iso25010_confidencialidad.json.
    listas = datos_dir / "listas"
    listas.mkdir()
    items = [
        {"id_item": "CONF-Z1-1", "enunciado": "¿algo?", "clausula": "confidencialidad"},
        {"id_item": "CONF-Z2-1", "enunciado": "¿algo más?", "clausula": "confidencialidad"},
    ]
    (listas / "iso25010_confidencialidad.json").write_text(json.dumps(items), encoding="utf-8")

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 0
    assert resumen["invalidos"] == 0


def test_archivos_bajo_fuentes_se_excluyen(datos_dir):
    fuentes = datos_dir / "fuentes"
    fuentes.mkdir()
    (fuentes / "externo.json").write_text(json.dumps({"cualquier_cosa": True}), encoding="utf-8")

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 0
