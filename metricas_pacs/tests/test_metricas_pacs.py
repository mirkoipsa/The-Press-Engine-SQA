"""Pruebas de metricas_pacs/metricas_pacs.py con libros .xlsx sintéticos (no usan datos del equipo)."""
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import metricas_pacs as mp  # noqa: E402
from xlsx_lector import num_a_col  # noqa: E402


def _celda(ref, valor):
    if isinstance(valor, (int, float)):
        return f'<c r="{ref}"><v>{valor}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(valor))}</t></is></c>'


def _hoja_xml(filas):
    """filas: {numero_fila: [valores desde la columna A]} (None deja la celda vacía)."""
    cuerpo = []
    for n in sorted(filas):
        celdas = "".join(_celda(f"{num_a_col(i + 1)}{n}", v) for i, v in enumerate(filas[n]) if v is not None)
        cuerpo.append(f'<row r="{n}">{celdas}</row>')
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(cuerpo)}</sheetData></worksheet>')


def _libro(ruta, hojas):
    """hojas: [(nombre, {fila: [valores]})] -> escribe un .xlsx mínimo."""
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    sheets = "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
                     for i, (n, _) in enumerate(hojas, 1))
    rels = "".join(f'<Relationship Id="rId{i}" Type="{ns_r}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                   for i in range(1, len(hojas) + 1))
    overrides = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/'
                        'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                        for i in range(1, len(hojas) + 1))
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/'
                   'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   f'{overrides}</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{ns_r}/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   f'xmlns:r="{ns_r}"><sheets>{sheets}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'{rels}</Relationships>')
        for i, (_, filas) in enumerate(hojas, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _hoja_xml(filas))
    return ruta


CAB_LISTA = ["ID", "Tipo", "Dimensión", "Ítem", "Artefacto", "Justificación", "Origen",
             "Respuesta", "Evidencia", "Hallazgo vinculado"]
CAB_HALL = ["ID", "Artefacto", "Descripción del defecto", "Ítems de la lista que lo detectan",
            "Severidad (1–5)", "Acción correctiva", "ID de Jira", "Rol responsable de la corrección"]


def _lista(*items):
    """items: (id, artefacto, respuesta, hallazgo_vinculado)"""
    filas = {1: CAB_LISTA}
    for n, (ident, art, resp, hall) in enumerate(items, 2):
        filas[n] = [ident, "t", "d", "¿?", art, "j", "o", resp, f"evidencia de {ident}", hall]
    return filas


def _hallazgos(*hs):
    """hs: (id, artefacto, items, severidad)"""
    filas = {1: CAB_HALL}
    for n, (ident, art, its, sev) in enumerate(hs, 2):
        filas[n] = [ident, art, "desc", its, sev, "acc", "SCRUM-0", "rol"]
    filas[len(hs) + 3] = ["Escala:", "1 cosmético · 5 crítico"]  # nota al pie, como en el libro real
    return filas


ITEMS_BASE = (
    ("HU-01", "Brief / ERS", "Sí", "—"),
    ("HU-02", "ERS", "No", "H-01"),
    ("HU-03", "DAS (vs. Brief / ERS)", "No", "H-02"),
    ("HU-04", "Brief", "N/A", "—"),
    ("HU-05", "ERS / DAS", "No", "Justificación (sin hallazgo; observación de severidad 2)"),
)
HALL_BASE = (
    ("H-01", "ERS", "HU-02", 4),
    ("H-02", "Brief ↔ DAS", "HU-03", 3),
)


@pytest.fixture
def libro_base(tmp_path):
    return _libro(tmp_path / "r1.xlsx", [("Lista de Chequeo Refinada", _lista(*ITEMS_BASE)),
                                         ("Informe de Hallazgos", _hallazgos(*HALL_BASE))])


@pytest.mark.parametrize("texto, esperado", [
    ("Brief / ERS", {"Brief", "ERS"}),
    ("ERS / Brief", {"Brief", "ERS"}),
    ("Brief / ERS / DAS", {"Brief", "ERS", "DAS"}),
    ("DAS (vs. Brief / ERS)", {"DAS"}),
    ("Brief ↔ ERS ↔ DAS", {"Brief", "ERS", "DAS"}),
    ("ERS (diagramas de actividades) ↔ DAS", {"ERS", "DAS"}),
    ("ERS (historias y diagramas de actividades)", {"ERS"}),
    ("", set()),
    (None, set()),
])
def test_artefactos_de(texto, esperado):
    assert mp.artefactos_de(texto) == esperado


def test_metricas_globales(libro_base):
    res, _, _ = mp.calcular(libro_base)
    g = res["global"]
    assert g["conteo"] == {"Sí": 1, "No": 3, "N/A": 1, "vacías": 0, "otras": 0, "total": 5, "aplicables": 4}
    assert g["M1_cumplimiento_pct"] == pytest.approx(25.0)
    assert g["M3_cobertura_pct"] == pytest.approx(80.0)
    assert (g["M2_hallazgos"], g["M2_suma_severidad"]) == (2, 7)
    assert g["M2_DH"] == pytest.approx(50.0)
    assert g["M2_ISP"] == pytest.approx(1.75)


def test_metricas_por_artefacto(libro_base):
    res, _, _ = mp.calcular(libro_base)
    pa = res["por_artefacto"]
    # Brief: HU-01 (Sí) y HU-04 (N/A); hallazgo H-02
    assert pa["Brief"]["conteo"]["total"] == 2
    assert pa["Brief"]["M1_cumplimiento_pct"] == pytest.approx(100.0)
    assert pa["Brief"]["M3_cobertura_pct"] == pytest.approx(50.0)
    assert pa["Brief"]["M2_ids"] == ["H-02"]
    assert pa["Brief"]["M2_ISP"] == pytest.approx(3.0)
    # ERS: HU-01, HU-02, HU-05 (HU-03 «DAS (vs. Brief / ERS)» no cuenta); hallazgo H-01
    assert pa["ERS"]["conteo"]["total"] == 3
    assert pa["ERS"]["M1_cumplimiento_pct"] == pytest.approx(100 / 3)
    assert pa["ERS"]["M2_ids"] == ["H-01"]
    assert pa["ERS"]["M2_ISP"] == pytest.approx(4 / 3)
    # DAS: HU-03, HU-05; hallazgo H-02
    assert pa["DAS"]["conteo"]["total"] == 2
    assert pa["DAS"]["M1_cumplimiento_pct"] == pytest.approx(0.0)
    assert pa["DAS"]["M2_DH"] == pytest.approx(50.0)


def test_m7_y_coherencia(libro_base):
    res, _, _ = mp.calcular(libro_base)
    assert res["M7"]["no_vinculados"] == 2
    assert res["M7"]["total_no"] == 3
    assert res["M7"]["no_sin_hallazgo"] == ["HU-05"]
    assert all(v == [] for v in res["coherencia"].values())


def test_detecta_incoherencias(tmp_path):
    items = ITEMS_BASE[:3] + (("HU-04", "Brief", "N/A", "H-01"),) + ITEMS_BASE[4:]
    hall = (("H-01", "ERS", "HU-02, HU-05", 4), ("H-02", "Brief ↔ DAS", "HU-03, XX-99", 3))
    ruta = _libro(tmp_path / "x.xlsx", [("Lista", _lista(*items)), ("Hallazgos", _hallazgos(*hall))])
    co = mp.calcular(ruta)[0]["coherencia"]
    assert "H-01←HU-05" in co["en_informe_no_en_lista"]
    assert co["en_lista_no_en_informe"] == ["HU-04→H-01"]
    assert co["items_inexistentes_en_informe"] == ["XX-99"]
    assert co["vinculos_desde_si_o_na"] == ["HU-04(N/A)→H-01"]


def test_plantilla_vacia_con_cabecera_en_fila_6(tmp_path):
    """Formato de «Listas_de_Chequeo_Vacias»: varias hojas, cabecera en la fila 6, sin hallazgos."""
    cab = ["ID", "Dimensión", "Pregunta", "Artefacto", "Justificación", "Origen", "Respuesta", "Evidencia"]
    h1 = {1: ["Título"], 6: cab, 7: ["HU-01", "d", "p", "Brief / ERS", "j", "o", None, None],
          8: ["HU-02", "d", "p", "ERS", "j", "o", "No", None]}
    h2 = {6: cab, 7: ["AR-01", "d", "p", "DAS", "j", "o", "si", None]}
    ruta = _libro(tmp_path / "vacia.xlsx", [("1. Historias", h1), ("4. Arquitectura", h2)])
    res, items, _ = mp.calcular(ruta)
    assert [i["id"] for i in items] == ["HU-01", "HU-02", "AR-01"]
    assert res["hoja_hallazgos"] is None
    c = res["global"]["conteo"]
    assert (c["Sí"], c["No"], c["vacías"], c["total"]) == (1, 1, 1, 3)
    assert res["global"]["M3_cobertura_pct"] == pytest.approx(200 / 3)
    assert res["global"]["M2_hallazgos"] == 0


def test_severidad_no_entera_falla(tmp_path):
    ruta = _libro(tmp_path / "s.xlsx", [("Lista", _lista(*ITEMS_BASE)),
                                        ("Hallazgos", _hallazgos(("H-01", "ERS", "HU-02", "alta")))])
    with pytest.raises(ValueError, match="H-01"):
        mp.calcular(ruta)


@pytest.mark.parametrize("valor, dec, esperado", [
    (100 * 12 / 70, 1, "17,1"),
    (40 / 70, 2, "0,57"),
    (0.125, 2, "0,13"),   # redondeo «mitad hacia arriba», no al par
    (None, 1, "—"),
])
def test_formato(valor, dec, esperado):
    assert mp._fmt(valor, dec) == esperado


def test_comparar_mismo_libro_da_delta_cero(libro_base, capsys):
    res, _, _ = mp.calcular(libro_base)
    mp.comparar(res, res)
    filas = [f for f in capsys.readouterr().out.splitlines()
             if f.startswith("| M") and not f.startswith("| Métrica")]
    assert len(filas) == 17
    assert all(f.rstrip(" |").split("|")[-1].strip() in ("0,0", "0,00") for f in filas)


def test_comparar_refleja_cambios(libro_base, tmp_path, capsys):
    items = (("HU-01", "Brief / ERS", "Sí", "—"), ("HU-02", "ERS", "Sí", "—")) + ITEMS_BASE[2:]
    r2 = _libro(tmp_path / "r2.xlsx", [("Lista de Chequeo Refinada", _lista(*items)),
                                       ("Informe de Hallazgos", _hallazgos(HALL_BASE[1]))])
    mp.comparar(mp.calcular(libro_base)[0], mp.calcular(r2)[0])
    salida = capsys.readouterr().out
    assert "| M1 Cumplimiento (IEEP) | Global | 25,0 % | 50,0 % | +25,0 |" in salida
    assert "| M2 DH | Global | 50,0 | 25,0 | -25,0 |" in salida
    assert "| M7 «No» con hallazgo | Global | 66,7 % | 50,0 % | -16,7 |" in salida


def test_main_sin_argumentos_muestra_uso(capsys):
    assert mp.main(["metricas_pacs.py"]) == 2
    assert "Uso:" in capsys.readouterr().out
