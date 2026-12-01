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


def test_archivos_bajo_fuentes_se_excluyen(datos_dir):
    fuentes = datos_dir / "fuentes"
    fuentes.mkdir()
    (fuentes / "externo.json").write_text(json.dumps({"cualquier_cosa": True}), encoding="utf-8")

    assert ve.main() == 0

    resumen = json.loads((datos_dir / "validacion.json").read_text(encoding="utf-8"))
    assert resumen["total"] == 0
