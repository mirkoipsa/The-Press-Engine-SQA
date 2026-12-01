#!/usr/bin/env bash
# Orquesta una ejecución headless de una skill de auditoría sobre `claude -p`.
#
# Uso:
#   scripts/orquestar.sh --lista datos/listas/iso25010_confidencialidad.json [--skill auditor-iso25010-seguridad] [--dry-run]
#
# Con --dry-run: arma el prompt y el comando completo, los imprime y termina
# sin pedir ninguna clave ni llamar a nada.
#
# Sin --dry-run: pide la clave de API con `read -rs` (sin eco), la pasa SOLO
# como variable de entorno inline al único comando `claude -p` (nunca como
# argumento, nunca escrita en disco ni en ningún log) y la borra (`unset`) al
# terminar. No se usa `export` global en ningún momento.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKILL="auditor-iso25010-seguridad"
LISTA=""
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skill)
      SKILL="$2"
      shift 2
      ;;
    --lista)
      LISTA="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    *)
      echo "Argumento desconocido: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$LISTA" ]]; then
  echo "Falta --lista <ruta al JSON de ítems>" >&2
  exit 2
fi

SKILL_FILE="$ROOT/.claude/skills/$SKILL/SKILL.md"
if [[ ! -f "$SKILL_FILE" ]]; then
  echo "No existe la skill: $SKILL_FILE" >&2
  exit 2
fi

if [[ ! -f "$LISTA" ]]; then
  echo "No existe el archivo de lista: $LISTA" >&2
  exit 2
fi

# Cuerpo de la skill sin el frontmatter YAML (lo que hay entre las dos
# primeras líneas "---").
SKILL_BODY="$(awk 'BEGIN{d=0} /^---$/{d++; next} d>=2{print}' "$SKILL_FILE")"
LISTA_CONTENIDO="$(cat "$LISTA")"

PROMPT="$SKILL_BODY

## Lista de ítems a auditar (JSON)

$LISTA_CONTENIDO

Devuelve únicamente el arreglo JSON de veredictos, sin texto adicional ni bloques de markdown."

AUDITOR_MODEL="${AUDITOR_MODEL:-sonnet}"
COSTO_MAXIMO_USD="1.50"
TOPE_TURNOS=20
TIMEOUT_SEGUNDOS=600

# claude --help no siempre expone --max-turns (depende de la versión del
# CLI); si no existe, el único tope real queda en el costo y en el watchdog
# de tiempo de este script.
MAX_TURNS_ARGS=()
TOPE_TURNOS_APLICADO="sin_bandera_max_turns(solo costo+tiempo)"
if claude --help 2>&1 | grep -q -- '--max-turns'; then
  MAX_TURNS_ARGS=(--max-turns "$TOPE_TURNOS")
  TOPE_TURNOS_APLICADO="--max-turns $TOPE_TURNOS"
fi

ALLOWED_TOOLS="Read,Grep,Glob"

# Independencia del auditor: no debe leer resultados de la inspección humana
# ni de ejecuciones previas de pruebas, para que su juicio salga solo del
# código de producción. Estas reglas restringen la herramienta Read a rutas
# concretas (sintaxis "Read(<glob>)" de --disallowedTools); Grep y Glob NO
# tienen una restricción equivalente por ruta en esta versión del CLI, así
# que ese bloqueo es solo parcial (ver scripts/README.md) y la skill también
# le indica al agente que no lea esas rutas.
DENY_READ_RUTAS=(
  "Read(./TPE/src/test/**)"            # pruebas backend (@Tag("defecto-conocido"))
  "Read(./frontend/src/**/*.test.*)"   # pruebas frontend ([DEFECTO] ...)
  "Read(./frontend/src/**/__tests__/**)"
  "Read(./datos/**)"                   # registros de ejecución y métricas propias
  "Read(./**/*.csv)"                   # incluye casos/casos.csv (columna "Defecto relacionado")
  "Read(./**/*.xlsx)"                  # instrumentos/informes de inspección, si los hubiera en el repo
)
DISALLOWED_TOOLS="Bash,Edit,Write,$(IFS=,; echo "${DENY_READ_RUTAS[*]}")"

