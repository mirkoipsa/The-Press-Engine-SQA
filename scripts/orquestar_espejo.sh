#!/usr/bin/env bash
# Orquesta una sesión de revisión espejo iterativa: dos ejecuciones
# independientes (A y B) de la misma skill sobre la misma lista de ítems,
# comparadas de forma determinista (scripts/comparar_espejo.py); los ítems
# que no coinciden se reevalúan en rondas siguientes (hasta un máximo de 3)
# dándole a cada agente su propio veredicto anterior y el del otro revisor,
# con una plantilla fija (sin LLM). Reutiliza la misma política de
# scripts/orquestar.sh (prompt, modelo, topes de costo/turnos/tiempo,
# herramientas permitidas y reglas de denegación de lectura) a través de
# scripts/lib_orquestar.sh.
#
# Uso:
#   scripts/orquestar_espejo.sh --lista <ruta> [--rondas N] [--tope-total-usd USD] [--dry-run]
#   scripts/orquestar_espejo.sh --reanudar <sesion> [--rondas N] [--tope-total-usd USD] [--lista <ruta>] [--desde-ronda N] [--dry-run]
#
# --rondas: 1 a 3, por defecto 3 (ronda 1 siempre corre si rondas>=1; no
#   tiene sentido con 0, así que el mínimo real es 1). Un valor mayor a 3
#   se recorta a 3 con un aviso.
# --tope-total-usd: tope de costo ACUMULADO de toda la sesión (no por
#   ejecución: eso lo sigue poniendo COSTO_MAXIMO_USD de lib_orquestar.sh).
#   Antes de lanzar cada ejecución de `claude -p` se sma total_cost_usd de
#   todos los crudos ya generados en esta sesión; si ya alcanzó el tope, no
#   se lanza esa ejecución (ni el resto de la ronda) y los ítems que
#   seguían pendientes quedan sin_consenso con motivo "tope_costo".
# --dry-run: arma el prompt de la ronda 1 y el comando completo que se
#   ejecutaría (igual para A y B), los imprime y termina con código 0, sin
#   pedir ninguna clave ni llamar a nada.
#
# --reanudar <sesion>: retoma una sesión que se quedó a mitad de camino
#   (p. ej. porque un agente antepuso texto al bloque ```json y el
#   extractor de esa época lo rechazó). No llama a `claude` para las
#   ejecuciones que ya están en datos/registro/crudo/<sesion>_ronda<N>_<A|B>.json:
#   vuelve a interpretarlas con la versión actual de
#   extraer_veredictos_claude.py (sin red) y reconstruye, ronda por ronda,
#   el registro (datos/registro/espejo/<sesion>/ronda<N>.json y el estado
#   interno de consenso) hasta la primera ronda que no tenga ambos crudos
#   (A y B) ya guardados. Si tras esa reconstrucción quedan ítems
#   pendientes y todavía hay rondas disponibles (<= --rondas) y presupuesto
#   (< --tope-total-usd, contando lo ya gastado en los crudos existentes),
#   continúa lanzando las rondas que falten exactamente igual que una
#   sesión nueva. Si una ronda ya tiene ambos crudos pero alguno sigue sin
#   poder interpretarse como un arreglo de veredictos válido (ni siquiera
#   con el extractor actual), el script no reintenta por su cuenta: termina
#   con un mensaje claro y código distinto de 0.
#   `--lista`: por defecto se detecta sola buscando, bajo datos/listas/, el
#   único archivo cuyo conjunto de id_item coincide exactamente con el de
#   la ronda 1 de la sesión (requiere que la ronda 1 esté completa); si no
#   hay una coincidencia única, hay que pasarla explícita.
#   `--desde-ronda <N>`: solo válido junto con --reanudar. Conserva (no
#   borra) los crudos ya guardados de las rondas >= N, pero los marca como
#   descartados (se mueven a datos/registro/crudo/descartados/ junto con un
#   <run_id>.descartada con el motivo) y los excluye de la reconstrucción:
#   no se vuelven a interpretar, no entran en comparar_espejo.py ni en el
#   estado de consenso. Su costo SÍ se suma al acumulado contra
#   --tope-total-usd (no se regala ese gasto ya hecho). La sesión continúa
#   desde la ronda N con los ítems que seguían sin coincidir al cierre de la
#   ronda N-1 (si N=1, equivale a descartar toda ejecución previa y repetir
#   desde cero, conservando igual el costo ya gastado en el acumulado).
#   Pensado para el defecto de la plantilla de reexamen corregido en esta
#   misma versión (ver "Historial de defectos del orquestador" en
#   scripts/README.md): permite re-lanzar, sin perder el costo ya
#   contabilizado, las rondas de reexamen que se armaron con el prompt viejo
#   (donde A y B recibían el mismo texto).
#   Pide la clave de API una sola vez, y SOLO si hace falta lanzar alguna
#   ejecución nueva; si la sesión se puede cerrar con lo ya reconstruido, no
#   la pide. Con --dry-run, la reconstrucción (determinista, sin red) se
#   hace igual, pero no se finaliza la sesión ni se lanza ninguna ejecución
#   nueva: solo se imprime qué rondas se reconstruyeron, qué ítems siguen
#   sin coincidir y, si hiciera falta una ronda más, el comando y el prompt
#   exactos que se usarían (sin pedir clave).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# shellcheck source=scripts/lib_orquestar.sh
source "$ROOT/scripts/lib_orquestar.sh"

