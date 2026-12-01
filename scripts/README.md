# scripts/ — validador de esquemas y calculador de métricas (fase 2)

Base determinista de la fase 2: los textos generados por agentes de IA se
convierten en datos con esquema fijo (ver `esquemas/`); las métricas se
calculan aquí con un script Python estándar, **sin IA y sin red**.

## Requisitos

```bash
pip install jsonschema pytest
```

(`jsonschema` para validar contra JSON Schema draft 2020-12; `pytest` para las
pruebas del propio script. No se usa ninguna otra dependencia.)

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

### Convención carpeta ⇄ tipo ⇄ esquema

| Carpeta              | `tipo`               | Esquema                              |
|-----------------------|----------------------|---------------------------------------|
| `datos/veredictos/`    | `veredicto`          | `esquemas/veredicto.schema.json`       |
| `datos/afirmaciones/`  | `afirmacion_auditada`| `esquemas/afirmacion_auditada.schema.json` |
| `datos/diferencias/`   | `diferencia`         | `esquemas/diferencia.schema.json`      |
| `datos/registro/`      | `revision_humana`    | `esquemas/revision_humana.schema.json` |
| `datos/metricas.json`  | `metrica` (archivo único, arreglo) | `esquemas/metrica.schema.json` |

Cualquier otro `*.json` bajo `datos/` que no esté en una de esas carpetas debe
declarar un campo `"tipo"` con uno de los valores de la tabla; si la carpeta y
el campo `"tipo"` no coinciden, el archivo se marca inválido.

Excluidos de la validación: `datos/validacion.json` (es la salida de este
mismo script) y todo lo que esté bajo `datos/fuentes/` (copias de fuentes
externas sin esquema propio, p. ej. el escaneo SCA de Datadog).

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

Las métricas **M3, M4, M6 a M12, M14 a M16** no tienen fuente de datos todavía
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

- una prueba por métrica calculada (M1, M2 backend/frontend, M13),
- una prueba de que las métricas sin fuente quedan `sin_dato`,
- una prueba de que ejecutar `calcular_metricas.py` dos veces produce un
  archivo idéntico byte a byte,
- pruebas de que un JSON inválido (o con un `motivo` fuera del catálogo) hace
  que `validar_esquemas.py` termine con código 1.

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