CLAUDE_CMD=(
  claude -p "$PROMPT"
  --model "$AUDITOR_MODEL"
  --output-format json
  --max-budget-usd "$COSTO_MAXIMO_USD"
)
if [[ ${#MAX_TURNS_ARGS[@]} -gt 0 ]]; then
  CLAUDE_CMD+=("${MAX_TURNS_ARGS[@]}")
fi
CLAUDE_CMD+=(
  --allowedTools "$ALLOWED_TOOLS"
  --disallowedTools "$DISALLOWED_TOOLS"
  --no-session-persistence
)

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "=== Modo --dry-run: no se pide clave ni se llama a la API ==="
  echo
  echo "Skill: $SKILL"
  echo "Lista: $LISTA"
  echo "Modelo solicitado (--model): $AUDITOR_MODEL"
  echo "Tope de turnos: $TOPE_TURNOS_APLICADO"
  echo "Tope de costo: \$${COSTO_MAXIMO_USD} USD por ejecución"
  echo "Límite de tiempo (watchdog de este script, sin timeout/gtimeout en el sistema): ${TIMEOUT_SEGUNDOS}s"
  echo "Reglas de denegación de lectura (independencia del auditor):"
  for regla in "${DENY_READ_RUTAS[@]}"; do
    echo "  - $regla"
  done
  echo
  echo "--- Comando completo (un argumento por línea) ---"
  for arg in "${CLAUDE_CMD[@]}"; do
    printf '%s\n' "$arg"
  done
  echo
  echo "--- Prompt ---"
  echo "$PROMPT"
  exit 0
fi

if ! command -v claude >/dev/null 2>&1; then
  echo "No se encontró el ejecutable 'claude' en el PATH." >&2
  exit 2
fi

RUN_ID="$(date -u +%Y%m%dT%H%M%S)_$$"
CRUDO_DIR="$ROOT/datos/registro/crudo"
VEREDICTOS_DIR="$ROOT/datos/registro/veredictos"
EVIDENCIAS_DIR="$ROOT/datos/registro/evidencias"
EJECUCIONES_CSV="$ROOT/datos/registro/ejecuciones_agente.csv"

mkdir -p "$CRUDO_DIR" "$VEREDICTOS_DIR" "$EVIDENCIAS_DIR"

VERSION_CLAUDE="$(claude --version 2>&1 | head -n1)"

read -rs -p "Clave de API de Anthropic (no se mostrará): " CLAVE_API
echo >&2

RAW_OUT="$(mktemp)"
trap 'rm -f "$RAW_OUT"' EXIT

set +e
ANTHROPIC_API_KEY="$CLAVE_API" "${CLAUDE_CMD[@]}" >"$RAW_OUT" 2>"$CRUDO_DIR/$RUN_ID.stderr.log" &
CLAUDE_PID=$!

(
  sleep "$TIMEOUT_SEGUNDOS"
  kill -TERM "$CLAUDE_PID" 2>/dev/null
) >/dev/null 2>&1 &
WATCHDOG_PID=$!

wait "$CLAUDE_PID"
CLAUDE_EXIT=$?
set -e

# Watchdog ya no hace falta: se cancela si seguía esperando.
kill "$WATCHDOG_PID" 2>/dev/null || true
wait "$WATCHDOG_PID" 2>/dev/null || true

unset CLAVE_API

cp "$RAW_OUT" "$CRUDO_DIR/$RUN_ID.json"

if [[ "$CLAUDE_EXIT" -ne 0 ]]; then
  echo "claude -p terminó con código $CLAUDE_EXIT (ver $CRUDO_DIR/$RUN_ID.stderr.log)." >&2
fi

PARSE_OUT="$(mktemp)"
set +e
python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$CRUDO_DIR/$RUN_ID.json" "$RUN_ID" "$VEREDICTOS_DIR" \
  >"$PARSE_OUT" 2>"$CRUDO_DIR/$RUN_ID.parse-error.log"
PARSE_STATUS=$?
set -e

TURNOS=0
COSTO_USD=0
DURACION_MS=0
MODELO="desconocido"
VEREDICTOS_TOTAL=0
VEREDICTOS_VALIDOS=0

if [[ "$PARSE_STATUS" -ne 2 ]]; then
  {
    IFS= read -r TURNOS
    IFS= read -r COSTO_USD
    IFS= read -r DURACION_MS
    IFS= read -r MODELO
    IFS= read -r VEREDICTOS_TOTAL
    IFS= read -r VEREDICTOS_VALIDOS
  } <"$PARSE_OUT"
fi

rm -f "$PARSE_OUT"

python3 - "$EJECUCIONES_CSV" "$RUN_ID" "$SKILL" "$AUDITOR_MODEL" "$MODELO" "$VERSION_CLAUDE" "$TOPE_TURNOS_APLICADO" \
  "$TURNOS" "$COSTO_USD" "$DURACION_MS" "$VEREDICTOS_TOTAL" "$VEREDICTOS_VALIDOS" <<'PY'
import csv
import sys
from pathlib import Path

(
    ruta, run_id, skill, modelo_solicitado, modelo, version_claude, tope_turnos_aplicado,
    turnos, costo_usd, duracion_ms, veredictos_total, veredictos_validos,
) = sys.argv[1:]

ruta = Path(ruta)
existe = ruta.is_file()
ruta.parent.mkdir(parents=True, exist_ok=True)

with ruta.open("a", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    if not existe:
        writer.writerow([
            "run_id", "skill", "modelo_solicitado", "modelo", "version_claude", "tope_turnos_aplicado",
            "turnos", "costo_usd", "duracion_ms", "veredictos_total", "veredictos_validos",
        ])
    writer.writerow([
        run_id, skill, modelo_solicitado, modelo, version_claude, tope_turnos_aplicado,
        turnos, costo_usd, duracion_ms, veredictos_total, veredictos_validos,
    ])
PY

echo "run_id: $RUN_ID"
echo "Crudo: $CRUDO_DIR/$RUN_ID.json"

if [[ "$PARSE_STATUS" -ne 0 ]]; then
  echo "El agente no devolvió un arreglo JSON de veredictos válido (ver $CRUDO_DIR/$RUN_ID.parse-error.log)." >&2
  exit 1
fi

echo "Veredictos: $VEREDICTOS_DIR/$RUN_ID.json ($VEREDICTOS_TOTAL total, $VEREDICTOS_VALIDOS válidos contra el esquema)"

set +e
python3 "$ROOT/scripts/validar_esquemas.py"
VALIDAR_STATUS=$?
python3 "$ROOT/scripts/verificar_evidencias.py" "$RUN_ID"
VERIFICAR_STATUS=$?
set -e

if [[ "$VALIDAR_STATUS" -ne 0 ]]; then
  exit "$VALIDAR_STATUS"
fi
exit "$VERIFICAR_STATUS"