SKILL="auditor-iso25010-seguridad"
LISTA=""
RONDAS_MAX=3
TOPE_TOTAL_USD="4.00"
DRY_RUN=0
REANUDAR=""
DESDE_RONDA=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --lista)
      LISTA="$2"; shift 2 ;;
    --rondas)
      RONDAS_MAX="$2"; shift 2 ;;
    --tope-total-usd)
      TOPE_TOTAL_USD="$2"; shift 2 ;;
    --dry-run)
      DRY_RUN=1; shift ;;
    --reanudar)
      REANUDAR="$2"; shift 2 ;;
    --desde-ronda)
      DESDE_RONDA="$2"; shift 2 ;;
    *)
      echo "Argumento desconocido: $1" >&2
      exit 2 ;;
  esac
done

if [[ -z "$LISTA" && -z "$REANUDAR" ]]; then
  echo "Falta --lista <ruta al JSON de ítems> (o --reanudar <sesion>)" >&2
  exit 2
fi

if [[ -n "$DESDE_RONDA" ]]; then
  if [[ -z "$REANUDAR" ]]; then
    echo "--desde-ronda solo es válido junto con --reanudar <sesion>." >&2
    exit 2
  fi
  if ! [[ "$DESDE_RONDA" =~ ^[0-9]+$ ]] || [[ "$DESDE_RONDA" -lt 1 ]] || [[ "$DESDE_RONDA" -gt 3 ]]; then
    echo "--desde-ronda debe ser un entero entre 1 y 3." >&2
    exit 2
  fi
fi

if ! [[ "$RONDAS_MAX" =~ ^[0-9]+$ ]] || [[ "$RONDAS_MAX" -lt 1 ]]; then
  echo "--rondas debe ser un entero entre 1 y 3" >&2
  exit 2
fi
if [[ "$RONDAS_MAX" -gt 3 ]]; then
  echo "Aviso: --rondas $RONDAS_MAX supera el máximo permitido; se recorta a 3." >&2
  RONDAS_MAX=3
fi

CRUDO_DIR="$ROOT/datos/registro/crudo"
VEREDICTOS_DIR="$ROOT/datos/registro/veredictos"
ESPEJO_DIR="$ROOT/datos/registro/espejo"
EVIDENCIAS_DIR="$ROOT/datos/registro/evidencias"
SESIONES_CSV="$ROOT/datos/registro/espejo_sesiones.csv"

