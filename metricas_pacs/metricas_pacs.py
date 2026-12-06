"""Cálculo de las métricas PACS M1, M2, M3 y M7 (página 04, «Cuadro de Métricas de SQA» v0.6)
a partir de un libro de inspección (.xlsx). Solo biblioteca estándar. SCRUM-39.

Uso:
  python -I metricas_pacs.py <libro.xlsx>                       # informe de un libro
  python -I metricas_pacs.py <libro.xlsx> --json salida.json    # además, resultados en JSON
  python -I metricas_pacs.py <R1.xlsx> --comparar <R2.xlsx>     # tabla antes/después (Markdown)

Reglas (página 04):
  M1  Cumplimiento / IEEP = Sí / (Sí + No) × 100           (N/A fuera del denominador)
  M3  Cobertura           = (Sí + No) / total × 100
  M2  DH  = hallazgos / (Sí + No) × 100 ; ISP = Σ severidades / (Sí + No)
      (un hallazgo de varios artefactos cuenta en cada uno de ellos)
  M7  = «No» con hallazgo vinculado / total «No» × 100
  Un ítem con varios artefactos («Brief / ERS») cuenta en cada uno; lo que va entre
  paréntesis («DAS (vs. Brief / ERS)») no cuenta como artefacto.
  M4, M5 y M6 no salen del libro: M4 de la evidencia de CJ-12, M5 de Jira, M6 solo de R2.
"""
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.dont_write_bytecode = True  # sin __pycache__ en el repo: el .gitignore solo cubre scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent))
from xlsx_lector import leer_libro, filas  # noqa: E402

ARTEFACTOS = ("Brief", "ERS", "DAS")
RESPUESTAS = {"sí": "Sí", "si": "Sí", "no": "No", "n/a": "N/A", "na": "N/A"}
RE_HALLAZGO = re.compile(r"\bH-\d{2}\b")


def _norm(txt):
    return re.sub(r"\s+", " ", str(txt or "")).strip()


def artefactos_de(txt):
    """'Brief / ERS' -> {'Brief','ERS'}; 'DAS (vs. Brief / ERS)' -> {'DAS'};
    'Brief ↔ ERS ↔ DAS' -> los tres; 'ERS (diagramas…) ↔ DAS' -> {'ERS','DAS'}."""
    sin_parentesis = re.sub(r"\([^)]*\)", " ", str(txt or ""))
    return {a for a in ARTEFACTOS if re.search(rf"\b{a}\b", sin_parentesis)}


def _buscar_cabecera(fs, obligatorias):
    """Devuelve (fila_cabecera, {nombre_normalizado: col}) de la primera fila que contenga
    todas las cabeceras obligatorias (comparación sin mayúsculas ni tildes simples)."""
    def clave(t):
        return _norm(t).lower().replace("í", "i").replace("é", "e").replace("á", "a")
    for f in sorted(fs):
        mapa = {clave(v): c for c, v in fs[f].items() if v is not None}
        if all(any(k == o or k.startswith(o + " ") or k.startswith(o + "(") for k in mapa)
               for o in obligatorias):
            return f, mapa
    return None, None


def _col(mapa, fragmento):
    """Columna cuya cabecera es exactamente el fragmento; si no hay, la que empieza por él;
    si no, la que lo contiene."""
    for prueba in (lambda k: k == fragmento, lambda k: k.startswith(fragmento),
                   lambda k: fragmento in k):
        for k, c in mapa.items():
            if prueba(k):
                return c
    return None


def leer_items(libro):
    """Lee los ítems de todas las hojas que tengan cabeceras ID + Respuesta + Artefacto."""
    items, origen = [], []
    for nombre, hoja in libro.items():
        fs = filas(hoja)
        fc, mapa = _buscar_cabecera(fs, ("id", "respuesta", "artefacto"))
        if fc is None:
            continue
        c_id, c_resp, c_art = _col(mapa, "id"), _col(mapa, "respuesta"), _col(mapa, "artefacto")
        c_hall = _col(mapa, "hallazgo")
        c_evid = _col(mapa, "evidencia")
        n = 0
        for f in sorted(fs):
            if f <= fc:
                continue
            fila = fs[f]
            ident = _norm(fila.get(c_id))
            if not re.match(r"^[A-Z]{2}-\d{2}$", ident):
                continue
            resp_raw = _norm(fila.get(c_resp)).lower()
            items.append({
                "id": ident,
                "respuesta": RESPUESTAS.get(resp_raw, "" if not resp_raw else f"?{resp_raw}"),
                "artefactos": sorted(artefactos_de(fila.get(c_art))),
                "artefacto_txt": _norm(fila.get(c_art)),
                "hallazgos": RE_HALLAZGO.findall(str(fila.get(c_hall) or "")) if c_hall else [],
                "evidencia": _norm(fila.get(c_evid)) if c_evid else "",
                "hoja": nombre,
            })
            n += 1
        origen.append((nombre, n, c_hall is not None))
    return items, origen


