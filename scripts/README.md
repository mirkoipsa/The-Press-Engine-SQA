# scripts/ — auditoría con skill, validador de esquemas y calculador de métricas (fase 2)

Base determinista de la fase 2: los textos generados por agentes de IA se
convierten en datos con esquema fijo (ver `esquemas/`); las métricas se
calculan con un script Python estándar, **sin IA y sin red**. La única pieza
que sí invoca un agente de IA es `orquestar.sh` (headless, con topes de
turnos/costo/tiempo y herramientas restringidas a solo lectura); todo lo
demás (validación de esquemas, verificación de evidencias, cálculo de
métricas) es determinista.

## Requisitos

```bash
pip install jsonschema pytest
```

(`jsonschema` para validar contra JSON Schema draft 2020-12; `pytest` para las
pruebas de estos scripts. No se usa ninguna otra dependencia de Python. Para
`orquestar.sh` sin `--dry-run` además hace falta tener `claude` en el `PATH`
y una clave de API de Anthropic, que el script pide de forma interactiva.)

## `orquestar.sh` — ejecutar una skill de auditoría en modo headless

Orquesta una ejecución de `claude -p` sobre una skill de auditoría (por
defecto `auditor-iso25010-seguridad`, ver `.claude/skills/`) con una lista de
ítems de entrada.

```bash
scripts/orquestar.sh --lista datos/listas/iso25010_confidencialidad.json [--skill auditor-iso25010-seguridad] [--dry-run]
scripts/orquestar.sh --reprocesar <run_id>
```

- `--skill <nombre>`: carpeta bajo `.claude/skills/` cuyo `SKILL.md` se usa
  para armar el prompt (por defecto `auditor-iso25010-seguridad`).
- `--lista <ruta>`: JSON con los ítems a auditar (arreglo de objetos
  `id_item`/`enunciado`/`clausula`; ver `datos/listas/`).
- `--dry-run`: arma el prompt completo y el comando exacto que se
  ejecutaría, los imprime y termina con código 0, **sin pedir ninguna clave
  ni llamar a nada**.
- `--reprocesar <run_id>`: vuelve a extraer los veredictos desde un crudo ya
  guardado (`datos/registro/crudo/<run_id>.json`), sin invocar a `claude` ni
  a ninguna API y sin pedir ninguna clave. Útil cuando `claude` devolvió un
  `"result"` válido pero mal empaquetado (p. ej. envuelto en un bloque de
  código markdown) y una versión más tolerante de
  `extraer_veredictos_claude.py` ya lo sabe interpretar: no hace falta
  volver a gastar presupuesto re-ejecutando la skill. Repite validación de
  esquemas y verificación de evidencias, y **reemplaza (sin duplicar)** la
  fila de esa `run_id` en `ejecuciones_agente.csv`, con `reprocesado=true`.
  Termina con un mensaje claro y código distinto de 0 si ese crudo no existe.

### Topes de la ejecución (sin `--dry-run`)

- **Modelo**: `--model "$AUDITOR_MODEL"`, con `AUDITOR_MODEL` fijado a
  `sonnet` por defecto (se puede sobreescribir exportando la variable antes
  de llamar al script). Siempre se pasa explícito, nunca se deja que la CLI
  elija el modelo por defecto de la sesión. El valor solicitado queda en la
  columna `modelo_solicitado` de `ejecuciones_agente.csv` (distinta de
  `modelo`, que es el modelo que realmente usó la ejecución según la propia
  salida de `claude`).
- **Costo**: `--max-budget-usd 1.50` (1,50 USD por ejecución). Siempre se
  aplica.
- **Turnos**: la CLI `claude` instalada al escribir este script (ver
  `claude --version` en el registro de cada ejecución) **no tiene la
  bandera `--max-turns`** — no aparece en `claude --help`. El script lo
  detecta en tiempo de ejecución (`claude --help | grep -- --max-turns`): si
  existe, se usa `--max-turns 20`; si no, el único tope de turnos real queda
  dado por el costo y por el límite de tiempo de abajo. Qué tope se aplicó
  realmente queda registrado en la columna `tope_turnos_aplicado` de
  `datos/registro/ejecuciones_agente.csv`.
- **Tiempo**: 600 segundos. Este equipo no tiene `timeout` ni `gtimeout`
  instalados (`which timeout gtimeout` no encuentra nada), así que el límite
  se implementa con un watchdog en bash puro: un subproceso en segundo plano
  que espera 600 s y manda `SIGTERM` al proceso de `claude` si para entonces
  sigue vivo. Si `claude` termina antes, el watchdog se cancela.
- **Herramientas**: `--allowedTools Read,Grep,Glob` y
  `--disallowedTools Bash,Edit,Write,<reglas de independencia>` — la skill
  solo puede leer el repositorio, nunca modificarlo, y además tiene vedadas
  ciertas rutas de lectura (ver "Independencia del auditor" abajo).
- **Sesión**: `--no-session-persistence` (no se guarda nada para reanudar).

### Independencia del auditor: rutas de lectura vedadas

Para que el veredicto del agente salga solo de leer el código de
producción, y no se vea sesgado por saber de antemano qué ítems tienen
defectos conocidos, `orquestar.sh` agrega a `--disallowedTools` reglas
`Read(<glob>)` (sintaxis confirmada con `claude --help`, igual a la de
`--allowedTools`, p. ej. `"Bash(git *)"`) que bloquean:

| Regla | Por qué |
|---|---|
| `Read(./TPE/src/test/**)` | pruebas backend: usan `@Tag("defecto-conocido")` (ver `CLAUDE.md`) |
| `Read(./frontend/src/**/*.test.*)` | pruebas frontend: prefijan `[DEFECTO]` los casos con defecto conocido |
| `Read(./frontend/src/**/__tests__/**)` | mismo motivo, por si se usa esa convención a futuro |
| `Read(./datos/**)` | registros propios de esta fase 2: `ejecuciones.csv` (resultados por caso), `metricas.json`, ejecuciones previas del agente |
| `Read(./**/*.csv)` | cubre en particular `casos/casos.csv`, que trae una columna "Defecto relacionado (PACS)" por caso |
| `Read(./**/*.xlsx)` | instrumentos/informes de inspección humana, si alguna vez se llegaran a commitear al repo (hoy no hay ninguno) |

**Esto puede ser parcial.** `Grep` y `Glob` no tienen en esta versión del
CLI una forma equivalente de restringirlos por ruta dentro de
`--disallowedTools` (solo se encontraron ejemplos de patrones para
`Read`/`Edit`/`Bash`), así que el agente podría en teoría usar `Grep` para
buscar texto dentro de esas rutas aunque no pueda abrirlas con `Read`. Por
eso la skill (`.claude/skills/auditor-iso25010-seguridad/SKILL.md`) también
le indica explícitamente al agente, en prosa, que no lea pruebas
automatizadas, `datos/` ni documentos de inspección: las reglas de
`--disallowedTools` son la defensa dura, la instrucción de la skill cubre
lo que esas reglas no alcanzan a bloquear.

### La clave de API nunca toca disco

Sin `--dry-run`, el script pide la clave con `read -rs` (sin eco en pantalla)
y la pasa **solo como variable de entorno inline** al único comando
`claude -p` (`ANTHROPIC_API_KEY="$CLAVE_API" claude -p ...`), nunca como
argumento de la CLI ni con `export` global. Al terminar esa invocación hace
`unset` de la variable. Las pruebas en `scripts/tests/test_orquestar.py`
verifican con `grep` sobre todos los archivos generados que una clave de
prueba nunca queda escrita en ningún registro.

### Qué escribe y a dónde

- `datos/registro/crudo/<run_id>.json`: salida cruda tal cual la devolvió
  `claude -p --output-format json` (más `<run_id>.stderr.log` y, si el
  arreglo de veredictos no era válido, `<run_id>.parse-error.log`).
- `datos/registro/veredictos/<run_id>.json`: el arreglo de veredictos
  extraído del campo `"result"` de la salida de `claude`, tal cual lo
  devolvió el agente (sin filtrar, y sin la envoltura markdown si la traía;
  ver abajo).
- `datos/registro/ejecuciones_agente.csv`: una fila por ejecución (ver
  "Formato aceptado para `result`" y `registrar_ejecucion_agente.py` más
  abajo) con `run_id, skill, modelo_solicitado, modelo, version_claude,
  tope_turnos_aplicado, turnos, costo_usd, duracion_ms, veredictos_total,
  veredictos_validos, formato_estricto, reprocesado`. `modelo_solicitado` es
  el valor de `AUDITOR_MODEL` pasado a `--model`; `modelo` (el que
  realmente se usó), `turnos`, `costo_usd` y `duracion_ms` salen de los
  campos reales de la salida de `claude -p --output-format json`
  (`modelUsage`/`num_turns`/`total_cost_usd`/`duration_ms`), no de una
  medición propia del script. Alimenta **M12**.