AUDITOR_MODEL="${AUDITOR_MODEL:-sonnet}"
COSTO_MAXIMO_USD="1.50"   # tope de costo POR EJECUCIÓN (igual que orquestar.sh)
TOPE_TURNOS=20
TIMEOUT_SEGUNDOS=600

SKILL_FILE="$ROOT/.claude/skills/$SKILL/SKILL.md"
if [[ ! -f "$SKILL_FILE" ]]; then
  echo "No existe la skill: $SKILL_FILE" >&2
  exit 2
fi

if [[ -n "$REANUDAR" ]]; then
  # shellcheck source=scripts/reanudar_espejo.sh
  source "$ROOT/scripts/reanudar_espejo.sh"
  exit 0
fi

if [[ ! -f "$LISTA" ]]; then
  echo "No existe el archivo de lista: $LISTA" >&2
  exit 2
fi

PROMPT_RONDA1="$(construir_prompt "$SKILL_FILE" "$LISTA")"

if [[ "$DRY_RUN" -eq 1 ]]; then
  construir_comando_claude "$PROMPT_RONDA1" "$AUDITOR_MODEL" "$COSTO_MAXIMO_USD" "$TOPE_TURNOS"

  echo "=== Modo --dry-run: no se pide clave ni se llama a la API ==="
  echo
  echo "Skill: $SKILL"
  echo "Lista: $LISTA"
  echo "Rondas máximas de la sesión: $RONDAS_MAX"
  echo "Tope de costo ACUMULADO de la sesión (--tope-total-usd): \$${TOPE_TOTAL_USD} USD"
  echo "Modelo solicitado (--model): $AUDITOR_MODEL"
  echo "Tope de turnos: $TOPE_TURNOS_APLICADO"
  echo "Tope de costo por ejecución: \$${COSTO_MAXIMO_USD} USD"
  echo "Límite de tiempo por ejecución (watchdog de este script): ${TIMEOUT_SEGUNDOS}s"
  echo "Reglas de denegación de lectura (independencia del auditor):"
  for regla in "${DENY_READ_RUTAS_COMUN[@]}"; do
    echo "  - $regla"
  done
  echo
  echo "Ronda 1: dos ejecuciones independientes (A y B) con este mismo comando:"
  echo "--- Comando completo (un argumento por línea) ---"
  for arg in "${CLAUDE_CMD[@]}"; do
    printf '%s\n' "$arg"
  done
  echo
  echo "Rondas 2 y 3 (si hacen falta): mismo comando, pero solo sobre los"
  echo "ítems que no coincidieron, con un prompt reescrito DISTINTO para A y"
  echo "para B por scripts/sesion_espejo.py preparar-ronda (plantilla fija,"
  echo "sin LLM): cada agente ve su propio veredicto anterior como \"tu"
  echo "veredicto\" y el del otro como \"el otro revisor\", sin que el texto"
  echo "revele cuál de los dos es."
  echo
  echo "--- Prompt (ronda 1) ---"
  echo "$PROMPT_RONDA1"
  exit 0
fi

if ! command -v claude >/dev/null 2>&1; then
  echo "No se encontró el ejecutable 'claude' en el PATH." >&2
  exit 2
fi

SESION="$(date -u +%Y%m%dT%H%M%S)_$$"
SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

mkdir -p "$CRUDO_DIR" "$VEREDICTOS_DIR" "$ESPEJO_DIR/$SESION" "$EVIDENCIAS_DIR"

ESTADO="$SCRATCH/estado.json"

PENDIENTES="$(python3 -c "
import json
items = json.load(open('$LISTA'))
print(','.join(i['id_item'] for i in items))
")"

read -rs -p "Clave de API de Anthropic (no se mostrará): " CLAVE_API
echo >&2

COSTO_ACUMULADO="0.0"
RONDAS_USADAS=0
TOPE_COSTO_ITEMS=""
ABORTADO_POR_TOPE=0

