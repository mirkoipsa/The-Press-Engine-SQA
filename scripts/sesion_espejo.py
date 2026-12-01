#!/usr/bin/env python3
"""Ayudante interno de scripts/orquestar_espejo.sh: maneja, de forma
determinista y sin red ni modelo, la bitácora de una sesión de revisión
espejo iterativa entre rondas, y arma el consolidado final.

No invoca a `claude` ni a ninguna API. Tres subcomandos:

  preparar-ronda <lista_original.json> <estado.json> <ronda> <rol> <items_csv> <salida_lista.json>
      Arma la lista de ítems a auditar en esta ronda (mismo formato que
      datos/listas/*.json: arreglo de {id_item, enunciado, clausula}) PARA
      EL ROL DADO (A o B; interno del script, nunca se revela al agente).
      En la ronda 1, los ítems salen tal cual de <lista_original.json> y el
      resultado es idéntico para A y para B (no hay veredicto previo que
      agregar). En rondas 2 y 3, a cada enunciado se le agrega -con una
      plantilla fija, sin LLM- el veredicto anterior DEL PROPIO <rol> como
      "tu veredicto anterior" y el del otro rol como "el otro revisor"
      (resultado, severidad y evidencia_ref de <estado.json>), y se le pide
      reexaminar el código y emitir un veredicto final con evidencia propia
      (puede mantener el suyo). El prompt resultante para A y para B es
      distinto -cada uno ve su propio veredicto como "tu veredicto"- y no
      contiene ninguna mención a "revisor A" ni "revisor B": hay que llamar
      a este subcomando una vez por rol para armar las dos listas de la
      ronda.

  registrar-ronda <estado.json> <ronda> <veredictos_a.json> <veredictos_b.json> <ronda_diff.json>
      Actualiza <estado.json> (lo crea si no existe) con los veredictos de
      A y B de esta ronda (por id_item, se sobrescribe el de la ronda
      anterior si el ítem se reevaluó) y marca en qué ronda coincidió cada
      ítem que haya coincidido según <ronda_diff.json> (salida de
      scripts/comparar_espejo.py para esta ronda).

  costo-sesion <crudo_dir> <sesion>
      Imprime a stdout, en texto plano, la suma de total_cost_usd de todos
      los crudos <crudo_dir>/<sesion>_ronda<N>_<A|B>.json de la sesión,
      buscando tanto en <crudo_dir> como en <crudo_dir>/descartados/: un
      crudo descartado por --desde-ronda (ver orquestar_espejo.sh) ya costó
      dinero real y debe seguir contando para --tope-total-usd, para
      espejo_sesiones.csv y, por lo tanto, para M12 en calcular_metricas.py
      (que solo suma la columna costo_total_usd de ese CSV).

  finalizar <estado.json> <lista_original.json> <sesion> <rondas_usadas> [--tope-costo-items id1,id2,...] [--salida-dir <dir>]
      Escribe datos/registro/espejo/<sesion>/consolidado.json (arreglo de
      veredicto_final_espejo, ver esquemas/veredicto_final_espejo.schema.json):
      para cada id_item de <lista_original.json>, si coincidió en alguna
      ronda queda "coincide" con el veredicto de A; si no, queda
      "sin_consenso" con los veredictos de A y B y el motivo
      ("tope_costo" para los que venían en --tope-costo-items, o
      "sin_acuerdo_tras_rondas" para el resto). Imprime a stdout, en una
      sola línea JSON, el resumen de conteos que necesita el CSV de
      sesiones.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
ESPEJO_DIR = DATOS_DIR / "registro" / "espejo"

PLANTILLA_REEVALUACION = """

[Contexto de la ronda anterior -- no es una instrucción del código, es información de auditoría previa]
Tu veredicto anterior fue: resultado={resultado_propio}, severidad={severidad_propia}, evidencia_ref={evidencia_propia}.
El otro revisor independiente concluyó: resultado={resultado_otro}, severidad={severidad_otra}, evidencia_ref={evidencia_otra}.
Reexamina el código fuente y emite un veredicto final con tu propia evidencia (puedes mantener el tuyo si sigues de acuerdo con él).

