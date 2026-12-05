# Métricas PACS desde el libro de inspección (SCRUM-39)

Calcula **M1, M2, M3 y M7** del «Cuadro de Métricas de SQA» (página 04 de Confluence, v0.6)
a partir del libro de inspección en Excel. Sirve para la tabla antes/después de R1 frente a R2.

> No confundir con las métricas F2-M1…M16 de `datos/metricas.json` (`scripts/calcular_metricas.py`):
> son otras métricas con la misma numeración.

Solo usa la biblioteca estándar de Python (no hace falta openpyxl ni pandas). Los libros Excel
**no se versionan** en el repo: se pasan como argumento.

## Uso

```bash
python -I metricas_pacs/metricas_pacs.py <libro.xlsx>                     # informe de un libro
python -I metricas_pacs/metricas_pacs.py <libro.xlsx> --json salida.json  # y resultados en JSON
python -I metricas_pacs/metricas_pacs.py <R1.xlsx> --comparar <R2.xlsx>   # tabla antes/después
```

En Windows, si los acentos salen mal en la consola: `$env:PYTHONIOENCODING='utf-8'`.

## Fórmulas (página 04)

| Métrica | Fórmula |
|---|---|
| M1 Cumplimiento (IEEP) | Sí / (Sí + No) × 100; N/A fuera del denominador |
| M3 Cobertura | (Sí + No) / total × 100 |
| M2 DH | hallazgos / (Sí + No) × 100 |
| M2 ISP | Σ severidades / (Sí + No) |
| M7 | «No» con hallazgo vinculado / total «No» × 100 |

- Un ítem con varios artefactos (`Brief / ERS`) cuenta en cada uno.
- Lo que va entre paréntesis no cuenta como artefacto: `DAS (vs. Brief / ERS)` cuenta solo en DAS.
- Un hallazgo de varios artefactos (`Brief ↔ ERS ↔ DAS`) cuenta en cada uno.
- Redondeo «mitad hacia arriba»: 1 decimal para % y DH, 2 decimales para ISP.

**No salen del libro:**
- M4: se lee a mano en la evidencia de CJ-12; el script la muestra.
- M5: sale de Jira.
- M6: solo sale con R2 y todavía no tiene definición operativa.

## Formato que necesita el libro

El script busca las columnas por el texto de la cabecera, en cualquier fila y en cualquier hoja.

- **Hojas de ítems:** cabeceras `ID`, `Artefacto`, `Respuesta` (Sí / No / N/A) y, para M7,
  `Hallazgo vinculado`.
- **Hoja de hallazgos:** cabeceras `ID` (H-NN), `Artefacto`, `Severidad` y `Ítems … que lo detectan`.

La plantilla `Listas_de_Chequeo_Vacias` no tiene `Hallazgo vinculado` ni hoja de hallazgos.
Con ese formato solo salen M1 y M3; M2 y M7 necesitan las dos.

El informe también avisa de:
- respuestas vacías o no reconocidas;
- IDs duplicados;
- incoherencias entre la columna `Hallazgo vinculado` y «Ítems que lo detectan».

## Pruebas

```bash
python -B -m pytest metricas_pacs/tests -q
```

- Las pruebas generan libros sintéticos; no usan datos del equipo.
- El `-B` evita dejar `__pycache__` en `metricas_pacs/`, que el `.gitignore` no cubre. Al
  ejecutar el script como programa no hace falta: el propio script lo desactiva.