for RONDA in $(seq 1 "$RONDAS_MAX"); do
  [[ -z "$PENDIENTES" ]] && break
  RONDAS_USADAS="$RONDA"

  LISTA_RONDA_A="$SCRATCH/lista_ronda${RONDA}_A.json"
  LISTA_RONDA_B="$SCRATCH/lista_ronda${RONDA}_B.json"
  python3 "$ROOT/scripts/sesion_espejo.py" preparar-ronda "$LISTA" "$ESTADO" "$RONDA" A "$PENDIENTES" "$LISTA_RONDA_A"
  python3 "$ROOT/scripts/sesion_espejo.py" preparar-ronda "$LISTA" "$ESTADO" "$RONDA" B "$PENDIENTES" "$LISTA_RONDA_B"
  PROMPT_RONDA_A="$(construir_prompt "$SKILL_FILE" "$LISTA_RONDA_A")"
  PROMPT_RONDA_B="$(construir_prompt "$SKILL_FILE" "$LISTA_RONDA_B")"

  VEREDICTOS_A=""
  VEREDICTOS_B=""

  for ROL in A B; do
    YA_ALCANZADO="$(python3 -c "print(1 if $COSTO_ACUMULADO >= $TOPE_TOTAL_USD else 0)")"
    if [[ "$YA_ALCANZADO" -eq 1 ]]; then
      echo "Tope de costo acumulado (\$${COSTO_ACUMULADO} >= \$${TOPE_TOTAL_USD}) alcanzado antes de lanzar ronda $RONDA rol $ROL." >&2
      TOPE_COSTO_ITEMS="$PENDIENTES"
      ABORTADO_POR_TOPE=1
      break
    fi

    if [[ "$ROL" == "A" ]]; then
      PROMPT_ROL="$PROMPT_RONDA_A"
    else
      PROMPT_ROL="$PROMPT_RONDA_B"
    fi

    RUN_ID="${SESION}_ronda${RONDA}_${ROL}"
    construir_comando_claude "$PROMPT_ROL" "$AUDITOR_MODEL" "$COSTO_MAXIMO_USD" "$TOPE_TURNOS"
    ejecutar_claude_con_watchdog "$CLAVE_API" "$TIMEOUT_SEGUNDOS" "$CRUDO_DIR/$RUN_ID.json" "$CRUDO_DIR/$RUN_ID.stderr.log"

    if [[ "$CLAUDE_EXIT" -ne 0 ]]; then
      echo "claude -p ($RUN_ID) terminó con código $CLAUDE_EXIT (ver $CRUDO_DIR/$RUN_ID.stderr.log)." >&2
    fi

    COSTO_EJECUCION="$(python3 -c "
import json
print(json.load(open('$CRUDO_DIR/$RUN_ID.json')).get('total_cost_usd', 0.0))
")"
    COSTO_ACUMULADO="$(python3 -c "print($COSTO_ACUMULADO + $COSTO_EJECUCION)")"

    set +e
    python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$CRUDO_DIR/$RUN_ID.json" "$RUN_ID" "$VEREDICTOS_DIR" \
      >/dev/null 2>"$CRUDO_DIR/$RUN_ID.parse-error.log"
    EXTRAER_STATUS=$?
    set -e
    if [[ "$EXTRAER_STATUS" -ne 0 ]]; then
      unset CLAVE_API
      echo "El agente ($RUN_ID) no devolvió un arreglo JSON de veredictos válido (ver $CRUDO_DIR/$RUN_ID.parse-error.log)." >&2
      exit 1
    fi

    if [[ "$ROL" == "A" ]]; then
      VEREDICTOS_A="$VEREDICTOS_DIR/$RUN_ID.json"
    else
      VEREDICTOS_B="$VEREDICTOS_DIR/$RUN_ID.json"
    fi
  done

  if [[ "$ABORTADO_POR_TOPE" -eq 1 ]]; then
    break
  fi

  RONDA_DIFF="$ESPEJO_DIR/$SESION/ronda${RONDA}.json"
  NUEVOS_PENDIENTES_JSON="$(python3 "$ROOT/scripts/comparar_espejo.py" "$SESION" "$RONDA" "$VEREDICTOS_A" "$VEREDICTOS_B" \
    --items "$PENDIENTES")"
  python3 "$ROOT/scripts/sesion_espejo.py" registrar-ronda "$ESTADO" "$RONDA" "$VEREDICTOS_A" "$VEREDICTOS_B" "$RONDA_DIFF"

  PENDIENTES="$(python3 -c "
