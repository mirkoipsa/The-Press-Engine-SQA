#!/usr/bin/env bash
# Funciones comunes a scripts/orquestar.sh y scripts/orquestar_espejo.sh.
#
# Este archivo no se ejecuta solo: se importa con `source` desde los dos
# scripts de arriba, para que ambos apliquen exactamente la misma política
# (prompt, modelo, topes de costo/turnos/tiempo, herramientas permitidas y
# reglas de denegación de lectura para la independencia del auditor) sin
# duplicar el código.

# Reglas de denegación de lectura (independencia del auditor): no debe leer
# resultados de la inspección humana ni de ejecuciones previas de pruebas,
# para que su juicio salga solo del código de producción. Ver
# scripts/README.md para el detalle de cada regla y sus límites conocidos
# (Grep/Glob no tienen, en esta versión del CLI, una forma equivalente de
# restringirlos por ruta).
DENY_READ_RUTAS_COMUN=(
  "Read(./TPE/src/test/**)"            # pruebas backend (@Tag("defecto-conocido"))
  "Read(./frontend/src/**/*.test.*)"   # pruebas frontend ([DEFECTO] ...)
  "Read(./frontend/src/**/__tests__/**)"
  "Read(./datos/**)"                   # registros de ejecución y métricas propias
  "Read(./**/*.csv)"                   # incluye casos/casos.csv (columna "Defecto relacionado")
  "Read(./**/*.xlsx)"                  # instrumentos/informes de inspección, si los hubiera en el repo
)

# Uso: construir_prompt <skill_file> <lista_file>
# Imprime a stdout el prompt completo (cuerpo de la skill sin el
# frontmatter + la lista de ítems + el recordatorio de formato de salida).
construir_prompt() {
  local skill_file="$1" lista_file="$2"
  local skill_body lista_contenido
  skill_body="$(awk 'BEGIN{d=0} /^---$/{d++; next} d>=2{print}' "$skill_file")"
  lista_contenido="$(cat "$lista_file")"
  cat <<EOF
$skill_body

## Lista de ítems a auditar (JSON)

$lista_contenido

Devuelve únicamente el arreglo JSON de veredictos, sin texto adicional ni bloques de markdown.
EOF
}

# Uso: detectar_tope_turnos <tope_turnos>
# Deja seteados MAX_TURNS_ARGS (array) y TOPE_TURNOS_APLICADO (string).
# `claude --help` no siempre expone --max-turns (depende de la versión del
# CLI); si no existe, el único tope real queda en el costo y en el
# watchdog de tiempo de quien llame a ejecutar_claude_con_watchdog.
detectar_tope_turnos() {
  local tope="$1"
  MAX_TURNS_ARGS=()
  TOPE_TURNOS_APLICADO="sin_bandera_max_turns(solo costo+tiempo)"
  if claude --help 2>&1 | grep -q -- '--max-turns'; then
    MAX_TURNS_ARGS=(--max-turns "$tope")
    TOPE_TURNOS_APLICADO="--max-turns $tope"
  fi
}

# Uso: construir_comando_claude <prompt> <modelo> <costo_maximo_usd> <tope_turnos>
# Deja seteados CLAUDE_CMD (array), ALLOWED_TOOLS, DISALLOWED_TOOLS y (vía
# detectar_tope_turnos) TOPE_TURNOS_APLICADO.
construir_comando_claude() {
  local prompt="$1" modelo="$2" costo_maximo_usd="$3" tope_turnos="$4"

  detectar_tope_turnos "$tope_turnos"

  ALLOWED_TOOLS="Read,Grep,Glob"
  DISALLOWED_TOOLS="Bash,Edit,Write,$(IFS=,; echo "${DENY_READ_RUTAS_COMUN[*]}")"

  CLAUDE_CMD=(
    claude -p "$prompt"
    --model "$modelo"
    --output-format json
    --max-budget-usd "$costo_maximo_usd"
  )
  if [[ ${#MAX_TURNS_ARGS[@]} -gt 0 ]]; then
    CLAUDE_CMD+=("${MAX_TURNS_ARGS[@]}")
  fi
  CLAUDE_CMD+=(
    --allowedTools "$ALLOWED_TOOLS"
    --disallowedTools "$DISALLOWED_TOOLS"
    --no-session-persistence
  )
}

# Uso: ejecutar_claude_con_watchdog <clave_api> <timeout_segundos> <crudo_out> <stderr_log>
# Usa el array global CLAUDE_CMD (ya construido con construir_comando_claude).
# La clave de API se pasa SOLO como variable de entorno inline a este único
# comando, nunca como argumento ni con `export` global; quien llame a esta
# función es responsable de hacer `unset` de la variable que le pasa como
# <clave_api> apenas vuelva. Deja seteado CLAUDE_EXIT con el código de
# salida de `claude`.
ejecutar_claude_con_watchdog() {
  local clave_api="$1" timeout_segundos="$2" crudo_out="$3" stderr_log="$4"
  local raw_out
  raw_out="$(mktemp)"

  set +e
  ANTHROPIC_API_KEY="$clave_api" "${CLAUDE_CMD[@]}" >"$raw_out" 2>"$stderr_log" &
  local claude_pid=$!

  (
    sleep "$timeout_segundos"
    kill -TERM "$claude_pid" 2>/dev/null
  ) >/dev/null 2>&1 &
  local watchdog_pid=$!

  wait "$claude_pid"
  CLAUDE_EXIT=$?
  set -e

  kill "$watchdog_pid" 2>/dev/null || true
  wait "$watchdog_pid" 2>/dev/null || true

  cp "$raw_out" "$crudo_out"
  rm -f "$raw_out"
}