Si el agente no devolvió un arreglo JSON válido en `"result"` (ni siquiera
envuelto en markdown), el script no reintenta por su cuenta: registra igual
la fila en el CSV (con `veredictos_total`/`veredictos_validos` en 0), guarda
el crudo y el log de error, y termina con código distinto de 0.

Luego llama, en este orden, a `validar_esquemas.py` (sobre todo `datos/`) y a
`verificar_evidencias.py <run_id>` (ver abajo), y adopta el código de salida
de `validar_esquemas.py` si fue distinto de 0, o si no el de
`verificar_evidencias.py`.

### Formato aceptado para `"result"`

La skill pide un arreglo JSON estricto (sin texto ni bloques de markdown
alrededor), pero en una ejecución real del 2026-12-01
(`20261201T171852_46362`, 9 veredictos, 0,45 USD, sin error) `claude`
devolvió igualmente el arreglo correcto envuelto en un único bloque
` ```json ... ``` `. `extraer_veredictos_claude.py` acepta esa única
envoltura (con o sin la etiqueta `json`) y la quita antes de parsear. Qué
pasó en cada ejecución queda registrado en la columna `formato_estricto`
del CSV: `true` si `"result"` ya empezaba con `[` y terminaba con `]` tal
cual, `false` si hubo que quitarle la envoltura (o si no se pudo parsear en
absoluto).