import json, sys
print(','.join(json.loads(sys.argv[1])))
" "$NUEVOS_PENDIENTES_JSON")"
done

unset CLAVE_API

TOPE_ARGS=()
if [[ -n "$TOPE_COSTO_ITEMS" ]]; then
  TOPE_ARGS=(--tope-costo-items "$TOPE_COSTO_ITEMS")
fi

if [[ ${#TOPE_ARGS[@]} -gt 0 ]]; then
  RESUMEN_JSON="$(python3 "$ROOT/scripts/sesion_espejo.py" finalizar "$ESTADO" "$LISTA" "$SESION" "$RONDAS_USADAS" "${TOPE_ARGS[@]}")"
else
  RESUMEN_JSON="$(python3 "$ROOT/scripts/sesion_espejo.py" finalizar "$ESTADO" "$LISTA" "$SESION" "$RONDAS_USADAS")"
fi

python3 "$ROOT/scripts/sesion_espejo.py" extraer-veredictos-finales \
  "$ESPEJO_DIR/$SESION/consolidado.json" "$SCRATCH/veredictos_finales.json"

set +e
python3 "$ROOT/scripts/verificar_evidencias.py" --entrada "$SCRATCH/veredictos_finales.json" \
  --salida "$EVIDENCIAS_DIR/espejo_${SESION}.json"
VERIFICAR_STATUS=$?
python3 "$ROOT/scripts/validar_esquemas.py"
VALIDAR_STATUS=$?
set -e

read -r ITEMS_TOTAL ITEMS_CONSENSO_RONDA1 ITEMS_CONSENSO_FINAL ITEMS_SIN_CONSENSO <<<"$(python3 -c "
import json
r = json.loads('''$RESUMEN_JSON''')
print(r['items_total'], r['items_coinciden_ronda1'], r['items_consenso_final'], r['items_sin_consenso'])
")"

python3 "$ROOT/scripts/sesion_espejo.py" registrar-sesion-csv "$SESIONES_CSV" "$SESION" "$RONDAS_USADAS" \
  "$ITEMS_TOTAL" "$ITEMS_CONSENSO_RONDA1" "$ITEMS_CONSENSO_FINAL" "$ITEMS_SIN_CONSENSO" "$COSTO_ACUMULADO"

echo "Sesión: $SESION"
echo "Rondas usadas: $RONDAS_USADAS"
echo "Ítems totales: $ITEMS_TOTAL (coinciden en ronda 1: $ITEMS_CONSENSO_RONDA1, consenso final: $ITEMS_CONSENSO_FINAL, sin_consenso: $ITEMS_SIN_CONSENSO)"
echo "Costo acumulado de la sesión: \$${COSTO_ACUMULADO} USD"
echo "Consolidado: $(python3 -c "import json; print(json.loads('''$RESUMEN_JSON''')['consolidado'])")"

FINAL_EXIT_CODE=0
if [[ "$VALIDAR_STATUS" -ne 0 ]]; then
  FINAL_EXIT_CODE="$VALIDAR_STATUS"
elif [[ "$VERIFICAR_STATUS" -ne 0 ]]; then
  FINAL_EXIT_CODE="$VERIFICAR_STATUS"
fi
exit "$FINAL_EXIT_CODE"