def leer_hallazgos(libro):
    for nombre, hoja in libro.items():
        fs = filas(hoja)
        fc, mapa = _buscar_cabecera(fs, ("id", "severidad", "artefacto"))
        if fc is None:
            continue
        c_id, c_sev, c_art = _col(mapa, "id"), _col(mapa, "severidad"), _col(mapa, "artefacto")
        c_items = _col(mapa, "items") or _col(mapa, "detectan")
        out = []
        for f in sorted(fs):
            if f <= fc:
                continue
            fila = fs[f]
            ident = _norm(fila.get(c_id))
            if not re.match(r"^H-\d{2}$", ident):
                continue
            sev = fila.get(c_sev)
            if not isinstance(sev, int):
                raise ValueError(f"Severidad no entera en {ident} (hoja «{nombre}»): {sev!r}")
            out.append({
                "id": ident,
                "severidad": sev,
                "artefactos": sorted(artefactos_de(fila.get(c_art))),
                "items": re.findall(r"[A-Z]{2}-\d{2}", str(fila.get(c_items) or "")) if c_items else [],
            })
        return out, nombre
    return [], None


def _pct(num, den):
    if not den:
        return None
    return float(Decimal(num * 100) / Decimal(den))


def _r(x, dec):
    if x is None:
        return None
    q = Decimal(1).scaleb(-dec)
    return float(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))


def _conteo(items):
    c = {"Sí": 0, "No": 0, "N/A": 0, "vacías": 0, "otras": 0}
    for i in items:
        r = i["respuesta"]
        if r in c:
            c[r] += 1
        elif r == "":
            c["vacías"] += 1
        else:
            c["otras"] += 1
    c["total"] = len(items)
    c["aplicables"] = c["Sí"] + c["No"]
    return c


def calcular(ruta):
    libro = leer_libro(ruta)
    items, origen = leer_items(libro)
    hallazgos, hoja_h = leer_hallazgos(libro)

    ids = [i["id"] for i in items]
    duplicados = sorted({x for x in ids if ids.count(x) > 1})

    def bloque(sub_items, sub_hall):
        c = _conteo(sub_items)
        sev = sum(h["severidad"] for h in sub_hall)
        return {
            "conteo": c,
            "M1_cumplimiento_pct": _pct(c["Sí"], c["aplicables"]),
            "M3_cobertura_pct": _pct(c["aplicables"], c["total"]),
            "M2_hallazgos": len(sub_hall),
            "M2_suma_severidad": sev,
            "M2_DH": _pct(len(sub_hall), c["aplicables"]),
            "M2_ISP": (sev / c["aplicables"]) if c["aplicables"] else None,
            "M2_ids": [h["id"] for h in sub_hall],
        }

    res = {"libro": Path(ruta).name, "hojas_items": origen, "hoja_hallazgos": hoja_h,
           "ids_duplicados": duplicados,
           "global": bloque(items, hallazgos), "por_artefacto": {}}
    for a in ARTEFACTOS:
        res["por_artefacto"][a] = bloque([i for i in items if a in i["artefactos"]],
                                         [h for h in hallazgos if a in h["artefactos"]])

    # M7: «No» con hallazgo vinculado (columna «Hallazgo vinculado»)
    nos = [i for i in items if i["respuesta"] == "No"]
    nos_vinc = [i for i in nos if i["hallazgos"]]
    res["M7"] = {"no_vinculados": len(nos_vinc), "total_no": len(nos),
                 "pct": _pct(len(nos_vinc), len(nos)),
                 "no_sin_hallazgo": [i["id"] for i in nos if not i["hallazgos"]]}

    # Coherencia entre la columna «Hallazgo vinculado» y «Ítems que lo detectan»
    por_item = {i["id"]: set(i["hallazgos"]) for i in items}
    solo_lista, solo_informe = [], []
    for h in hallazgos:
        for it in h["items"]:
            if h["id"] not in por_item.get(it, set()):
                solo_informe.append(f"{h['id']}←{it}")
    detecta = {(h["id"], it) for h in hallazgos for it in h["items"]}
    for it, hs in por_item.items():
        for hid in hs:
            if (hid, it) not in detecta:
                solo_lista.append(f"{it}→{hid}")
    res["coherencia"] = {"en_informe_no_en_lista": solo_informe, "en_lista_no_en_informe": solo_lista,
                         "items_inexistentes_en_informe": sorted({it for h in hallazgos for it in h["items"]
                                                                  if it not in por_item})}
    # vínculos desde ítems Sí o N/A (no deberían tener hallazgo, en principio)
    res["coherencia"]["vinculos_desde_si_o_na"] = [f"{i['id']}({i['respuesta']})→{','.join(i['hallazgos'])}"
                                                   for i in items if i["hallazgos"] and i["respuesta"] != "No"]
    return res, items, libro


