#!/usr/bin/env bash
# Implementación de `scripts/orquestar_espejo.sh --reanudar <sesion>`.
#
# Se `source`a desde orquestar_espejo.sh (no se ejecuta solo): reutiliza las
# variables y funciones ya preparadas por ese script (ROOT, lib_orquestar.sh,
# SKILL_FILE, CRUDO_DIR, VEREDICTOS_DIR, ESPEJO_DIR, EVIDENCIAS_DIR,
# SESIONES_CSV, AUDITOR_MODEL, COSTO_MAXIMO_USD, TOPE_TURNOS,
# TIMEOUT_SEGUNDOS, RONDAS_MAX, TOPE_TOTAL_USD, DRY_RUN, REANUDAR, LISTA,
# DESDE_RONDA).
#
# Dos fases:
#   1. Reconstrucción (determinista, sin red, siempre corre, con o sin
#      --dry-run): para cada ronda 1..RONDAS_MAX que ya tenga guardados los
#      dos crudos (A y B) de esa sesión, los vuelve a interpretar con la
#      versión ACTUAL de extraer_veredictos_claude.py (sin invocar a
#      `claude`), recalcula la diferencia de esa ronda
#      (comparar_espejo.py) y actualiza el estado de consenso
#      (sesion_espejo.py registrar-ronda). Se detiene en la primera ronda
#      que no tenga los dos crudos (A y B) ya guardados, o si ya no quedan
#      ítems pendientes. Si se pasó --desde-ronda N, esta reconstrucción
#      normal solo llega hasta la ronda N-1: las rondas >= N que ya
#      tuvieran crudos guardados se descartan (se mueven a
#      datos/registro/crudo/descartados/ con un .descartada explicando el
#      motivo, sin borrarlas) y no se reconstruyen; su costo sí se suma al
#      acumulado.
#   2. Continuación: si tras la reconstrucción quedan ítems pendientes y
#      todavía hay rondas disponibles y presupuesto, lanza las rondas que
#      falten (pidiendo la clave de API una sola vez, solo en este caso) y
#      finaliza la sesión exactamente igual que una sesión nueva. Con
#      --dry-run, en cambio, esta fase no se ejecuta: solo se imprime qué
#      haría (sin pedir clave ni llamar a nada).
#
# Con --dry-run, la fase 1 sigue siendo determinista y sin red, pero NO debe
# tener ningún efecto sobre el disco: ni mover crudos a descartados/, ni
# escribir veredictos en datos/registro/veredictos/, ni (re)escribir
# datos/registro/espejo/<sesion>/ronda<N>.json. Para lograrlo, cuando
# DRY_RUN=1 todos los directorios de salida de la fase 1
# (VEREDICTOS_DIR_FASE1, ESPEJO_SESION_DIR, DESCARTADOS_DIR) se redirigen a
# $SCRATCH (que el trap de este script borra al salir); con DRY_RUN=0 son
# los reales de siempre. El cálculo de costo (COSTO_ACUMULADO, vía
# `sesion_espejo.py costo-sesion`) es siempre de solo lectura, así que no
# necesita esta distinción.
SESION="$REANUDAR"

if ! compgen -G "$CRUDO_DIR/${SESION}_ronda*_[AB].json" >/dev/null; then
  echo "No hay ningún crudo guardado para la sesión '$SESION' en $CRUDO_DIR." >&2
  exit 2
fi

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT
ESTADO="$SCRATCH/estado.json"

# --- Directorios de salida de la fase 1: reales, salvo con --dry-run ---
# (ver nota de --dry-run en el encabezado de este archivo).
if [[ "$DRY_RUN" -eq 1 ]]; then
  VEREDICTOS_DIR_FASE1="$SCRATCH/veredictos"
  ESPEJO_SESION_DIR="$SCRATCH/espejo/$SESION"
  DESCARTADOS_DIR="$SCRATCH/crudo_descartados"
  LOG_DIR_FASE1="$SCRATCH/crudo_logs"
else
  VEREDICTOS_DIR_FASE1="$VEREDICTOS_DIR"
  ESPEJO_SESION_DIR="$ESPEJO_DIR/$SESION"
  DESCARTADOS_DIR="$CRUDO_DIR/descartados"
  LOG_DIR_FASE1="$CRUDO_DIR"
fi
mkdir -p "$VEREDICTOS_DIR_FASE1" "$ESPEJO_SESION_DIR" "$LOG_DIR_FASE1"