También se acepta el caso en que el agente agregue texto antes y/o después
de un bloque de código markdown (p. ej. anteponer una frase como
"Confirmado, con esta evidencia adicional:" antes del ` ```json `, como pasó
de verdad en la ronda 2 de la sesión `20261201T185250_64897` de
`orquestar_espejo.sh` y detuvo esa sesión): en ese caso se usa el **último**
bloque de código markdown del texto (si hubiera más de uno, los anteriores
se descartan) y se marca `texto_extra=true` (línea adicional que imprime
`extraer_veredictos_claude.py`, después de `formato_estricto`; no se agrega
columna nueva en `ejecuciones_agente.csv`). Si el texto **no** trae ningún
bloque de código markdown, se mantiene la regla anterior: un arreglo suelto
con texto alrededor (sin ninguna envoltura) sigue siendo inválido, no se
intenta "rescatar" nada más.

### `--reprocesar` y `registrar_ejecucion_agente.py`

`--reprocesar <run_id>` (ver arriba) vuelve a correr exactamente esta misma
interpretación sobre un `datos/registro/crudo/<run_id>.json` que ya existe
en disco, típicamente después de mejorar `extraer_veredictos_claude.py` (el
caso real que motivó esto: una ejecución con 9 veredictos válidos que
originalmente se había registrado con 0 por la envoltura markdown). No
invoca a `claude` en absoluto, así que no sabe qué `skill`,
`AUDITOR_MODEL`, versión de `claude` ni tope de turnos se usaron en la
ejecución original — esos cuatro datos no viven en el crudo, solo en la
fila del CSV de esa vez. Por eso la escritura del CSV pasa siempre por el
ayudante interno `registrar_ejecucion_agente.py`, que hace un *upsert* por
`run_id`: si ya hay una fila con esa `run_id`, la reemplaza en el lugar
(nunca la duplica) y, para esas cuatro columnas, si el valor que le llega
es una cadena vacía, lo completa con el de la fila anterior (o
`"desconocido"` si tampoco la hay); el resto de columnas (turnos, costo,
veredictos, `formato_estricto`) siempre sale fresco del crudo. Una
ejecución normal también pasa por este mismo ayudante (con `run_id` nueva,
así que siempre agrega en vez de reemplazar) y marca `reprocesado=false`.

El ayudante interno `extraer_veredictos_claude.py` (no pensado para
invocarse a mano) hace la interpretación de la salida de `claude` descrita
arriba; `scripts/tests/fakes/claude` es un ejecutable `claude` falso —no
llama a ninguna API— que usan las pruebas para ejercitar todo este flujo.

## `lib_orquestar.sh` — funciones comunes

No se ejecuta solo: lo importan con `source` tanto `orquestar.sh` como
`orquestar_espejo.sh`, para aplicar exactamente la misma política (armado
del prompt, modelo, topes de costo/turnos/tiempo, herramientas permitidas y
reglas de denegación de lectura de independencia del auditor) sin duplicar
código entre los dos. Expone `construir_prompt`, `detectar_tope_turnos`,
`construir_comando_claude` y `ejecutar_claude_con_watchdog` (ver los
comentarios del propio archivo para la firma de cada una).

## `orquestar_espejo.sh` — revisión espejo iterativa (A/B, hasta 3 rondas)

```bash
scripts/orquestar_espejo.sh --lista <ruta> [--rondas N] [--tope-total-usd USD] [--dry-run]
scripts/orquestar_espejo.sh --reanudar <sesion> [--rondas N] [--tope-total-usd USD] [--lista <ruta>] [--desde-ronda N] [--dry-run]
```

Dos ejecuciones independientes (A y B) de la misma skill sobre la misma
lista, con la misma política que `orquestar.sh` (vía `lib_orquestar.sh`).
Se comparan de forma determinista, sin red ni modelo
(`comparar_espejo.py`): un ítem **coincide** si el `resultado` es
exactamente igual y la diferencia de severidad es `<= 1` (umbral
documentado en `comparar_espejo.py`, parámetro `--umbral-severidad`). Los
ítems que no coinciden se reevalúan en la ronda siguiente (hasta
`--rondas`, 3 por defecto y máximo): a cada agente se le entrega su propio
veredicto anterior (rotulado "tu veredicto anterior") y el del otro revisor
("el otro revisor independiente concluyó"), redactado con una plantilla
fija sin LLM (`sesion_espejo.py preparar-ronda`, llamado una vez por rol:
el texto que recibe A y el que recibe B son distintos, cada uno con su
propio veredicto como "tu veredicto"; ninguno de los dos revela si es A o
B), y se le pide reexaminar el código y emitir un veredicto final (puede
mantener el suyo).

- `--rondas`: 1 a 3 (por defecto 3; un valor mayor se recorta a 3 con
  aviso).
- `--tope-total-usd`: tope de costo **acumulado de toda la sesión** (por
  defecto 4.00 USD; distinto del tope por ejecución, que sigue siendo 1.50
  USD como en `orquestar.sh`). Antes de lanzar cada ejecución de `claude -p`
  se suma `total_cost_usd` de todos los crudos ya generados en la sesión;
  si ya alcanzó el tope, no se lanza esa ejecución (ni el resto de la
  ronda) y los ítems que seguían pendientes quedan `sin_consenso` con
  `motivo_sin_consenso: "tope_costo"`.
- La clave de API se pide **una sola vez** con `read -rs` al principio de
  la sesión y se pasa, en cada una de las ejecuciones de `claude -p` que
  hagan falta, solo como variable de entorno inline (nunca con `export`
  global ni como argumento); se hace `unset` al terminar la última ronda.
- Si tras la última ronda posible un ítem sigue sin coincidir y no fue por
  tope de costo, queda `sin_consenso` con `motivo_sin_consenso:
  "sin_acuerdo_tras_rondas"`.

### Qué escribe y a dónde

- `datos/registro/crudo/<run_id>.json` y `datos/registro/veredictos/<run_id>.json`:
  igual que `orquestar.sh`, con `run_id = "<sesion>_ronda<N>_<A|B>"`.
- `datos/registro/espejo/<sesion>/ronda<N>.json`: un arreglo de
  `diferencia` (ver `esquemas/diferencia.schema.json`) por ronda, con los
  ítems comparados en esa ronda (`valor_a`/`valor_b` = el `resultado` de
  cada revisor; la severidad solo se usa para decidir `coincide`, no se
  guarda aparte: el esquema de `diferencia` no tiene un campo para eso).
- `datos/registro/espejo/<sesion>/consolidado.json`: el veredicto final por
  ítem (ver `esquemas/veredicto_final_espejo.schema.json`): `"coincide"`
  con el veredicto de A y la ronda en la que coincidieron, o
  `"sin_consenso"` con los veredictos de A y B y el motivo.
- `datos/registro/evidencias/espejo_<sesion>.json`: salida de
  `verificar_evidencias.py --entrada --salida` sobre el consolidado final
  (aplanado con `sesion_espejo.py extraer-veredictos-finales`): para los
  ítems `sin_consenso` se verifican **ambos** veredictos (A y B). Alimenta
  M11 igual que las evidencias de `orquestar.sh`.
- `datos/registro/espejo_sesiones.csv`: una fila por sesión con `sesion,
  rondas_usadas, items_total, items_coinciden_ronda1, items_consenso_final,
  items_sin_consenso, costo_total_usd`. Alimenta **M15** (desde los
  `consolidado.json`) y **M12** (costo, desde este CSV).

No escribe en `datos/registro/ejecuciones_agente.csv`: ese CSV es
por-skill para `orquestar.sh`; el costo de las sesiones de espejo se
contabiliza aparte en `espejo_sesiones.csv` para no mezclar ambas cuentas
en la misma columna de M12.

### `--reanudar <sesion>` — retomar una sesión que quedó a mitad de camino

Implementado en `scripts/reanudar_espejo.sh` (se `source`a desde
`orquestar_espejo.sh`, no se ejecuta solo). Pensado para el caso real que lo
motivó: una ronda de `orquestar_espejo.sh` se detiene porque uno de los dos
agentes devolvió el arreglo de veredictos con texto antes o después del
bloque ` ```json ` y el `extraer_veredictos_claude.py` de ese momento lo
rechazó (ver "Formato aceptado para `"result"`" arriba) — pero los crudos de
las ejecuciones que sí corrieron (`datos/registro/crudo/<sesion>_ronda<N>_<A|B>.json`)
siguen en disco, con el costo ya gastado.

```bash
scripts/orquestar_espejo.sh --reanudar 20261201T185250_64897 --dry-run
```

**Fase 1 (reconstrucción, determinista, sin red, corre siempre, con o sin
`--dry-run`):** para cada ronda, de la 1 en adelante, que ya tenga
guardados los dos crudos (A y B) de esa sesión, los vuelve a interpretar
con la versión **actual** de `extraer_veredictos_claude.py` (sin invocar a
`claude`), recalcula la diferencia de esa ronda (`comparar_espejo.py`,
sobreescribiendo `datos/registro/espejo/<sesion>/ronda<N>.json`) y
actualiza el estado interno de consenso (`sesion_espejo.py
registrar-ronda`). Se detiene en la primera ronda que no tenga los dos
crudos ya guardados (ahí es donde "se quedó" la sesión), o antes si ya no
quedan ítems pendientes. El costo acumulado de la sesión se recalcula
siempre como la suma de `total_cost_usd` de todos los crudos ya existentes,
nunca se asume.

Si una ronda con los dos crudos presentes sigue sin poder interpretarse
como un arreglo de veredictos válido (ni siquiera con el extractor actual),
el script **no reintenta por su cuenta** (misma política que
`orquestar.sh` sin `--reprocesar`): termina con un mensaje claro y código
distinto de 0; no relanza esa ejecución.

**`--lista`**: si no se pasa, se detecta sola — requiere que la ronda 1 de
la sesión esté completa, toma la unión de `id_item` de sus dos veredictos
(el universo completo siempre sale de la ronda 1, que corre sobre la lista
original entera) y busca, bajo `datos/listas/`, el único archivo cuyo
conjunto de `id_item` coincida exactamente. Si no hay una coincidencia
única (cero o más de una), el script termina pidiendo que se pase `--lista`
explícita.

**Fase 2 (continuación, solo si hace falta):** si tras la reconstrucción
quedan ítems pendientes y todavía hay rondas disponibles (`<= --rondas`) y
presupuesto (`< --tope-total-usd`, contando lo ya gastado), continúa
lanzando las rondas que falten exactamente igual que una sesión nueva, y al
final finaliza la sesión (consolidado, evidencias, validación de esquemas y
fila en `espejo_sesiones.csv`) igual que `orquestar_espejo.sh` sin
`--reanudar`. **Pide la clave de API una sola vez, y solo si de verdad hace
falta lanzar alguna ejecución nueva**; si la sesión se puede cerrar
únicamente con lo ya reconstruido (todo coincidió, o ya no quedan rondas o
presupuesto), no la pide.

**Con `--dry-run`**: la fase 1 (reconstrucción) corre igual — es
determinista y no llama a ninguna API —, pero **sin ningún efecto sobre el
disco**: no mueve crudos a `descartados/`, no escribe veredictos en
`datos/registro/veredictos/` ni (re)escribe
`datos/registro/espejo/<sesion>/ronda<N>.json`; todo eso se calcula igual,
pero sobre una carpeta temporal que se descarta al salir (ver "Historial de
defectos del orquestador" más abajo). La fase 2 tampoco se ejecuta: en vez
de lanzar algo, se imprime qué ronda haría falta a continuación (si hiciera
falta alguna), con el comando y **los dos prompts** (uno para A y otro para
B) exactos que se usarían, y la sesión **no** se finaliza (no se escribe
`consolidado.json` ni la fila de `espejo_sesiones.csv`). Sin pedir clave ni
llamar a nada, como el `--dry-run` de una sesión nueva.

### `--desde-ronda <N>` — descartar rondas de reexamen armadas con un prompt viejo

Solo válido junto con `--reanudar <sesion>`. Pensado para el defecto
corregido en esta misma versión (ver "Historial de defectos del
orquestador" más abajo): una sesión que ya corrió una o más rondas de
reexamen (ronda 2 o 3) con la plantilla vieja de `preparar-ronda` -donde A
y B recibían exactamente el mismo prompt- puede reanudarse descartando esas
rondas concretas sin perder el costo ya gastado ni tener que empezar de
cero desde la ronda 1.

```bash
scripts/orquestar_espejo.sh --reanudar 20261201T185250_64897 --desde-ronda 2 --dry-run
```

Durante la fase 1 (reconstrucción), la reconstrucción normal (reinterpretar
crudos, comparar, actualizar el estado de consenso) solo corre hasta la
ronda `N-1`. Para cada ronda `>= N` que ya tuviera guardados uno o los dos
crudos (`datos/registro/crudo/<sesion>_ronda<R>_<A|B>.json`):

- se **mueven** (no se borran) a `datos/registro/crudo/descartados/`, junto
  con un archivo `<run_id>.descartada` explicando el motivo;
- **no** se reinterpretan con `extraer_veredictos_claude.py`, no entran en
  `comparar_espejo.py` ni se registran en el estado de consenso: quedan
  fuera de la comparación y de `consolidado.json`;
- su `total_cost_usd` **sí** se suma al costo acumulado de la sesión contra
  `--tope-total-usd` (ese gasto ya ocurrió, no se regala).

La sesión continúa desde la ronda `N` con los ítems que seguían sin
coincidir al cierre de la ronda `N-1` (si `N=1`, equivale a descartar toda
ejecución previa de la sesión y repetir desde cero, conservando igual el
costo ya gastado en el acumulado). El resto del comportamiento (fase 2,
pedido de clave una sola vez y solo si hace falta) es idéntico a
`--reanudar` sin `--desde-ronda`. Con `--dry-run`, en cambio, **no se mueve
ningún crudo**: se imprime igual qué crudos se descartarían (y su costo
sigue contando contra `--tope-total-usd`, ver "Historial de defectos del
orquestador"), pero `datos/registro/crudo/descartados/` solo se crea y se
llena en una ejecución real.

### `sesion_espejo.py` y `comparar_espejo.py` (ayudantes internos)

No invocan a `claude` ni a ninguna API. `comparar_espejo.py <sesion>
<ronda> <veredictos_a.json> <veredictos_b.json> [--items ...]
[--umbral-severidad N] [--salida-dir <dir>]` escribe `ronda<N>.json` (bajo
`datos/registro/espejo/<sesion>/`, o bajo `<dir>` si se pasa
`--salida-dir`; usado por `--dry-run` de `--reanudar` para no tocar
`datos/registro/`) e imprime, en la última línea de stdout, el arreglo JSON
de `id_item` que no coincidieron (lo consume `orquestar_espejo.sh` para
armar la ronda siguiente).
`sesion_espejo.py` lleva, en un `estado.json` de un directorio temporal (no
se commitea, no vive bajo `datos/`), los veredictos de A y B por ítem y en
qué ronda coincidió cada uno, con tres subcomandos (`preparar-ronda`,
`registrar-ronda`, `finalizar`) más `extraer-veredictos-finales` y
`registrar-sesion-csv` (ver el docstring del archivo para cada uno).
`preparar-ronda` recibe un `<rol>` (`A` o `B`, interno del script) y hay que
llamarlo una vez por rol para armar la ronda completa: a partir de la ronda
2, el enunciado que arma para `A` y el que arma para `B` son distintos
(cada uno ve su propio veredicto anterior como "tu veredicto" y el del otro
como "el otro revisor"), y ninguno de los dos menciona a qué rol
corresponde.

## `verificar_evidencias.py`

```bash
python3 scripts/verificar_evidencias.py <run_id>
python3 scripts/verificar_evidencias.py --entrada <veredictos.json> --salida <evidencias.json>
```

La segunda forma (usada por `orquestar_espejo.sh` sobre el consolidado
final de una sesión) se salta la convención de carpetas por `run_id`: lee
el arreglo de veredictos de la ruta que se le pase y escribe el arreglo de
`afirmacion_auditada` en la ruta de salida que se le pase, con las mismas
reglas de verificación de abajo.

Lee `datos/registro/veredictos/<run_id>.json` y, para cada veredicto con
`evidencia_ref` (los `no_aplica` pueden no traerla y se omiten: no hay nada
que verificar), comprueba de forma determinista y sin red:

1. que el archivo referenciado existe dentro del repositorio (no se permite
   `../` hacia afuera),
2. que el número de línea (o el inicio del rango `N-M`) está dentro del
   archivo,
3. que esa línea no está vacía.

Escribe `datos/registro/evidencias/<run_id>.json` (arreglo de
`afirmacion_auditada`, cada una con `verificable: true/false`) e imprime el
porcentaje sin evidencia verificable. Alimenta **M11**. Termina con código
distinto de 0 solo si el archivo de entrada no existe o no es JSON válido;
encontrar evidencia no verificable no es un error del script, es justamente
lo que reporta.

## `comparar_con_referencia.py`

```bash
python3 scripts/comparar_con_referencia.py <run_id> [ruta_referencia.csv]
python3 scripts/comparar_con_referencia.py --sesion <sesion> [ruta_referencia.csv]
```

Compara, de forma determinista y sin red, los veredictos de una ejecución
(`datos/registro/veredictos/<run_id>.json`) contra una referencia externa en
CSV con columnas `id_item,resultado_ref,severidad_ref` (por defecto
`datos/referencia/inspeccion_confidencialidad.csv`).

**`--sesion <sesion>`**: compara en cambio el consolidado final de una
sesión de `orquestar_espejo.sh`
(`datos/registro/espejo/<sesion>/consolidado.json`) contra la misma
referencia, con los mismos indicadores. Por cada ítem `coincide` usa el
`veredicto` (el de A); por cada ítem `sin_consenso` usa `veredicto_a` (A y B
discreparon — se elige A por convención, igual que el propio
`veredicto_final_espejo.schema.json` cuando sí coinciden). Escribe
`datos/registro/comparaciones/espejo_<sesion>.json` (en vez de
`<run_id>.json`), con `run_id` = `<sesion>` dentro del JSON.

### `datos/referencia/inspeccion_confidencialidad.csv`

Generado a mano (con un script puntual, no versionado) desde la hoja
"Inspección por ítem" de `Inspeccion_Seguridad_G13.xlsx` (el instrumento de
inspección de la fase 1 de este mismo proyecto), solo para los 9 ítems de
Confidencialidad y solo con `id_item`, `resultado_ref` (mapeado de la
escala del instrumento: C→`cumple`, P→`parcial`, NC→`no_cumple`) y
`severidad_ref`. **No** trae ninguna otra columna de la inspección (ni
evidencia, ni comentarios, ni la categoría del defecto).

Esta referencia está deliberadamente fuera del alcance de lectura del
agente auditor: vive bajo `datos/` y es un `.csv`, así que las reglas
`Read(./datos/**)` y `Read(./**/*.csv)` de `scripts/orquestar.sh` (ver
"Independencia del auditor" más arriba) ya la bloquean sin necesidad de
ninguna regla nueva — se confirmó revisando que ambos patrones cubren esta
ruta.

**Importante sobre qué es esta referencia:** no es una inspección humana
independiente. Es la inspección de la fase 1 de este mismo Grupo 13, cuyo
inspector principal declarado también fue una IA (Claude) y cuyos
resultados aprobó el equipo (ver el informe de esa inspección). Por eso
`comparar_con_referencia.py` siempre incluye un campo `origen_referencia`
con ese texto en la salida: una alta concordancia no demuestra que el
auditor acierte frente a una inspección humana, solo que coincide (o no)
con un primer intento asistido por IA.

### Qué calcula y qué escribe

Escribe `datos/registro/comparaciones/<run_id>.json` (ver
`comparacion.schema.json`) con:

- **`concordancia_exacta`**: coincidencia en los tres niveles (`cumple` /
  `parcial` / `no_cumple`). Un veredicto `no_aplica`, `no_determinable`, o
  un ítem de la referencia sin veredicto correspondiente, nunca cuenta como
  coincidencia (no son ninguno de los tres niveles comparables).
- **`concordancia_binaria`**: coincidencia tratando "cumple" contra "no
  cumple del todo", donde `parcial` cuenta del lado de "no cumple del
  todo" junto con `no_cumple`. Mismo criterio para `no_aplica` /
  `no_determinable` / ausente.
- **`diferencia_media_severidad`**: promedio de la diferencia absoluta de
  severidad, solo en los ítems donde **ambos** ven un problema (`parcial` o
  `no_cumple` a la vez en la referencia y en el veredicto); `null` si
  ningún ítem cumple esa condición. `items_con_problema_en_ambos` es el
  tamaño de esa muestra.
- **`discrepancias`**: un objeto por cada ítem donde el veredicto no
  coincide exactamente con la referencia (incluye los que coinciden en la
  escala binaria pero no en la de tres niveles).

Alimenta **M14** (ver `calcular_metricas.py`): `sin_dato` si todavía no
existe ninguna comparación.

Termina con código distinto de 0 (con un mensaje claro) solo si falta el
archivo de veredictos de esa `run_id` (o el consolidado de esa `sesion`, con
`--sesion`) o el CSV de referencia; no es un error que la concordancia salga
baja, eso es justamente lo que reporta.

### `generar_resumen_corrida_vs_espejo.py`

```bash
python3 scripts/generar_resumen_corrida_vs_espejo.py <run_id> <sesion>
```

Arma `datos/registro/comparaciones/resumen_corrida_vs_espejo.json`: costo en
USD, concordancia exacta, concordancia binaria y diferencia media de
severidad de una corrida simple de `orquestar.sh` (`<run_id>`, costo desde
`ejecuciones_agente.csv`) y de una sesión de `orquestar_espejo.sh`
(`<sesion>`, costo desde `espejo_sesiones.csv`), lado a lado con los mismos
cuatro campos en cada bloque. Requiere que ya existan
`datos/registro/comparaciones/<run_id>.json` y
`datos/registro/comparaciones/espejo_<sesion>.json` (correr primero
`comparar_con_referencia.py` en sus dos formas). No decide ni afirma cuál de
las dos es mejor, solo expone los números.

Esta salida **no** es un objeto `comparacion` (trae dos bloques en vez de
los campos de `comparacion.schema.json`), así que
`registro/comparaciones/resumen_corrida_vs_espejo.json` está en la lista de
exclusiones de `validar_esquemas.py` igual que `datos/validacion.json`.

## `validar_esquemas.py`

Recorre `datos/**/*.json` y valida cada archivo contra el esquema que le
corresponde.

```bash
python3 scripts/validar_esquemas.py
```

Termina con código de salida **1** si algún archivo es inválido (útil para
CI), y **0** si todos son válidos. Imprime un resumen y el detalle de cada
error, y además escribe `datos/validacion.json` con:

```json
{ "total": 0, "validos": 0, "invalidos": 0, "porcentaje_valido": 0.0 }
```

Este archivo alimenta la métrica **M10**.

### El enum `resultado` de `veredicto.schema.json`

`cumple`, `parcial`, `no_cumple`, `no_aplica`, `no_determinable`. `parcial`
se alinea con la escala **C/P/NC** (cumple / cumple parcialmente / no
cumple) del instrumento de inspección humana de este proyecto: el
mecanismo existe pero cubre solo parte del alcance del ítem, o tiene una
salvedad. La `severidad` (1 a 5) se asigna con la misma escala tanto para
`parcial` como para `no_cumple` (ver `.claude/skills/auditor-iso25010-seguridad/SKILL.md`
para la escala con ejemplos); solo `no_aplica` puede omitir
`evidencia_ref`, igual que antes.

### Convención carpeta ⇄ tipo ⇄ esquema

| Carpeta              | `tipo`               | Esquema                              |
|-----------------------|----------------------|---------------------------------------|
| `datos/veredictos/`    | `veredicto`          | `esquemas/veredicto.schema.json`       |
| `datos/afirmaciones/`  | `afirmacion_auditada`| `esquemas/afirmacion_auditada.schema.json` |
| `datos/diferencias/`   | `diferencia`         | `esquemas/diferencia.schema.json`      |
| `datos/registro/` (hijos directos) | `revision_humana` | `esquemas/revision_humana.schema.json` |
| `datos/registro/veredictos/` | `veredicto` | `esquemas/veredicto.schema.json` (salida de `orquestar.sh`) |
| `datos/registro/evidencias/` | `afirmacion_auditada` | `esquemas/afirmacion_auditada.schema.json` (salida de `verificar_evidencias.py`) |
| `datos/registro/comparaciones/` | `comparacion` | `esquemas/comparacion.schema.json` (salida de `comparar_con_referencia.py`) |
| `datos/metricas.json`  | `metrica` (archivo único, arreglo) | `esquemas/metrica.schema.json` |

Un archivo puede ser un objeto único o un arreglo de objetos del mismo tipo
(como `datos/metricas.json` o `datos/registro/veredictos/<run_id>.json`); en
ambos casos cada objeto se valida por separado.

Cualquier otro `*.json` bajo `datos/` que no esté en una de esas carpetas debe
declarar un campo `"tipo"` con uno de los valores de la tabla; si la carpeta y
el campo `"tipo"` no coinciden, el archivo se marca inválido.

Excluidos de la validación: `datos/validacion.json` (es la salida de este
mismo script), todo lo que esté bajo `datos/fuentes/` (copias de fuentes
externas sin esquema propio, p. ej. el escaneo SCA de Datadog),
`datos/registro/crudo/` (salida cruda sin procesar de `claude -p`, no tiene
esquema propio y nunca se commitea, ver `.gitignore`) y `datos/listas/`
(listas de ítems de entrada para una skill de auditoría, p. ej.
`datos/listas/iso25010_confidencialidad.json`: son entrada, no salida, y no
tienen esquema propio — no se intenta validarlas como un arreglo de
veredictos ni de ninguna otra cosa).

## `registrar_revision.py` — revisión humana de una salida de IA

```bash
python3 scripts/registrar_revision.py <id_salida> aprueba [--revisor <nombre>]
python3 scripts/registrar_revision.py <id_salida> rechaza <motivo> [--revisor <nombre>]
python3 scripts/registrar_revision.py   # modo interactivo
```

Registra, en `datos/registro/revisiones.csv`, la decisión de una persona
revisora sobre una salida generada por un agente de IA (un `id_item` de un
veredicto, el `id_salida` de un consolidado de espejo, etc.). `<motivo>` es
obligatorio si `decision=rechaza` y debe ser uno de
`esquemas/catalogos.json#/$defs/motivo_rechazo` (`sin_evidencia`,
`evidencia_incorrecta`, `alucinacion`, `fuera_de_alcance`, `formato`); se
ignora si `decision=aprueba`. `--revisor <nombre>` es opcional (en modo
interactivo se pregunta y puede dejarse en blanco): una fila sin `revisor`
sigue siendo válida, para no invalidar filas registradas antes de este
campo. Cada fila se valida contra
`esquemas/revision_humana.schema.json` antes de escribirse: si no es
válida, no se modifica el CSV y el script termina con código distinto de
0. Alimenta **M9** (tasa de rechazo).

## `calcular_metricas.py`

```bash
python3 scripts/calcular_metricas.py
```

Lee (si existen) y escribe `datos/metricas.json` (validado contra
`metrica.schema.json`, un elemento por métrica):

| Fuente leída | Métrica(s) | Notas |
|---|---|---|
| `datos/ejecuciones.csv` | **M1** (tasa de aprobación: casos `pasa` / total × 100) | |
| `datos/ejecuciones.csv` | **M5** (promedio de intentos de los casos corregidos) | El CSV actual no registra un resultado "corregido" ni número de intentos, así que hoy siempre sale `sin_dato` |
| `TPE/target/site/jacoco/jacoco.xml` | **M2** backend (instrucciones y ramas) | Generarlo con `cd TPE && ./mvnw verify` (o `./mvnw jacoco:report` si ya corriste los tests) |
| `frontend/coverage/coverage-summary.json` | **M2** frontend (instrucciones y ramas) | Este reporter no está en el `test:ci` por defecto de CRA; generarlo con `cd frontend && CI=true ./node_modules/.bin/react-scripts test --watchAll=false --coverage --coverageReporters=json --coverageReporters=lcov --coverageReporters=clover --coverageReporters=text --coverageReporters=json-summary` |
| `datos/fuentes/dd-scan2.json` | **M13** (hallazgos SCA con severidad `CRITICAL` o `HIGH`) | Copia manual y revisada de un escaneo de Datadog; ver más abajo |
| `datos/validacion.json` | **M10** (`porcentaje_valido`, tal cual lo escribe `validar_esquemas.py`) | Sale de correr `python3 scripts/validar_esquemas.py` primero |
| `datos/registro/evidencias/*.json` | **M11** (porcentaje de afirmaciones sin evidencia verificable, agregado sobre todas las ejecuciones) | Sale de correr `scripts/verificar_evidencias.py <run_id>` (lo hace `orquestar.sh` automáticamente) |
| `datos/registro/ejecuciones_agente.csv` | **M12** (suma de `costo_usd` por skill; una entrada de métrica por skill distinta, distinguidas por `unidad`) | Sale de correr `scripts/orquestar.sh` |
| `datos/registro/comparaciones/*.json` | **M14** (concordancia exacta, concordancia binaria y diferencia media de severidad, agregadas sobre todas las comparaciones; tres entradas por `unidad`) | Sale de correr `scripts/comparar_con_referencia.py <run_id>` |
| `datos/registro/revisiones.csv` | **M9** (tasa de rechazo: filas `rechaza` / total × 100) | Sale de correr `scripts/registrar_revision.py` |
| `datos/registro/espejo_sesiones.csv` | **M12** (costo_usd_espejo: suma de `costo_total_usd` de todas las sesiones) | Sale de correr `scripts/orquestar_espejo.sh` |
| `datos/registro/espejo/*/consolidado.json` | **M15** (promedio de rondas hasta coincidir, sobre los ítems `coincide`; conteo de ítems `sin_consenso`; dos entradas por `unidad`) | Sale de correr `scripts/orquestar_espejo.sh` |

Las métricas **M3, M4, M6, M7, M8, M16** no tienen fuente de datos todavía
en el repo: se escriben con `estado: "sin_dato"` y `valor: null`. No se
inventan valores.

### `datos/fuentes/dd-scan2.json`

Es una copia manual de un escaneo SCA/SAST/IaC/secrets de Datadog generado
fuera de este repo. **Antes de copiar o actualizar este archivo**, revisar con
`grep` que no contenga valores que parezcan claves, tokens o secretos; si los
hay, detenerse y avisar antes de commitear.

### Métrica M2 con varios submódulos

`metrica.schema.json` modela una métrica como un valor escalar (`valor`), no
como un objeto. Como M2 tiene cuatro números (instrucciones/ramas ×
backend/frontend), se escriben **cuatro entradas** con `"id": "M2"`,
distinguidas por el campo `"unidad"`:
`porcentaje_instrucciones_backend`, `porcentaje_ramas_backend`,
`porcentaje_instrucciones_frontend`, `porcentaje_ramas_frontend`.

Por la misma razón, **M12** se escribe como una entrada por skill distinta
que aparezca en `ejecuciones_agente.csv`, con `unidad` =
`costo_usd_<nombre_de_la_skill>` (p. ej. `costo_usd_auditor-iso25010-seguridad`).

**M14** siempre se escribe como tres entradas, una por `unidad`:
`concordancia_exacta_porcentaje`, `concordancia_binaria_porcentaje` y
`diferencia_media_severidad`. Cada una agrega (suma de coincidencias/total,
o promedio ponderado por `items_con_problema_en_ambos`) sobre **todas** las
comparaciones existentes en `datos/registro/comparaciones/`, no solo la más
reciente.

### Determinismo (sin fechas)

Para que ejecutar el script dos veces con la misma entrada produzca el mismo
archivo byte a byte, **no se usa ninguna fecha ni hora**. En su lugar, cada
`"fuente"` incluye el sha256 del archivo leído:

```
"fuente": ["datos/ejecuciones.csv#sha256:<hex>"]
```

El JSON de salida se escribe con claves ordenadas (`sort_keys=True`) e
indentación fija.

## Pruebas (`scripts/tests/`)

```bash
python3 -m pytest scripts/tests/ -v
```

Incluye, con datos de ejemplo mínimos (fixtures, sin tocar los datos reales
del repo):

- una prueba por métrica calculada (M1, M2 backend/frontend, M10, M11, M12, M13, M14),
- una prueba de que `datos/listas/` se excluye de `validar_esquemas.py`
  (regresión directa de un defecto real: al generalizar el soporte de
  "archivo = arreglo", el validador llegó a marcar inválidos los ítems de
  `datos/listas/iso25010_confidencialidad.json`),
- una prueba de que las métricas sin fuente quedan `sin_dato`,
- una prueba de que ejecutar `calcular_metricas.py` dos veces produce un
  archivo idéntico byte a byte,
- pruebas de que un JSON inválido (o con un `motivo` fuera del catálogo, o un
  `resultado: "no_determinable"` sin `evidencia_ref`) hace que
  `validar_esquemas.py` termine con código 1,
- pruebas de `verificar_evidencias.py` con evidencia válida, archivo
  inexistente, línea fuera de rango y línea vacía,
- pruebas de extremo a extremo de `orquestar.sh` (`test_orquestar.py`) con un
  ejecutable `claude` falso en `scripts/tests/fakes/claude` (no llama a
  ninguna API ni usa IA; solo imprime un JSON fijo con la forma real de
  `claude -p --output-format json`). Cubren: `--dry-run` no pide clave ni
  escribe nada, y muestra el modelo (`--model`, con `AUDITOR_MODEL` por
  defecto o sobreescrito) y las reglas de denegación de lectura; detección
  de ausencia de `--max-turns`; caso válido de punta a punta (veredictos,
  validación, evidencias y fila en el CSV, con `formato_estricto=true`);
  `"result"` envuelto en un único bloque de código markdown (se acepta,
  `formato_estricto=false`); texto antes o después del arreglo (sigue
  siendo inválido aunque no haya envoltura); salida de `claude` sin JSON
  válido (código de salida distinto de 0, sin reintentos); evidencia que
  apunta a un archivo inexistente; evidencia con línea fuera de rango; que
  una clave de API de prueba nunca aparece en ningún archivo generado
  (`crudo/`, `veredictos/`, `evidencias/`, el CSV, ni stdout/stderr); y
  `--reprocesar`: falla con mensaje claro si el crudo no existe, nunca pide
  clave ni invoca a `claude` (se verifica con un `claude` "veneno" que
  termina con código 99 si algo llega a invocarlo), y reprocesar la misma
  `run_id` dos veces no duplica la fila en el CSV.
- pruebas de `comparar_con_referencia.py` (`test_comparar_con_referencia.py`,
  sin tocar `datos/referencia/inspeccion_confidencialidad.csv` real): 100%
  de concordancia cuando todo coincide; `parcial` cuenta como "no cumple del
  todo" en la concordancia binaria aunque no coincida en la exacta;
  `no_determinable` nunca cuenta como coincidencia; la diferencia media de
  severidad solo se calcula sobre los ítems donde ambos ven un problema (y
  da `null` si no hay ninguno); un ítem de la referencia sin veredicto
  correspondiente queda como discrepancia; falla con mensaje claro si falta
  el veredicto o la referencia; y acepta una ruta de referencia explícita.
- pruebas de extremo a extremo de `orquestar_espejo.sh`
  (`test_orquestar_espejo.py`), con el mismo `claude` falso pero en su modo
  de cola (`FAKE_CLAUDE_RESULT_QUEUE_DIR`, necesario porque este script
  invoca a `claude` varias veces en un mismo proceso): `--dry-run`; A y B
  coinciden en la ronda 1; discrepan y convergen en la ronda 2; no
  convergen tras la ronda 3 y quedan `sin_consenso` con motivo
  `sin_acuerdo_tras_rondas`; se alcanza `--tope-total-usd` y los ítems
  pendientes quedan `sin_consenso` con motivo `tope_costo` sin lanzar más
  ejecuciones; y que la clave de API nunca aparece en ningún archivo
  generado.
- pruebas de `--reanudar <sesion>` (mismo archivo, crudos de una "sesión
  anterior" escritos directamente en disco, sin pasar por el `claude`
  falso): reanudar después de un fallo de extracción real (texto antes del
  bloque ` ```json `) — el crudo se reextrae con el extractor actual y la
  sesión converge sin lanzar nada nuevo; que en ese caso no se pide
  ninguna clave (se corre sin entrada por stdin: si el script intentara
  `read -rs`, el subproceso se quedaría esperando y la prueba fallaría por
  timeout); `--dry-run` reconstruyendo la ronda 1 y mostrando la ronda 2
  que haría falta, sin pedir clave y sin finalizar la sesión; el tope de
  costo contando lo ya gastado en los crudos existentes de la sesión (no
  solo lo que se gaste de ahí en adelante), dejando el ítem `sin_consenso`
  con motivo `tope_costo`; y que, cuando sí hace falta lanzar la ronda que
  falta (con el `claude` falso), la clave de API tampoco aparece en ningún
  archivo generado; y pruebas de `--desde-ronda <N>`: descarta (sin borrar,
  contando el costo) los crudos de ronda >= N de una sesión previa y
  continúa desde la ronda N con los ítems pendientes al cierre de N-1; y
  que `--desde-ronda` sin `--reanudar` es un error.
- pruebas unitarias de `sesion_espejo.py preparar-ronda`
  (`test_sesion_espejo.py`) — regresión directa del defecto documentado en
  "Historial de defectos del orquestador" más abajo: el prompt armado para
  `A` y el armado para `B` son distintos y cada uno trae su propio
  veredicto anterior como "tu veredicto" (nunca el del otro rol); ninguno
  de los dos contiene la cadena "revisor A" ni "revisor B"; en la ronda 1
  ambos son idénticos (no hay veredicto previo que distinga); y el
  enunciado siempre termina con el recordatorio de formato.
- pruebas de `extraer_veredictos_claude.py` (`test_extraer_veredictos_claude.py`,
  unidad sobre `desenvolver_resultado` y de punta a punta sobre `main()`):
  arreglo estricto; envoltura única de bloque de código sin texto
  alrededor; texto antes del bloque; texto después del bloque (en ambos
  casos `texto_extra=true`); dos bloques de código (se usa el último); y
  texto alrededor de un arreglo suelto sin ningún bloque de código, que
  sigue siendo inválido.
- pruebas de `registrar_revision.py` (`test_registrar_revision.py`):
  aprobación sin motivo, rechazo con motivo del catálogo, rechazo sin
  motivo (falla), rechazo con motivo fuera del catálogo (falla), y que dos
  registros sucesivos no duplican ni pisan filas en el CSV.

## Cómo agregar una métrica nueva

1. Si la métrica necesita un dato que hoy no existe en el repo, **no
   inventarlo**: dejarla como `metrica_sin_dato("MXX")` hasta tener la fuente
   real.
2. Si ya hay una fuente real:
   - agregar una constante de ruta junto a las demás (p. ej. `MI_FUENTE`),
   - calcular el valor en una función pequeña y agregar el resultado a
     `resultados` en `main()` con `metrica("MXX", valor, "unidad", [fuente_de(MI_FUENTE)], "calculada")`,
   - quitar su id de `METRICAS_SIN_FUENTE`.
3. Agregar al menos una prueba en `scripts/tests/test_calcular_metricas.py`
   con un fixture mínimo para esa fuente.
4. Correr `python3 scripts/calcular_metricas.py` y luego
   `python3 scripts/validar_esquemas.py` para confirmar que la salida sigue
   siendo válida.

## Historial de defectos del orquestador

### Prompt de reexamen compartido entre A y B (rondas 2/3 de `orquestar_espejo.sh`)

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`.

**Síntoma:** en una sesión real (`20261201T185250_64897`) los veredictos de
A y B aparecían cruzados en el ítem `CONF-Z3-2` tras una ronda de reexamen.

**Causa raíz:** en `scripts/sesion_espejo.py`, `preparar-ronda` armaba **una
sola** lista de ítems (y un solo prompt) que se usaba para lanzar tanto la
ejecución de A como la de B. En rondas 2 y 3, la plantilla de reexamen
(`PLANTILLA_REEVALUACION`) siempre escribía:

> "Tu veredicto anterior fue: \<el de A>... El otro revisor independiente
> concluyó: \<el de B>..."

seguido de una nota aclaratoria: *"'tu veredicto anterior' arriba es el del
revisor A; el 'otro revisor' es B"*. Como ese mismo texto se le entregaba
también a B, B recibía el veredicto de A presentado explícitamente como "tu
veredicto anterior" — exactamente lo opuesto de lo que debía ver — y
además se le decía, sin ambigüedad, que ese veredicto ajeno era "el del
revisor A" (su propio rol quedaba expuesto y mal etiquetado a la vez).
`orquestar_espejo.sh` reforzaba el defecto: construía un único
`PROMPT_RONDA` por ronda y lo reutilizaba para los dos roles del bucle `for
ROL in A B`.

**Corrección:**

- `sesion_espejo.py preparar-ronda` ahora recibe un `<rol>` (`A`/`B`)
  obligatorio y arma el prompt correspondiente **a ese rol**: "tu veredicto
  anterior" es siempre el del propio rol, "el otro revisor" es siempre el
  del rol contrario. Se eliminó por completo la nota aclaratoria que
  mencionaba "revisor A"/"revisor B"; el prompt nunca revela a quién se le
  está hablando.
- `orquestar_espejo.sh` y `scripts/reanudar_espejo.sh` llaman a
  `preparar-ronda` **dos veces** por ronda (una por rol) y arman dos
  prompts (`PROMPT_RONDA_A`, `PROMPT_RONDA_B`), uno para cada ejecución de
  `claude -p` del bucle `for ROL in A B`. El modo `--dry-run` (de una
  sesión nueva y de `--reanudar`) imprime ambos prompts por separado.
- Se agregó `--reanudar <sesion> --desde-ronda <N>` para poder re-lanzar,
  sin perder el costo ya contabilizado, las rondas de reexamen de una
  sesión que corrió con la plantilla vieja: descarta (mueve a
  `datos/registro/crudo/descartados/`, sin borrar) los crudos de ronda `>=
  N`, cuenta igual su costo contra `--tope-total-usd`, y continúa desde la
  ronda `N` con los ítems pendientes al cierre de la ronda `N-1`.

**Pruebas de regresión:** `scripts/tests/test_sesion_espejo.py` (prompts
distintos por rol, ninguno revela "revisor A"/"revisor B") y los casos de
`--desde-ronda` en `scripts/tests/test_orquestar_espejo.py`.

**Sesiones afectadas:** cualquier sesión de `datos/registro/espejo/` que
haya tenido una ronda 2 o 3 antes de esta corrección debe revisarse a mano;
`20261201T185250_64897` es el caso conocido que motivó el hallazgo. No se
reprocesaron automáticamente: `--desde-ronda` existe para quien decida
hacerlo, pero no se corrió contra datos reales como parte de este arreglo.

### Costo acumulado de la sesión no contaba los crudos descartados (`--reanudar`)

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`, al
revisar el caso de uso previsto para `--desde-ronda` (descartar la ronda 2
"vieja" de la sesión `20261201T185250_64897` y reanudar).

**Síntoma:** el costo acumulado reportado por `--reanudar` (y el que
termina en `espejo_sesiones.csv`, y por tanto en `costo_usd_espejo` de M12
en `calcular_metricas.py`) solo sumaba `total_cost_usd` de los crudos que
seguían presentes en `datos/registro/crudo/<sesion>_ronda<N>_<A|B>.json` en
ese momento. Para `20261201T185250_64897` (ronda 1: 1,364 USD; ronda 2,
descartada por `--desde-ronda 2`: 0,405 USD; total real 1,77 USD), una
reanudación ya daba el valor correcto la primera vez (porque el `mv` a
`descartados/` ocurre dentro de la misma invocación, después de sumar), pero
**una segunda reanudación de la misma sesión** recalculaba el acumulado
desde cero y, como la ronda 2 ya vivía en `crudo/descartados/` (movida por
la reanudación anterior) y no en `crudo/`, su costo quedaba fuera de la
cuenta: el acumulado bajaba de 1,77 a 1,364 USD, pese a que ese dinero ya se
había gastado. Dicho de otro modo: el costo acumulado dependía de *dónde*
estaba guardado el crudo en el momento de preguntar, no de si la sesión lo
había gastado alguna vez.

**Causa raíz:** `scripts/reanudar_espejo.sh` calculaba `COSTO_ACUMULADO`
sumando, en bash, el costo de cada ronda reconstruida desde `crudo/` (fase
1) más el de cada crudo que el propio bucle de `--desde-ronda` encontraba
*todavía en* `crudo/` justo antes de moverlo a `descartados/`. Si una
reanudación anterior ya había hecho ese `mv`, el crudo ya no estaba en
`crudo/` para que ese bucle lo contara, y tampoco se buscaba en
`crudo/descartados/` en ningún otro punto del script.

**Corrección:**

- Se agregó `scripts/sesion_espejo.py costo-sesion <crudo_dir> <sesion>`:
  suma `total_cost_usd` de todos los crudos `<sesion>_ronda<N>_<A|B>.json`
  de la sesión, buscando tanto en `<crudo_dir>` como en
  `<crudo_dir>/descartados/`, sin importar en cuál de los dos esté el
  archivo en este momento.
- `scripts/reanudar_espejo.sh` ahora calcula `COSTO_ACUMULADO` **una sola
  vez**, al principio de la fase 1, llamando a ese subcomando; se eliminó
  la suma incremental que hacían por separado el bucle de reconstrucción y
  el bucle de `--desde-ronda` (ese costo ya queda contado por
  `costo-sesion` antes de que el `mv` ocurra, así que no hay que volver a
  sumarlo al moverlo).
- El resultado es el mismo sin importar cuántas veces se reanude la sesión
  ni en qué carpeta (`crudo/` o `crudo/descartados/`) esté guardado cada
  crudo en ese momento.

**Pruebas de regresión:** `test_costo_acumulado_cuenta_los_crudos_ya_descartados`
y `test_reanudar_dos_veces_no_cambia_el_costo_acumulado` en
`scripts/tests/test_orquestar_espejo.py`.

### `--dry-run` de `--reanudar` movía y escribía archivos reales

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`, al
revisar en equipo la salida de
`scripts/orquestar_espejo.sh --reanudar 20261201T185250_64897 --desde-ronda 2 --dry-run`
antes de recomendar su uso: se esperaba que `--dry-run` fuera puramente de
lectura (solo calcula e imprime qué haría), pero al inspeccionar
`datos/registro/` después de correrlo aparecían archivos nuevos y
`datos/registro/crudo/descartados/` ya tenía los crudos de la ronda 2
movidos, pese al `--dry-run`.

**Causa raíz:** en `scripts/reanudar_espejo.sh`, la fase 1 (reconstrucción)
está documentada como "determinista, sin red, siempre corre, con o sin
`--dry-run`" — y en efecto siempre corría, pero escribiendo directamente en
las rutas reales:

- `mkdir -p "$ESPEJO_DIR/$SESION"` se ejecutaba sin condición alguna, antes
  de siquiera mirar `$DRY_RUN`;
- cada ronda reconstruida llamaba a `extraer_veredictos_claude.py` con
  `$VEREDICTOS_DIR` (real) como carpeta de salida, y a `comparar_espejo.py`
  (que no aceptaba otra carpeta de salida: siempre escribía bajo
  `datos/registro/espejo/<sesion>/`);
- el bloque de detección automática de la lista original (cuando no se pasa
  `--lista`) hacía lo mismo para reextraer la ronda 1;
- el bucle de `--desde-ronda <N>` hacía `mkdir -p
  datos/registro/crudo/descartados/`, `mv` de los crudos y escribía el
  `.descartada` correspondiente, también sin mirar `$DRY_RUN`.

Ninguno de estos pasos estaba protegido por `if [[ "$DRY_RUN" -eq 1 ]];
then ... fi`: el flag solo se usaba más abajo, para decidir si imprimir el
resumen y salir (fase 1) o seguir a la fase 2 (lanzar ejecuciones nuevas).
Es decir, "no llama a la API" sí se cumplía, pero "no tiene efectos" no.

**Corrección:**

- Se agregó `--salida-dir <dir>` a `comparar_espejo.py` para poder pedirle
  que escriba en otro lugar en vez de `datos/registro/espejo/<sesion>/`.
- `scripts/reanudar_espejo.sh` ahora decide, una sola vez al principio
  (según `$DRY_RUN`), las carpetas de salida reales de la fase 1
  (`VEREDICTOS_DIR_FASE1`, `ESPEJO_SESION_DIR`, `DESCARTADOS_DIR`,
  `LOG_DIR_FASE1`): con `--dry-run` son subcarpetas de `$SCRATCH` (el
  directorio temporal que el propio script borra con `trap ... EXIT` al
  salir); sin `--dry-run` son las reales de siempre
  (`$VEREDICTOS_DIR`, `$ESPEJO_DIR/$SESION`,
  `$CRUDO_DIR/descartados`, `$CRUDO_DIR`). Todo el código de la fase 1 usa
  estas variables en vez de las rutas reales directamente.
- El bucle de `--desde-ronda` sigue calculando qué crudos descartaría
  (`DESCARTADOS_ITEMS`, usado para el mensaje de `--dry-run`) en los dos
  casos, pero el `mkdir`/`mv`/escritura del `.descartada` solo ocurre
  cuando `DRY_RUN=0`.
- El cálculo del costo acumulado (`sesion_espejo.py costo-sesion`, ver el
  defecto anterior) ya era de solo lectura y no necesitó ningún cambio.

**Pruebas de regresión:** `test_dry_run_reanudar_no_modifica_nada_en_disco`
y `test_dry_run_reanudar_desde_ronda_no_modifica_nada_en_disco` en
`scripts/tests/test_orquestar_espejo.py` — toman el hash (ruta + contenido)
de todo `datos/registro` antes y después de un `--dry-run` (con y sin
`--desde-ronda`) y verifican que sea idéntico. También se corrigió
`test_reanudar_desde_ronda_descarta_sin_borrar_y_cuenta_el_costo`, que
hasta esta versión afirmaba (incorrectamente) que `--dry-run` sí movía los
crudos a `descartados/`.

### `evidencia_ref` no aceptaba varias líneas/rangos citados en una sola evidencia

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`, al
revisar el consolidado real de la sesión `20261201T185250_64897`.

**Síntoma:** en ese consolidado, el veredicto de `CONF-Z2-1` trae
`"evidencia_ref": "TPE/src/main/java/com/software/TPE/service/UserService.java:40,62,69-70"`
(varias líneas y un rango separados por coma, porque el defecto citado
involucra código en esos tres puntos del archivo) y el de `CONF-Z3-1` del
frontend cita de forma similar (`frontend/src/App.js:30-36` y en otros
ítems del repo aparecen citas tipo `:16-18,30-35`). El patrón de
`evidencia_ref` en `esquemas/veredicto.schema.json` y
`esquemas/afirmacion_auditada.schema.json` solo aceptaba **una** línea o
**un** rango (`^[^:\s]+:[0-9]+(-[0-9]+)?$`): una evidencia que citara más de
un punto del archivo no pasaba la validación de esquema.

**Causa raíz:** el patrón nunca contempló que la skill de auditoría cita en
la práctica varios puntos de un mismo archivo en una sola `evidencia_ref`
cuando el defecto no vive en una única línea o rango contiguo.

**Corrección:**

- El patrón de `evidencia_ref` en ambos esquemas pasó a
  `^[^:\s]+:[0-9]+(-[0-9]+)?(,[0-9]+(-[0-9]+)?)*$`: una ruta seguida de una
  lista de líneas y/o rangos separados por coma (al menos uno).
- `scripts/verificar_evidencias.py` ahora separa la lista por coma y
  comprueba **cada** componente (archivo existe, línea/rango dentro del
  archivo, línea no vacía); `verificable` es `true` solo si **todos** los
  componentes lo son.

**Pruebas de regresión:** en `scripts/tests/test_verificar_evidencias.py`,
`test_evidencia_con_lista_de_lineas_y_rangos_valida_es_verificable` (caso
válido), `test_evidencia_con_lista_con_un_componente_fuera_de_rango_no_es_verificable`
(un componente fuera de rango) y
`test_evidencia_con_lista_con_un_componente_vacio_no_es_verificable` (un
componente que cae en una línea vacía).

**Sesiones afectadas:** `20261201T185250_64897` (y la corrida
`20261201T171852_46362`, si cita evidencias similares) — ver la
revalidación con `validar_esquemas.py`/`verificar_evidencias.py` corrida
después de este arreglo.

### M14 de `calcular_metricas.py` crasheaba con `resumen_corrida_vs_espejo.json` en la carpeta

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`, al
correr `calcular_metricas.py` tras generar
`datos/registro/comparaciones/resumen_corrida_vs_espejo.json`
(`generar_resumen_corrida_vs_espejo.py`, ver más arriba) para la sesión
`20261201T185250_64897`.

**Síntoma:** `python3 scripts/calcular_metricas.py` terminaba con
`KeyError: 'concordancia_exacta'` apenas existía ese archivo.

**Causa raíz:** `calcular_m14()` recorre con `COMPARACIONES_DIR.glob("*.json")`
**todo** archivo de `datos/registro/comparaciones/`, asumiendo que cada uno
es un objeto `comparacion` con `concordancia_exacta`/`concordancia_binaria`.
`resumen_corrida_vs_espejo.json` vive deliberadamente en esa misma carpeta
pero trae otra forma (dos bloques `corrida_simple`/`sesion_espejo`, ver
"`generar_resumen_corrida_vs_espejo.py`" más arriba) y ya estaba excluido de
`validar_esquemas.py` por ese motivo — pero nadie replicó esa exclusión en
`calcular_metricas.py`.

**Corrección:** se agregó la constante `RESUMEN_CORRIDA_VS_ESPEJO =
"resumen_corrida_vs_espejo.json"` y `calcular_m14()` ahora filtra ese
nombre de archivo antes de leer la carpeta.

**Pruebas de regresión:**
`test_m14_ignora_resumen_corrida_vs_espejo` en
`scripts/tests/test_calcular_metricas.py`.

### El fixture de `test_calcular_metricas.py` no aislaba tres rutas y leía el repo real

**Detectado en:** rama `feat/espejo-iterativo`, sin mergear a `main`, al
correr la suite completa después de versionar
`datos/registro/espejo_sesiones.csv` y `datos/registro/revisiones.csv` en
el repo real: 14-15 pruebas de `test_calcular_metricas.py` empezaron a
fallar con `ValueError: '...' is not in the subpath of '...'`.

**Síntoma:** el fixture `entorno` (usado por *todas* las pruebas del
archivo) monkeypatchea `ROOT` y la mayoría de las constantes de ruta de
`calcular_metricas.py` para apuntar a un `tmp_path` aislado, pero no
`ESPEJO_DIR`, `ESPEJO_SESIONES_CSV` ni `REVISIONES_CSV`. Mientras esos tres
archivos no existieran en el repo real, las funciones correspondientes
(`calcular_m12_espejo`, `calcular_m15`, `calcular_m9`) hacían `if not
<ARCHIVO>.exists(): return metrica_sin_dato(...)` y la ausencia del archivo
ocultaba el problema. En cuanto `datos/registro/espejo_sesiones.csv` y
`datos/registro/revisiones.csv` empezaron a existir de verdad en el
repositorio, esas funciones leyeron el archivo **real** del repo en vez del
`tmp_path` de la prueba, y `fuente_de()` fallaba al calcular la ruta
relativa de un archivo del repo real contra el `ROOT` (el `tmp_path`)
monkeypatcheado.

**Causa raíz:** `ESPEJO_DIR`, `ESPEJO_SESIONES_CSV` y `REVISIONES_CSV` se
agregaron a `calcular_metricas.py` (para M12-espejo, M15 y M9
respectivamente) sin agregar su contraparte al fixture `entorno` de
`scripts/tests/test_calcular_metricas.py`: un caso de aislamiento de
pruebas incompleto que no se nota hasta que el archivo real existe.

**Corrección:** el fixture `entorno` ahora también monkeypatchea
`ESPEJO_DIR`, `ESPEJO_SESIONES_CSV` y `REVISIONES_CSV` a rutas bajo
`tmp_path`, igual que el resto de las constantes.

**Pruebas de regresión:** ninguna prueba nueva (el fixture es compartido
por toda la suite); la propia suite completa (`pytest scripts/tests/`, 113
pruebas) sirve de regresión: antes de este arreglo fallaba de forma
determinista con los datos reales presentes, después pasa siempre,
exista o no el archivo real.