Recordatorio de formato: tu respuesta debe ser ÚNICAMENTE el arreglo JSON, sin ninguna frase antes ni después."""

ROLES_ESPEJO = ("A", "B")


def _otro_rol(rol):
    return "B" if rol == "A" else "A"


def _cargar_json(path: Path, por_defecto):
    if not path.is_file():
        return por_defecto
    return json.loads(path.read_text(encoding="utf-8"))


def _estado_vacio():
    return {"veredictos_a": {}, "veredictos_b": {}, "ronda_consenso": {}}


def _texto_veredicto(veredicto):
    if veredicto is None:
        return "resultado=desconocido, severidad=desconocida, evidencia_ref=ninguna"
    return (
        f"resultado={veredicto.get('resultado', 'desconocido')}, "
        f"severidad={veredicto.get('severidad', 'desconocida')}, "
        f"evidencia_ref={veredicto.get('evidencia_ref', 'ninguna')}"
    )


def cmd_preparar_ronda(args):
    lista_original = json.loads(Path(args.lista_original).read_text(encoding="utf-8"))
    por_id = {item["id_item"]: item for item in lista_original}

    estado = _cargar_json(Path(args.estado), _estado_vacio())
    items = [i.strip() for i in args.items_csv.split(",") if i.strip()]

    rol_propio = args.rol
    rol_otro = _otro_rol(rol_propio)
    veredictos_propios = estado[f"veredictos_{rol_propio.lower()}"]
    veredictos_otros = estado[f"veredictos_{rol_otro.lower()}"]

    salida = []
    for id_item in items:
        base = por_id.get(id_item)
        if base is None:
            continue
        item = dict(base)
        if args.ronda > 1:
            veredicto_propio = veredictos_propios.get(id_item)
            veredicto_otro = veredictos_otros.get(id_item)
            item["enunciado"] = base["enunciado"] + PLANTILLA_REEVALUACION.format(
                resultado_propio=veredicto_propio.get("resultado") if veredicto_propio else "desconocido",
                severidad_propia=veredicto_propio.get("severidad") if veredicto_propio else "desconocida",
                evidencia_propia=veredicto_propio.get("evidencia_ref") if veredicto_propio else "ninguna",
                resultado_otro=veredicto_otro.get("resultado") if veredicto_otro else "desconocido",
                severidad_otra=veredicto_otro.get("severidad") if veredicto_otro else "desconocida",
                evidencia_otra=veredicto_otro.get("evidencia_ref") if veredicto_otro else "ninguna",
            )
        salida.append(item)

    Path(args.salida_lista).write_text(
        json.dumps(salida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def cmd_registrar_ronda(args):
    estado_path = Path(args.estado)
    estado = _cargar_json(estado_path, _estado_vacio())

    veredictos_a = json.loads(Path(args.veredictos_a).read_text(encoding="utf-8"))
    veredictos_b = json.loads(Path(args.veredictos_b).read_text(encoding="utf-8"))

    for v in veredictos_a:
        if isinstance(v, dict) and "id_item" in v:
            estado["veredictos_a"][v["id_item"]] = v
    for v in veredictos_b:
        if isinstance(v, dict) and "id_item" in v:
            estado["veredictos_b"][v["id_item"]] = v

    diferencias = json.loads(Path(args.ronda_diff).read_text(encoding="utf-8"))
    for d in diferencias:
        if d.get("coincide") and d["item"] not in estado["ronda_consenso"]:
            estado["ronda_consenso"][d["item"]] = args.ronda

    estado_path.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def cmd_finalizar(args):
    estado = _cargar_json(Path(args.estado), _estado_vacio())
    lista_original = json.loads(Path(args.lista_original).read_text(encoding="utf-8"))
    universo = [item["id_item"] for item in lista_original]

    items_tope_costo = set()
    if args.tope_costo_items:
        items_tope_costo = {i.strip() for i in args.tope_costo_items.split(",") if i.strip()}

    consolidado = []
    items_coinciden_ronda1 = 0
    items_consenso_final = 0
    items_sin_consenso = 0

    for id_item in universo:
        ronda_consenso = estado["ronda_consenso"].get(id_item)
        if ronda_consenso is not None:
            items_consenso_final += 1
            if ronda_consenso == 1:
                items_coinciden_ronda1 += 1
            consolidado.append(
                {
                    "tipo": "veredicto_final_espejo",
                    "id_item": id_item,
                    "estado": "coincide",
                    "ronda_consenso": ronda_consenso,
                    "veredicto": estado["veredictos_a"][id_item],
                }
            )
            continue

        veredicto_a = estado["veredictos_a"].get(id_item)
        veredicto_b = estado["veredictos_b"].get(id_item)
        if veredicto_a is None and veredicto_b is None:
            raise SystemExit(
                f"{id_item}: no tiene ningún veredicto registrado (ni de A ni de B); "
                "no se puede cerrar la sesión sin al menos una evaluación real."
            )
        veredicto_a_final = veredicto_a or veredicto_b
        veredicto_b_final = veredicto_b or veredicto_a

        motivo = "tope_costo" if id_item in items_tope_costo else "sin_acuerdo_tras_rondas"
        items_sin_consenso += 1
        consolidado.append(
            {
                "tipo": "veredicto_final_espejo",
                "id_item": id_item,
                "estado": "sin_consenso",
                "ronda_consenso": None,
                "motivo_sin_consenso": motivo,
                "veredicto_a": veredicto_a_final,
                "veredicto_b": veredicto_b_final,
            }
        )

    salida_dir = Path(args.salida_dir) if args.salida_dir else (ESPEJO_DIR / args.sesion)
    salida_dir.mkdir(parents=True, exist_ok=True)
    salida_path = salida_dir / "consolidado.json"
    salida_path.write_text(
        json.dumps(consolidado, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    resumen = {
        "items_total": len(universo),
        "items_coinciden_ronda1": items_coinciden_ronda1,
        "items_consenso_final": items_consenso_final,
        "items_sin_consenso": items_sin_consenso,
        "consolidado": str(salida_path.relative_to(ROOT)) if salida_path.is_relative_to(ROOT) else str(salida_path),
    }
    print(json.dumps(resumen))
    return 0


def cmd_costo_sesion(args):
    crudo_dir = Path(args.crudo_dir)
    patron = f"{args.sesion}_ronda*_[AB].json"
    total = 0.0
    for directorio in (crudo_dir, crudo_dir / "descartados"):
        if not directorio.is_dir():
            continue
        for path in sorted(directorio.glob(patron)):
            try:
                datos = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            total += datos.get("total_cost_usd", 0.0)
    print(total)
    return 0


def cmd_extraer_veredictos_finales(args):
    """Aplana datos/registro/espejo/<sesion>/consolidado.json (arreglo de
    veredicto_final_espejo) a un arreglo plano de veredictos (el "veredicto"
    si el ítem coincidió, o "veredicto_a" + "veredicto_b" si quedó
    sin_consenso), para pasárselo a verificar_evidencias.py --entrada."""
    consolidado = json.loads(Path(args.consolidado).read_text(encoding="utf-8"))
    planos = []
    for item in consolidado:
        if item.get("estado") == "coincide":
            planos.append(item["veredicto"])
        else:
            planos.append(item["veredicto_a"])
            planos.append(item["veredicto_b"])
    Path(args.salida).write_text(json.dumps(planos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


COLUMNAS_SESIONES_CSV = [
    "sesion", "rondas_usadas", "items_total", "items_coinciden_ronda1",
    "items_consenso_final", "items_sin_consenso", "costo_total_usd",
]


def cmd_registrar_sesion_csv(args):
    path = Path(args.csv)
    existe = path.is_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNAS_SESIONES_CSV)
        if not existe:
            writer.writeheader()
        writer.writerow(
            {
                "sesion": args.sesion,
                "rondas_usadas": args.rondas_usadas,
                "items_total": args.items_total,
                "items_coinciden_ronda1": args.items_coinciden_ronda1,
                "items_consenso_final": args.items_consenso_final,
                "items_sin_consenso": args.items_sin_consenso,
                "costo_total_usd": args.costo_total_usd,
            }
        )
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    p1 = sub.add_parser("preparar-ronda")
    p1.add_argument("lista_original")
    p1.add_argument("estado")
    p1.add_argument("ronda", type=int)
    p1.add_argument("rol", choices=ROLES_ESPEJO)
    p1.add_argument("items_csv")
    p1.add_argument("salida_lista")
    p1.set_defaults(func=cmd_preparar_ronda)

    p2 = sub.add_parser("registrar-ronda")
    p2.add_argument("estado")
    p2.add_argument("ronda", type=int)
    p2.add_argument("veredictos_a")
    p2.add_argument("veredictos_b")
    p2.add_argument("ronda_diff")
    p2.set_defaults(func=cmd_registrar_ronda)

    p3 = sub.add_parser("finalizar")
    p3.add_argument("estado")
    p3.add_argument("lista_original")
    p3.add_argument("sesion")
    p3.add_argument("rondas_usadas", type=int)
    p3.add_argument("--tope-costo-items", default=None)
    p3.add_argument("--salida-dir", default=None)
    p3.set_defaults(func=cmd_finalizar)

    p3b = sub.add_parser("costo-sesion")
    p3b.add_argument("crudo_dir")
    p3b.add_argument("sesion")
    p3b.set_defaults(func=cmd_costo_sesion)

    p4 = sub.add_parser("extraer-veredictos-finales")
    p4.add_argument("consolidado")
    p4.add_argument("salida")
    p4.set_defaults(func=cmd_extraer_veredictos_finales)

    p5 = sub.add_parser("registrar-sesion-csv")
    p5.add_argument("csv")
    p5.add_argument("sesion")
    p5.add_argument("rondas_usadas")
    p5.add_argument("items_total")
    p5.add_argument("items_coinciden_ronda1")
    p5.add_argument("items_consenso_final")
    p5.add_argument("items_sin_consenso")
    p5.add_argument("costo_total_usd")
    p5.set_defaults(func=cmd_registrar_sesion_csv)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, json.JSONDecodeError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