# --- Determinar la lista original (si no se pasó --lista explícita) ---
if [[ -z "$LISTA" ]]; then
  RONDA1_A="$CRUDO_DIR/${SESION}_ronda1_A.json"
  RONDA1_B="$CRUDO_DIR/${SESION}_ronda1_B.json"
  if [[ ! -f "$RONDA1_A" || ! -f "$RONDA1_B" ]]; then
    echo "No se pudo determinar la lista original de forma automática (falta la ronda 1 completa de '$SESION'): pase --lista <ruta> explícitamente." >&2
    exit 2
  fi

  set +e
  python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$RONDA1_A" "${SESION}_ronda1_A" "$VEREDICTOS_DIR_FASE1" \
    >/dev/null 2>"$LOG_DIR_FASE1/${SESION}_ronda1_A.parse-error.log"
  EST_A=$?
  python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$RONDA1_B" "${SESION}_ronda1_B" "$VEREDICTOS_DIR_FASE1" \
    >/dev/null 2>"$LOG_DIR_FASE1/${SESION}_ronda1_B.parse-error.log"
  EST_B=$?
  set -e
  if [[ "$EST_A" -ne 0 || "$EST_B" -ne 0 ]]; then
    echo "No se pudo reextraer los veredictos de la ronda 1 de '$SESION' (ver $LOG_DIR_FASE1/${SESION}_ronda1_{A,B}.parse-error.log): no se puede determinar la lista original automáticamente. Pase --lista explícitamente." >&2
    exit 1
  fi

  LISTA="$(python3 - "$VEREDICTOS_DIR_FASE1/${SESION}_ronda1_A.json" "$VEREDICTOS_DIR_FASE1/${SESION}_ronda1_B.json" "$ROOT/datos/listas" <<'PYEOF'
import json
import sys
from pathlib import Path

veredictos_a = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
veredictos_b = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
universo = {v["id_item"] for v in veredictos_a if isinstance(v, dict) and "id_item" in v}
universo |= {v["id_item"] for v in veredictos_b if isinstance(v, dict) and "id_item" in v}

candidatas = []
for p in sorted(Path(sys.argv[3]).glob("*.json")):
    try:
        items = json.loads(p.read_text(encoding="utf-8"))
        ids = {i["id_item"] for i in items if isinstance(i, dict) and "id_item" in i}
    except (json.JSONDecodeError, OSError, TypeError):
        continue
    if ids == universo:
        candidatas.append(str(p))

if len(candidatas) != 1:
    sys.exit(1)
print(candidatas[0])
PYEOF
  )" || {
    echo "No se pudo identificar de forma inequívoca, bajo datos/listas/, el archivo de lista original de la sesión '$SESION' (cero o más de una coincidencia exacta de ítems). Pase --lista explícitamente." >&2
    exit 2
  }
fi

if [[ ! -f "$LISTA" ]]; then
  echo "No existe el archivo de lista: $LISTA" >&2
  exit 2
fi

# --- Fase 1: reconstrucción determinista de las rondas ya hechas ---
# El costo acumulado de la sesión se calcula UNA sola vez, sumando
# total_cost_usd de todos los crudos de la sesión que haya en $CRUDO_DIR y
# en $CRUDO_DIR/descartados/ (scripts/sesion_espejo.py costo-sesion): un
# crudo descartado por --desde-ronda ya costó dinero real y sigue contando
# para --tope-total-usd, para espejo_sesiones.csv y para M12, esté donde
# esté guardado en este momento (no importa si --desde-ronda ya lo movió a
# descartados/ en una reanudación anterior: se sigue contando igual).
COSTO_ACUMULADO="$(python3 "$ROOT/scripts/sesion_espejo.py" costo-sesion "$CRUDO_DIR" "$SESION")"
RONDA_RECONSTRUIDA=0
PENDIENTES="$(python3 -c "
import json
items = json.load(open('$LISTA'))
print(','.join(i['id_item'] for i in items))
")"

RECONSTRUIR_HASTA="$RONDAS_MAX"
if [[ -n "$DESDE_RONDA" ]]; then
  RECONSTRUIR_HASTA=$((DESDE_RONDA - 1))
fi

