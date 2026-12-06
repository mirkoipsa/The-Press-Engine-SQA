#!/usr/bin/env python3
"""Auditor determinista: comprueba hechos del repositorio sin modelo ni red.

Cada verificación es código puro que lee archivos y responde CUMPLE / NO CUMPLE
con evidencia (archivo:línea). No usa IA, no llama a ninguna API y no escribe
en datos/ salvo que se pida con --salida.

Verificaciones:
  AD-01  No existe anyRequest().permitAll() en el backend.
  AD-02  La contraseña de User está excluida de toString().
  AD-03  La URL base de la API no está fija (localhost:8080) en el frontend.
  AD-04  No hay valores reales de APP_JWT_SECRET commiteados.

Uso:
    python3 scripts/auditor_determinista.py
    python3 scripts/auditor_determinista.py --salida resultado.json
    python3 scripts/auditor_determinista.py --estricto   # código 1 si alguna falla
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXCLUIDOS = {".git", "node_modules", "target", "build", "coverage"}
TAMANO_MAXIMO_BYTES = 1_000_000

BACKEND_JAVA = Path("TPE") / "src" / "main" / "java"
USER_JAVA = BACKEND_JAVA / "com" / "software" / "TPE" / "model" / "User.java"
FRONTEND_SRC = Path("frontend") / "src"
CONFIG_API_JS = FRONTEND_SRC / "api" / "config.js"

PATRON_PERMIT_ALL = re.compile(r"anyRequest\(\)\s*\.\s*permitAll\(\)")
PATRON_LOCALHOST = re.compile(r"http://localhost:8080")
PATRON_SECRETO = re.compile(r"APP_JWT_SECRET\s*[=:]\s*[\"']?([^\s\"'#<]{8,})")
# Valores de ejemplo o placeholder (p. ej. en documentación) no cuentan como secreto.
PLACEHOLDER_RE = re.compile(r"(?i)cadena|ejemplo|example|changeme|placeholder|x{4,}")


def _archivos(carpeta, sufijos=None):
    """Archivos bajo `carpeta`, sin carpetas excluidas ni archivos muy grandes."""
    for ruta in sorted(carpeta.rglob("*")):
        if not ruta.is_file():
            continue
        if any(parte in EXCLUIDOS for parte in ruta.relative_to(carpeta).parts):
            continue
        if sufijos is not None and ruta.suffix not in sufijos:
            continue
        if ruta.stat().st_size > TAMANO_MAXIMO_BYTES:
            continue
        yield ruta


def _relativo(raiz, ruta):
    return ruta.relative_to(raiz).as_posix()


def _buscar(raiz, carpeta, sufijos, patron, excluir=lambda ruta: False):
    """Devuelve la evidencia 'archivo:línea' de cada coincidencia de `patron`."""
    evidencia = []
    for ruta in _archivos(carpeta, sufijos):
        if excluir(ruta):
            continue
        texto = ruta.read_text(encoding="utf-8", errors="replace")
        for m in patron.finditer(texto):
            linea = texto.count("\n", 0, m.start()) + 1
            evidencia.append(f"{_relativo(raiz, ruta)}:{linea}")
    return evidencia


def verificar_sin_permit_all(raiz):
    """AD-01: la regla catch-all no debe permitir todo."""
    carpeta = raiz / BACKEND_JAVA
    if not carpeta.is_dir():
        return False, [], f"No existe {BACKEND_JAVA.as_posix()}"
    evidencia = _buscar(raiz, carpeta, {".java"}, PATRON_PERMIT_ALL)
    return not evidencia, evidencia, ""


def verificar_password_fuera_de_tostring(raiz):
    """AD-02: el campo password de User no debe aparecer en toString()."""
    ruta = raiz / USER_JAVA
    if not ruta.is_file():
        return False, [], f"No existe {USER_JAVA.as_posix()}"
    lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
    indices = [i for i, linea in enumerate(lineas) if re.search(r"private\s+String\s+password\s*;", linea)]
    if not indices:
        return False, [], "No se encontró el campo password"
    i = indices[0]
    evidencia = [f"{_relativo(raiz, ruta)}:{i + 1}"]
    if any("String toString(" in linea for linea in lineas):
        return False, evidencia, "toString() explícito: revisar a mano"
    excluido = any("@ToString.Exclude" in lineas[j] for j in range(max(0, i - 2), i))
    return excluido, evidencia, ""


def verificar_url_base_configurable(raiz):
    """AD-03: la URL de la API sale de configuración, no de un literal fijo."""
    carpeta = raiz / FRONTEND_SRC
    if not carpeta.is_dir():
        return False, [], f"No existe {FRONTEND_SRC.as_posix()}"

    def excluir(ruta):
        return ruta.name.endswith(".test.js") or ruta == raiz / CONFIG_API_JS

    evidencia = _buscar(raiz, carpeta, {".js", ".jsx", ".ts", ".tsx"}, PATRON_LOCALHOST, excluir)
    return not evidencia, evidencia, ""


def verificar_sin_secreto_commiteado(raiz):
    """AD-04: ningún archivo del repo contiene un valor real de APP_JWT_SECRET."""
    evidencia = []
    for ruta in _archivos(raiz):
        texto = ruta.read_text(encoding="utf-8", errors="replace")
        for m in PATRON_SECRETO.finditer(texto):
            if PLACEHOLDER_RE.search(m.group(1)):
                continue
            linea = texto.count("\n", 0, m.start()) + 1
            evidencia.append(f"{_relativo(raiz, ruta)}:{linea}")
    return not evidencia, evidencia, ""


CHEQUEOS = [
    ("AD-01", "No existe anyRequest().permitAll() en el backend", verificar_sin_permit_all),
    ("AD-02", "La contraseña de User está excluida de toString()", verificar_password_fuera_de_tostring),
    ("AD-03", "La URL base de la API no está fija en el frontend", verificar_url_base_configurable),
    ("AD-04", "No hay valores reales de APP_JWT_SECRET commiteados", verificar_sin_secreto_commiteado),
]


def auditar(raiz=ROOT):
    resultados = []
    for id_, descripcion, funcion in CHEQUEOS:
        cumple, evidencia, nota = funcion(raiz)
        resultados.append(
            {
                "id": id_,
                "descripcion": descripcion,
                "cumple": cumple,
                "evidencia": evidencia,
                "nota": nota,
            }
        )
    return resultados


def main(argv=None, raiz=ROOT):
    argv = sys.argv[1:] if argv is None else argv
    salida = None
    estricto = False

    i = 0
    while i < len(argv):
        if argv[i] == "--salida" and i + 1 < len(argv):
            salida = Path(argv[i + 1])
            i += 2
        elif argv[i] == "--estricto":
            estricto = True
            i += 1
        else:
            print(
                "Uso: auditor_determinista.py [--salida <ruta.json>] [--estricto]",
                file=sys.stderr,
            )
            return 2

    resultados = auditar(raiz)

    for r in resultados:
        estado = "CUMPLE" if r["cumple"] else "NO CUMPLE"
        print(f"{r['id']} {estado}: {r['descripcion']}")
        for ref in r["evidencia"]:
            print(f"    {ref}")
        if r["nota"]:
            print(f"    nota: {r['nota']}")

    if salida is not None:
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text(
            json.dumps(resultados, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Resultado escrito en {salida}")

    fallan = [r for r in resultados if not r["cumple"]]
    print(f"Resumen: {len(resultados) - len(fallan)}/{len(resultados)} cumplen.")

    if estricto and fallan:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
