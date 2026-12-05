"""Lector mínimo de .xlsx con la biblioteca estándar (valores en caché y fórmulas).

Uso como módulo: leer_libro(ruta) -> {nombre_hoja: {"celdas": {(fila, col): (valor, formula)}, "dim": str}}
Uso como script: python -I xlsx_lector.py <archivo.xlsx> [filas_por_hoja]
"""
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def col_a_num(letras):
    n = 0
    for ch in letras:
        n = n * 26 + (ord(ch) - 64)
    return n


def num_a_col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _texto_si(si):
    return "".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t"))


def leer_libro(ruta):
    with zipfile.ZipFile(ruta) as z:
        nombres = set(z.namelist())
        compartidas = []
        if "xl/sharedStrings.xml" in nombres:
            raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
            compartidas = [_texto_si(si) for si in raiz.findall("m:si", NS)]
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        destino = {r.get("Id"): r.get("Target") for r in rels.findall("pr:Relationship", NS)}
        libro = {}
        for hoja in wb.find("m:sheets", NS).findall("m:sheet", NS):
            rid = hoja.get(f"{{{NS['r']}}}id")
            objetivo = destino[rid].lstrip("/")
            ruta_hoja = objetivo if objetivo.startswith("xl/") else "xl/" + objetivo
            raiz = ET.fromstring(z.read(ruta_hoja))
            dim = raiz.find("m:dimension", NS)
            celdas = {}
            for c in raiz.iter(f"{{{NS['m']}}}c"):
                ref = c.get("r")
                m = re.match(r"([A-Z]+)(\d+)", ref)
                fila, col = int(m.group(2)), col_a_num(m.group(1))
                t = c.get("t")
                v = c.find("m:v", NS)
                f = c.find("m:f", NS)
                valor = None
                if t == "s" and v is not None:
                    valor = compartidas[int(v.text)]
                elif t == "inlineStr":
                    is_ = c.find("m:is", NS)
                    valor = _texto_si(is_) if is_ is not None else ""
                elif v is not None:
                    valor = v.text
                    if t in (None, "n"):
                        try:
                            valor = float(valor)
                            if valor.is_integer():
                                valor = int(valor)
                        except (TypeError, ValueError):
                            pass
                formula = f.text if f is not None and f.text else None
                if valor is not None or formula:
                    celdas[(fila, col)] = (valor, formula)
            libro[hoja.get("name")] = {"celdas": celdas, "dim": dim.get("ref") if dim is not None else "?"}
        return libro


def filas(hoja):
    """Devuelve {fila: {col: valor}}."""
    out = {}
    for (f, c), (v, _) in hoja["celdas"].items():
        out.setdefault(f, {})[c] = v
    return out


def main():
    ruta = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    libro = leer_libro(ruta)
    for nombre, hoja in libro.items():
        celdas = hoja["celdas"]
        nform = sum(1 for _, f in celdas.values() if f)
        print(f"\n## Hoja «{nombre}» dim={hoja['dim']} celdas={len(celdas)} formulas={nform}")
        fs = filas(hoja)
        for f in sorted(fs)[:n]:
            fila = fs[f]
            partes = []
            for c in sorted(fila):
                txt = str(fila[c]).replace("\n", " ")
                if len(txt) > 60:
                    txt = txt[:57] + "..."
                partes.append(f"{num_a_col(c)}={txt}")
            print(f"  {f}: " + " | ".join(partes))


if __name__ == "__main__":
    main()