for RONDA in $(seq 1 "$RECONSTRUIR_HASTA"); do
  A_CRUDO="$CRUDO_DIR/${SESION}_ronda${RONDA}_A.json"
  B_CRUDO="$CRUDO_DIR/${SESION}_ronda${RONDA}_B.json"
  [[ -f "$A_CRUDO" && -f "$B_CRUDO" ]] || break

  RUN_ID_A="${SESION}_ronda${RONDA}_A"
  RUN_ID_B="${SESION}_ronda${RONDA}_B"

  set +e
  python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$A_CRUDO" "$RUN_ID_A" "$VEREDICTOS_DIR_FASE1" \
    >/dev/null 2>"$LOG_DIR_FASE1/$RUN_ID_A.parse-error.log"
  EST_A=$?
  python3 "$ROOT/scripts/extraer_veredictos_claude.py" "$B_CRUDO" "$RUN_ID_B" "$VEREDICTOS_DIR_FASE1" \
    >/dev/null 2>"$LOG_DIR_FASE1/$RUN_ID_B.parse-error.log"
  EST_B=$?
  set -e

  if [[ "$EST_A" -ne 0 || "$EST_B" -ne 0 ]]; then
    echo "La ronda $RONDA de '$SESION' tiene al menos un crudo que sigue sin poder interpretarse como un arreglo de veredictos válido, aun con la versión actual de extraer_veredictos_claude.py (ver $LOG_DIR_FASE1/${RUN_ID_A}.parse-error.log y $LOG_DIR_FASE1/${RUN_ID_B}.parse-error.log). No se reintenta por su cuenta." >&2
    exit 1
  fi

  RONDA_DIFF="$ESPEJO_SESION_DIR/ronda${RONDA}.json"
  NUEVOS_PENDIENTES_JSON="$(python3 "$ROOT/scripts/comparar_espejo.py" "$SESION" "$RONDA" \
    "$VEREDICTOS_DIR_FASE1/$RUN_ID_A.json" "$VEREDICTOS_DIR_FASE1/$RUN_ID_B.json" --items "$PENDIENTES" \
    --salida-dir "$ESPEJO_SESION_DIR")"
  python3 "$ROOT/scripts/sesion_espejo.py" registrar-ronda "$ESTADO" "$RONDA" \
    "$VEREDICTOS_DIR_FASE1/$RUN_ID_A.json" "$VEREDICTOS_DIR_FASE1/$RUN_ID_B.json" "$RONDA_DIFF"

  PENDIENTES="$(python3 -c "
import json, sys
print(','.join(json.loads(sys.argv[1])))
" "$NUEVOS_PENDIENTES_JSON")"

  RONDA_RECONSTRUIDA="$RONDA"
  [[ -z "$PENDIENTES" ]] && break
done

DESCARTADOS_ITEMS=()
if [[ -n "$DESDE_RONDA" ]]; then
  for RONDA in $(seq "$DESDE_RONDA" "$RONDAS_MAX"); do
    for ROL in A B; do
      CRUDO="$CRUDO_DIR/${SESION}_ronda${RONDA}_${ROL}.json"
      [[ -f "$CRUDO" ]] || continue

      RUN_ID="${SESION}_ronda${RONDA}_${ROL}"
      # Su costo ya está contado en COSTO_ACUMULADO (calculado arriba sobre
      # $CRUDO_DIR antes de este mv); no se vuelve a sumar aquí.
      if [[ "$DRY_RUN" -eq 1 ]]; then
        : # --dry-run: no se mueve ni se escribe nada (ver nota de encabezado).
      else
        COSTO_CRUDO="$(python3 -c "
import json
print(json.load(open('$CRUDO')).get('total_cost_usd', 0.0))
")"
        mkdir -p "$DESCARTADOS_DIR"
        mv "$CRUDO" "$DESCARTADOS_DIR/$RUN_ID.json"
        echo "Descartado por defecto de prompt corregido (--desde-ronda $DESDE_RONDA): el crudo de ronda $RONDA venía de una ronda de reexamen armada con la plantilla vieja (A y B recibían el mismo prompt). No se reconstruye ni se usa en la comparación; su costo (\$${COSTO_CRUDO}) sí se contó en el acumulado de la sesión." \
          >"$DESCARTADOS_DIR/$RUN_ID.descartada"
      fi
      DESCARTADOS_ITEMS+=("$RUN_ID")
    done
  done
fi

RONDAS_USADAS="$RONDA_RECONSTRUIDA"
RONDA_SIGUIENTE=$((RONDA_RECONSTRUIDA + 1))
TOPE_COSTO_ITEMS=""
ABORTADO_POR_TOPE=0

if [[ -n "$PENDIENTES" ]]; then
  YA_ALCANZADO="$(python3 -c "print(1 if $COSTO_ACUMULADO >= $TOPE_TOTAL_USD else 0)")"
  if [[ "$YA_ALCANZADO" -eq 1 ]]; then
    TOPE_COSTO_ITEMS="$PENDIENTES"
    ABORTADO_POR_TOPE=1
  fi
fi

HAY_RONDAS_NUEVAS_POR_LANZAR=0
if [[ -n "$PENDIENTES" && "$ABORTADO_POR_TOPE" -eq 0 && "$RONDA_SIGUIENTE" -le "$RONDAS_MAX" ]]; then
  HAY_RONDAS_NUEVAS_POR_LANZAR=1
fi

