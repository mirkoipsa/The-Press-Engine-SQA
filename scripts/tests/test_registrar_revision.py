"""Pruebas de scripts/registrar_revision.py (sin red, sin IA).

registrar_revision.py resuelve su "ROOT" a partir de su propia ubicación
(igual que el resto de scripts/*.py de este repo), no del directorio de
trabajo. Por eso cada prueba copia el script y esquemas/ a un directorio
temporal (como hace test_orquestar.py con mini_repo) en vez de invocar el
script real del repo: así nunca se escribe en datos/registro/revisiones.csv
del repositorio real.
"""
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _preparar(tmp_path):
    script = tmp_path / "scripts" / "registrar_revision.py"
    if not script.is_file():
        (tmp_path / "scripts").mkdir(exist_ok=True)
        shutil.copy(REPO_ROOT / "scripts" / "registrar_revision.py", script)
        shutil.copytree(REPO_ROOT / "esquemas", tmp_path / "esquemas")
    return script


def _correr(tmp_path, args, entrada=None):
    script = _preparar(tmp_path)
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=tmp_path,
        input=entrada,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_aprueba_sin_motivo(tmp_path):
    resultado = _correr(tmp_path, ["SAL-1", "aprueba"])
    assert resultado.returncode == 0, resultado.stderr
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    assert "SAL-1,aprueba," in csv


def test_rechaza_con_motivo_del_catalogo(tmp_path):
    resultado = _correr(tmp_path, ["SAL-2", "rechaza", "sin_evidencia"])
    assert resultado.returncode == 0, resultado.stderr
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    assert "SAL-2,rechaza,sin_evidencia" in csv


def test_rechaza_sin_motivo_falla(tmp_path):
    resultado = _correr(tmp_path, ["SAL-3", "rechaza"])
    assert resultado.returncode != 0
    assert not (tmp_path / "datos" / "registro" / "revisiones.csv").exists()


def test_rechaza_con_motivo_fuera_del_catalogo_falla(tmp_path):
    resultado = _correr(tmp_path, ["SAL-4", "rechaza", "no_existe"])
    assert resultado.returncode != 0
    assert "Motivo inválido" in resultado.stderr


def test_aprueba_con_revisor(tmp_path):
    resultado = _correr(tmp_path, ["SAL-7", "aprueba", "--revisor", "Mikel Muñoz"])
    assert resultado.returncode == 0, resultado.stderr
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    assert "SAL-7,aprueba,,Mikel Muñoz" in csv


def test_rechaza_con_motivo_y_revisor(tmp_path):
    resultado = _correr(tmp_path, ["SAL-8", "rechaza", "formato", "--revisor", "Mikel Muñoz"])
    assert resultado.returncode == 0, resultado.stderr
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    assert "SAL-8,rechaza,formato,Mikel Muñoz" in csv


def test_aprueba_sin_revisor_sigue_siendo_valido(tmp_path):
    resultado = _correr(tmp_path, ["SAL-9", "aprueba"])
    assert resultado.returncode == 0, resultado.stderr
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    assert "SAL-9,aprueba,," in csv


def test_revisor_sin_valor_falla(tmp_path):
    resultado = _correr(tmp_path, ["SAL-10", "aprueba", "--revisor"])
    assert resultado.returncode != 0
    assert "--revisor requiere un valor" in resultado.stderr


def test_no_duplica_filas_en_dos_llamadas(tmp_path):
    _correr(tmp_path, ["SAL-5", "aprueba"])
    _correr(tmp_path, ["SAL-6", "rechaza", "formato"])
    csv = (tmp_path / "datos" / "registro" / "revisiones.csv").read_text(encoding="utf-8")
    lineas = csv.splitlines()
    assert len(lineas) == 3  # encabezado + 2 filas
