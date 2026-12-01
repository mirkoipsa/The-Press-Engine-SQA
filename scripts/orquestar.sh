#!/usr/bin/env bash
# Orquesta una ejecución headless de una skill de auditoría sobre `claude -p`.
#
# Uso:
#   scripts/orquestar.sh --lista datos/listas/iso25010_confidencialidad.json [--skill auditor-iso25010-seguridad] [--dry-run]
#   scripts/orquestar.sh --reprocesar <run_id>
#
# Con --dry-run: arma el prompt y el comando completo, los imprime y termina
# sin pedir ninguna clave ni llamar a nada.
#
# Con --reprocesar <run_id>: vuelve a extraer los veredictos desde
# datos/registro/crudo/<run_id>.json (un crudo ya guardado por una ejecución
# anterior), valida esquemas, verifica evidencias y reemplaza (sin duplicar)
# la fila de esa run_id en datos/registro/ejecuciones_agente.csv. NO pide
# ninguna clave, NO llama a `claude` ni a ninguna API: solo reinterpreta un
# archivo que ya existe en disco. Falla con un mensaje claro si ese crudo no
# existe.
#
# Sin --dry-run ni --reprocesar: pide la clave de API con `read -rs` (sin
# eco), la pasa SOLO como variable de entorno inline al único comando
# `claude -p` (nunca como argumento, nunca escrita en disco ni en ningún
# log) y la borra (`unset`) al terminar. No se usa `export` global en ningún
# momento.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKILL="auditor-iso25010-seguridad"
LISTA=""
DRY_RUN=0
REPROCESAR=""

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
    --reprocesar)
      REPROCESAR="$2"
      shift 2
      ;;
    *)
      echo "Argumento desconocido: $1" >&2
      exit 2
      ;;
  esac
done

CRUDO_DIR="$ROOT/datos/registro/crudo"
VEREDICTOS_DIR="$ROOT/datos/registro/veredictos"
EVIDENCIAS_DIR="$ROOT/datos/registro/evidencias"
EJECUCIONES_CSV="$ROOT/datos/registro/ejecuciones_agente.csv"

# Interpreta un crudo.json ya guardado (nueva ejecución o --reprocesar),
# registra la fila correspondiente en ejecuciones_agente.csv (upsert por
# run_id) y corre validar_esquemas.py + verificar_evidencias.py. Dejas en
# FINAL_EXIT_CODE el código de salida que debe usar el script.
#
# Argumentos: crudo_file run_id skill_csv modelo_solicitado_csv
#             version_claude_csv tope_turnos_csv reprocesado
procesar_y_registrar() {
  local crudo_file="$1" run_id="$2" skill_csv="$3" modelo_solicitado_csv="$4" \
        version_claude_csv="$5" tope_turnos_csv="$6" reprocesado="$7"

  mkdir -p "$VEREDICTOS_DIR" "$EVIDENCIAS_DIR"

  local parse_out parse_status
  parse_out="$(mktemp)"
  set +e
  python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$crudo_file" "$run_id" "$VEREDICTOS_DIR" \
    >"$parse_out" 2>"$CRUDO_DIR/$run_id.parse-error.log"
  parse_status=$?
  set -e

  local turnos=0 costo_usd=0 duracion_ms=0 modelo="desconocido" \
        veredictos_total=0 veredictos_validos=0 formato_estricto="false"

  if [[ "$parse_status" -ne 2 ]]; then
    {
      IFS= read -r turnos
      IFS= read -r costo_usd
      IFS= read -r duracion_ms
      IFS= read -r modelo
      IFS= read -r veredictos_total
      IFS= read -r veredictos_validos
      IFS= read -r formato_estricto
    } <"$parse_out"
  fi
  rm -f "$parse_out"

  python3 "$ROOT/scripts/registrar_ejecucion_agente.py" "$EJECUCIONES_CSV" "$run_id" \
    "$skill_csv" "$modelo_solicitado_csv" "$modelo" "$version_claude_csv" "$tope_turnos_csv" \
    "$turnos" "$costo_usd" "$duracion_ms" "$veredictos_total" "$veredictos_validos" \
    "$formato_estricto" "$reprocesado"

  echo "run_id: $run_id"
  echo "Crudo: $crudo_file"

  if [[ "$parse_status" -ne 0 ]]; then
    echo "El agente no devolvió un arreglo JSON de veredictos válido (ver $CRUDO_DIR/$run_id.parse-error.log)." >&2
    FINAL_EXIT_CODE=1
    return
  fi

  echo "Veredictos: $VEREDICTOS_DIR/$run_id.json ($veredictos_total total, $veredictos_validos válidos contra el esquema, formato_estricto=$formato_estricto)"

  local validar_status verificar_status
  set +e
  python3 "$ROOT/scripts/validar_esquemas.py"
  validar_status=$?
  python3 "$ROOT/scripts/verificar_evidencias.py" "$run_id"
  verificar_status=$?
  set -e

  if [[ "$validar_status" -ne 0 ]]; then
    FINAL_EXIT_CODE="$validar_status"
  else
    FINAL_EXIT_CODE="$verificar_status"
  fi
}

if [[ -n "$REPROCESAR" ]]; then
  CRUDO_FILE="$CRUDO_DIR/$REPROCESAR.json"
  if [[ ! -f "$CRUDO_FILE" ]]; then
    echo "No existe datos/registro/crudo/$REPROCESAR.json: no hay ningún crudo guardado para la run_id '$REPROCESAR'." >&2
    exit 2
  fi

  FINAL_EXIT_CODE=0
  # skill/modelo_solicitado/version_claude/tope_turnos_aplicado se pasan
  # vacíos a propósito: registrar_ejecucion_agente.py los completa con los
  # de la fila existente de esa run_id (no se vuelve a invocar a claude, así
  # que este script no los puede recalcular).
  procesar_y_registrar "$CRUDO_FILE" "$REPROCESAR" "" "" "" "" "true"
  exit "$FINAL_EXIT_CODE"
fi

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

FINAL_EXIT_CODE=0
procesar_y_registrar "$CRUDO_DIR/$RUN_ID.json" "$RUN_ID" "$SKILL" "$AUDITOR_MODEL" \
  "$VERSION_CLAUDE" "$TOPE_TURNOS_APLICADO" "false"
exit "$FINAL_EXIT_CODE"
