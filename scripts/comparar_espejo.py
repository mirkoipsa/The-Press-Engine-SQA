#!/usr/bin/env python3
"""Compara, de forma determinista, sin red y sin modelo, los veredictos de
dos ejecuciones independientes (A y B) de la misma skill sobre la misma
lista de ítems, para una ronda de una sesión de revisión espejo iterativa.

Uso:
    python3 scripts/comparar_espejo.py <sesion> <ronda> <veredictos_a.json> \
        <veredictos_b.json> [--items id1,id2,...] [--umbral-severidad N] \
        [--salida-dir <dir>]

- <sesion>: identificador de la sesión (carpeta bajo datos/registro/espejo/).
- <ronda>: entero 1-3.
- <veredictos_a.json> / <veredictos_b.json>: arreglos de veredictos (ver
  esquemas/veredicto.schema.json), típicamente
  datos/registro/veredictos/<run_id>.json.
- --items: lista separada por comas de id_item a comparar en esta ronda. Si
  se omite, se comparan todos los id_item presentes en A o en B (unión).
- --umbral-severidad: diferencia absoluta de severidad máxima para seguir
  considerando que un ítem "coincide" aun cuando los dos agentes no hayan
  asignado el mismo número exacto. Por defecto 1 (parámetro documentado,
  ver scripts/README.md).

Un ítem coincide si y solo si:
  1. resultado_a == resultado_b (cadena exacta: cumple/parcial/no_cumple/
     no_aplica/no_determinable), y
  2. |severidad_a - severidad_b| <= umbral_severidad.
Un ítem ausente en A o en B nunca coincide.

Escribe datos/registro/espejo/<sesion>/ronda<ronda>.json (o, si se pasa
--salida-dir <dir>, <dir>/ronda<ronda>.json -- usado por `--dry-run` de
scripts/reanudar_espejo.sh para no escribir nada bajo datos/registro/): un
arreglo de objetos "diferencia" (ver esquemas/diferencia.schema.json), uno
por ítem comparado, con valor_a/valor_b = resultado (no la severidad: el
esquema de diferencia solo admite un valor escalar por lado, así que la
severidad se usa únicamente para decidir "coincide", no se guarda aparte).

Imprime a stdout, en la última línea y sin ningún otro texto, el arreglo
JSON de id_item que NO coincidieron en esta ronda (para que quien invoque
este script -scripts/orquestar_espejo.sh- sepa qué ítems reevaluar en la
ronda siguiente). El resto de la salida (resumen legible) va a stderr.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATOS_DIR = ROOT / "datos"
ESPEJO_DIR = DATOS_DIR / "registro" / "espejo"

UMBRAL_SEVERIDAD_POR_DEFECTO = 1


def leer_veredictos_por_id(path: Path):
    veredictos = json.loads(path.read_text(encoding="utf-8"))
    por_id = {}
    for v in veredictos:
        if isinstance(v, dict) and "id_item" in v:
            por_id[v["id_item"]] = v
    return por_id


def coincide(veredicto_a, veredicto_b, umbral_severidad):
    if veredicto_a is None or veredicto_b is None:
        return False
    resultado_a = veredicto_a.get("resultado")
    resultado_b = veredicto_b.get("resultado")
    if resultado_a != resultado_b:
        return False
    severidad_a = veredicto_a.get("severidad")
    severidad_b = veredicto_b.get("severidad")
    if not isinstance(severidad_a, int) or not isinstance(severidad_b, int):
        return False
    return abs(severidad_a - severidad_b) <= umbral_severidad


def comparar(por_id_a, por_id_b, items, ronda, umbral_severidad):
    diferencias = []
    pendientes = []
    for id_item in items:
        veredicto_a = por_id_a.get(id_item)
        veredicto_b = por_id_b.get(id_item)
        valor_a = veredicto_a.get("resultado") if veredicto_a else None
        valor_b = veredicto_b.get("resultado") if veredicto_b else None
        coincide_item = coincide(veredicto_a, veredicto_b, umbral_severidad)
        diferencias.append(
            {
                "tipo": "diferencia",
                "item": id_item,
                "valor_a": valor_a,
                "valor_b": valor_b,
                "coincide": coincide_item,
                "ronda": ronda,
            }
        )
        if not coincide_item:
            pendientes.append(id_item)
    return diferencias, pendientes


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("sesion")
    parser.add_argument("ronda", type=int)
    parser.add_argument("veredictos_a")
    parser.add_argument("veredictos_b")
    parser.add_argument("--items", default=None)
    parser.add_argument("--umbral-severidad", type=int, default=UMBRAL_SEVERIDAD_POR_DEFECTO)
    parser.add_argument("--salida-dir", default=None)

    try:
        args = parser.parse_args(argv)
    except SystemExit:
        print(
            "Uso: comparar_espejo.py <sesion> <ronda> <veredictos_a.json> <veredictos_b.json> "
            "[--items id1,id2,...] [--umbral-severidad N]",
            file=sys.stderr,
        )
        return 2

    if not (1 <= args.ronda <= 3):
        print("La ronda debe ser 1, 2 o 3.", file=sys.stderr)
        return 2

    path_a = Path(args.veredictos_a)
    path_b = Path(args.veredictos_b)
    if not path_a.is_file():
        print(f"No existe {path_a}", file=sys.stderr)
        return 2
    if not path_b.is_file():
        print(f"No existe {path_b}", file=sys.stderr)
        return 2

    por_id_a = leer_veredictos_por_id(path_a)
    por_id_b = leer_veredictos_por_id(path_b)

    if args.items:
        items = [i.strip() for i in args.items.split(",") if i.strip()]
    else:
        items = sorted(set(por_id_a) | set(por_id_b))

    diferencias, pendientes = comparar(por_id_a, por_id_b, items, args.ronda, args.umbral_severidad)

    sesion_dir = Path(args.salida_dir) if args.salida_dir else (ESPEJO_DIR / args.sesion)
    sesion_dir.mkdir(parents=True, exist_ok=True)
    salida_path = sesion_dir / f"ronda{args.ronda}.json"
    salida_path.write_text(
        json.dumps(diferencias, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    salida_mostrada = salida_path.relative_to(ROOT) if salida_path.is_relative_to(ROOT) else salida_path
    print(f"Escrito {salida_mostrada} ({len(diferencias)} ítems, ronda {args.ronda})", file=sys.stderr)
    print(f"Coinciden: {len(items) - len(pendientes)}/{len(items)}", file=sys.stderr)
    if pendientes:
        print(f"Sin coincidir: {', '.join(pendientes)}", file=sys.stderr)

    print(json.dumps(pendientes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