def _fmt(x, dec, suf=""):
    if x is None:
        return "—"
    return f"{_r(x, dec):.{dec}f}".replace(".", ",") + suf


def informe(res):
    g = res["global"]
    print(f"# {res['libro']}")
    print("Hojas con ítems:", res["hojas_items"], "| hoja de hallazgos:", res["hoja_hallazgos"])
    if not res["hojas_items"]:
        print("AVISO: ninguna hoja tiene las cabeceras ID, Respuesta y Artefacto.")
    if res["hoja_hallazgos"] is None:
        print("AVISO: no hay hoja de hallazgos (ID, Artefacto, Severidad): M2 queda en 0 hallazgos.")
    if res["ids_duplicados"]:
        print("AVISO: IDs duplicados:", res["ids_duplicados"])
    c = g["conteo"]
    if c["vacías"] or c["otras"]:
        print(f"AVISO: {c['vacías']} respuestas vacías y {c['otras']} no reconocidas "
              "(no cuentan como Sí, No ni N/A).")
    print("\n| Ámbito | Ítems | Sí | No | N/A | Vacías | M1 % | M3 % | Hallazgos | Σsev | DH | ISP |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for nombre, b in [("Global", g)] + list(res["por_artefacto"].items()):
        c = b["conteo"]
        print(f"| {nombre} | {c['total']} | {c['Sí']} | {c['No']} | {c['N/A']} | {c['vacías']} | "
              f"{_fmt(b['M1_cumplimiento_pct'], 1)} | {_fmt(b['M3_cobertura_pct'], 1)} | {b['M2_hallazgos']} | "
              f"{b['M2_suma_severidad']} | {_fmt(b['M2_DH'], 1)} | {_fmt(b['M2_ISP'], 2)} |")
    m7 = res["M7"]
    print(f"\nM7 = {m7['no_vinculados']}/{m7['total_no']} = {_fmt(m7['pct'], 1, ' %')}"
          f" | «No» sin hallazgo: {m7['no_sin_hallazgo']}")
    for a, b in res["por_artefacto"].items():
        print(f"  Hallazgos {a}: {b['M2_ids']}")
    print("\nCoherencia lista ↔ informe:")
    for k, v in res["coherencia"].items():
        print(f"  {k}: {len(v)} {v}")


def comparar(r1, r2):
    filas_t = []

    def add(metrica, ambito, a, b, dec, suf=""):
        if a is None or b is None:
            d = "—"
        else:
            delta = Decimal(str(_r(b, dec))) - Decimal(str(_r(a, dec)))
            d = ("+" if delta > 0 else "") + f"{delta:.{dec}f}".replace(".", ",")
        filas_t.append(f"| {metrica} | {ambito} | {_fmt(a, dec, suf)} | {_fmt(b, dec, suf)} | {d} |")

    for amb, b1, b2 in [("Global", r1["global"], r2["global"])] + [
            (a, r1["por_artefacto"][a], r2["por_artefacto"][a]) for a in ARTEFACTOS]:
        add("M1 Cumplimiento (IEEP)", amb, b1["M1_cumplimiento_pct"], b2["M1_cumplimiento_pct"], 1, " %")
        add("M3 Cobertura", amb, b1["M3_cobertura_pct"], b2["M3_cobertura_pct"], 1, " %")
        add("M2 DH", amb, b1["M2_DH"], b2["M2_DH"], 1)
        add("M2 ISP", amb, b1["M2_ISP"], b2["M2_ISP"], 2)
    add("M7 «No» con hallazgo", "Global", r1["M7"]["pct"], r2["M7"]["pct"], 1, " %")
    print(f"| Métrica | Ámbito | Antes ({r1['libro']}) | Después ({r2['libro']}) | Δ |")
    print("|---|---|---|---|---|")
    print("\n".join(filas_t))
    print("\nM4, M5 y M6 no salen del libro (M4: evidencia de CJ-12; M5: Jira; M6: solo con R2).")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    res, items, libro = calcular(argv[1])
    if "--comparar" in argv:
        res2, _, _ = calcular(argv[argv.index("--comparar") + 1])
        informe(res)
        print()
        informe(res2)
        print()
        comparar(res, res2)
    else:
        informe(res)
        cj12 = [i for i in items if i["id"] == "CJ-12"]
        if cj12:
            print(f"\nCJ-12 (fuente de M4, se lee a mano): {cj12[0]['respuesta']} | "
                  f"evidencia: {cj12[0]['evidencia'] or '—'}")
    if "--json" in argv:
        Path(argv[argv.index("--json") + 1]).write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