# --- --dry-run: solo mostrar qué se reconstruyó y qué se lanzaría ---
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "=== Modo --dry-run (--reanudar $SESION): no se pide clave ni se llama a la API ==="
  echo
  echo "Lista original: $LISTA"
  if [[ "$RONDA_RECONSTRUIDA" -ge 1 ]]; then
    echo "Rondas reconstruidas sin llamar a la API (a partir de los crudos ya guardados): 1..$RONDA_RECONSTRUIDA"
  else
    echo "No había ninguna ronda completa (con A y B) para reconstruir."
  fi
  echo "Costo ya gastado en esta sesión (según total_cost_usd de los crudos existentes): \$${COSTO_ACUMULADO} USD"

  if [[ -n "$DESDE_RONDA" ]]; then
    if [[ ${#DESCARTADOS_ITEMS[@]} -gt 0 ]]; then
      echo "Crudos descartados por --desde-ronda $DESDE_RONDA (conservados en $CRUDO_DIR/descartados/, excluidos de la reconstrucción y de la comparación, pero con su costo ya sumado arriba):"
      for run_id in "${DESCARTADOS_ITEMS[@]}"; do
        echo "  - $run_id"
      done
    else
      echo "--desde-ronda $DESDE_RONDA: no había ningún crudo guardado de ronda >= $DESDE_RONDA para descartar."
    fi
  fi

  if [[ -z "$PENDIENTES" ]]; then
    echo "Todos los ítems coinciden tras la reconstrucción: la sesión se podría finalizar sin ninguna ejecución nueva."
  else
    echo "Ítems que siguen sin coincidir: $PENDIENTES"
    if [[ "$HAY_RONDAS_NUEVAS_POR_LANZAR" -eq 0 ]]; then
      if [[ "$ABORTADO_POR_TOPE" -eq 1 ]]; then
        echo "Tope de costo acumulado (\$${COSTO_ACUMULADO} >= \$${TOPE_TOTAL_USD}) ya alcanzado: no se lanzaría ninguna ejecución nueva; esos ítems quedarían sin_consenso (motivo tope_costo)."
      else
        echo "Ya se usaron las $RONDAS_MAX rondas máximas permitidas: no se lanzaría ninguna ejecución nueva; esos ítems quedarían sin_consenso (motivo sin_acuerdo_tras_rondas)."
      fi
    else
      LISTA_RONDA_PREVIEW_A="$SCRATCH/lista_ronda${RONDA_SIGUIENTE}_preview_A.json"
      LISTA_RONDA_PREVIEW_B="$SCRATCH/lista_ronda${RONDA_SIGUIENTE}_preview_B.json"
      python3 "$ROOT/scripts/sesion_espejo.py" preparar-ronda "$LISTA" "$ESTADO" "$RONDA_SIGUIENTE" A "$PENDIENTES" "$LISTA_RONDA_PREVIEW_A"
      python3 "$ROOT/scripts/sesion_espejo.py" preparar-ronda "$LISTA" "$ESTADO" "$RONDA_SIGUIENTE" B "$PENDIENTES" "$LISTA_RONDA_PREVIEW_B"
      PROMPT_RONDA_SIGUIENTE_A="$(construir_prompt "$SKILL_FILE" "$LISTA_RONDA_PREVIEW_A")"
      PROMPT_RONDA_SIGUIENTE_B="$(construir_prompt "$SKILL_FILE" "$LISTA_RONDA_PREVIEW_B")"
      construir_comando_claude "$PROMPT_RONDA_SIGUIENTE_A" "$AUDITOR_MODEL" "$COSTO_MAXIMO_USD" "$TOPE_TURNOS"

      echo "Ronda $RONDA_SIGUIENTE: se lanzarían dos ejecuciones nuevas (A y B) sobre estos ítems, cada una con su"
      echo "propio prompt (mismo comando salvo el prompt):"
      echo "--- Comando completo (un argumento por línea; igual para A y B salvo el prompt) ---"
      for arg in "${CLAUDE_CMD[@]}"; do
        printf '%s\n' "$arg"
      done
      echo
      echo "--- Prompt de A (ronda $RONDA_SIGUIENTE) ---"
      echo "$PROMPT_RONDA_SIGUIENTE_A"
      echo
      echo "--- Prompt de B (ronda $RONDA_SIGUIENTE) ---"
      echo "$PROMPT_RONDA_SIGUIENTE_B"
    fi
  fi
  exit 0
fi

# --- Fase 2: continuación (solo si hace falta lanzar alguna ejecución) ---
if [[ "$HAY_RONDAS_NUEVAS_POR_LANZAR" -eq 1 ]]; then
  if ! command -v claude >/dev/null 2>&1; then
    echo "No se encontró el ejecutable 'claude' en el PATH." >&2
    exit 2
  fi

  read -rs -p "Clave de API de Anthropic (no se mostrará): " CLAVE_API
  echo >&2

  for RONDA in $(seq "$RONDA_SIGUIENTE" "$RONDAS_MAX"); do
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
fi

# --- Finalizar (igual que una sesión nueva) ---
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

echo "Sesión reanudada: $SESION"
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
