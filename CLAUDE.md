# CLAUDE.md

Guía de trabajo para el agente de IA (Claude Code) en este repositorio. Este proyecto es el trabajo del **Grupo 13 (SQA, UCAB)**: una suite de pruebas unitarias de **Seguridad (ISO/IEC 25010:2023)** sobre el proyecto *The Press Engine*.

## Descripción del proyecto

**The Press Engine** es una aplicación de prensa digital con dos componentes:

- **Backend**: Spring Boot 3.5.7 sobre Java 25, en `TPE/`. Expone una API REST (controladores en `controller/`), con lógica de negocio en `service/`, persistencia en MongoDB vía Spring Data (`repository/`, `model/`), DTOs en `dto/`, manejo de excepciones centralizado en `exception/GlobalExceptionHandler.java` y configuración de seguridad en `config/SecurityConfig.java`.
- **Frontend**: React 19 (bootstrapped con Create React App / `react-scripts` 5), en `frontend/`. Componentes en `frontend/src/Components/`.

El objetivo de **este repositorio de pruebas (SQA)** no es desarrollar funcionalidad nueva, sino **construir e implementar la suite de pruebas unitarias de seguridad** especificada en `casos/casos.csv`: 100 casos de prueba (backend + frontend) derivados de la subcaracterística de **Seguridad** de ISO/IEC 25010:2023, cada uno con su objetivo, datos de entrada, pasos AAA, resultado esperado, técnica, patrón, herramientas y nombre de método sugerido.

## Estructura del repositorio

```
.
├── TPE/                          # Backend Spring Boot (Java 25)
│   ├── pom.xml
│   ├── mvnw / mvnw.cmd
│   └── src/
│       ├── main/java/com/software/TPE/
│       │   ├── controller/       # Endpoints REST
│       │   ├── service/          # Lógica de negocio (UserService, PostService, etc.)
│       │   ├── repository/       # Spring Data MongoDB
│       │   ├── model/            # Entidades y enums
│       │   ├── dto/              # Request/Response
│       │   ├── exception/        # Excepciones y GlobalExceptionHandler
│       │   └── config/           # SecurityConfig, WebConfig
│       └── test/java/com/software/TPE/   # Pruebas unitarias (JUnit 5 + Mockito)
├── frontend/                     # Frontend React (react-scripts 5)
│   ├── package.json
│   └── src/
│       └── Components/           # Login, Register, PanelAdmin, PanelEscritor, NewsFeed, etc.
├── casos/
│   └── casos.csv                 # Especificación de los 100 casos de prueba de Seguridad
├── .github/workflows/            # CI (GitHub Actions)
└── CLAUDE.md                     # Este archivo
```

El archivo `casos/casos.csv` contiene, por cada caso (columnas principales): `ID del caso`, `Capa`, `Unidad bajo prueba`, `Ubicación en el código`, `Subcaracterística ISO/IEC 25010:2023`, `Requisito/HU trazado`, `Defecto relacionado (PACS)`, `Objetivo`, `Precondiciones`, `Datos de entrada`, `Pasos de ejecución (AAA)`, `Resultado esperado`, `Criterios de aceptación`, `Técnica aplicada`, `Enfoque de prueba`, `Patrón de prueba unitaria`, `Herramientas`, `Nombre sugerido del método` y `Predicción vs. código actual`. Esta es la **fuente de verdad** para cada prueba que se implemente.

## Comandos de prueba

### Backend (desde `TPE/`)

```bash
./mvnw test                 # Ejecuta las pruebas unitarias
./mvnw verify                # Ejecuta pruebas + genera reporte JaCoCo (HTML y XML)
./mvnw -Dgroups=<tag> test            # Ejecuta solo pruebas con un @Tag específico
./mvnw -DexcludedGroups=<tag> test    # Excluye pruebas con un @Tag específico
```

Reporte de cobertura JaCoCo: `TPE/target/site/jacoco/index.html` (HTML) y `TPE/target/site/jacoco/jacoco.xml` (XML).

### Frontend (desde `frontend/`) — este equipo usa **pnpm**, no npm

```bash
pnpm install
pnpm run test:ci            # react-scripts test --watchAll=false --coverage
```

> En CI se usa `npm ci` / `npm run test:ci` (el repo versiona `package-lock.json`). En local, usa `pnpm`; `pnpm-lock.yaml` está en `.gitignore` y no debe commitearse.

## Reglas de trabajo para el agente

1. **Responde siempre en español.**
2. **Toda salida generada por IA es revisada por una persona antes de integrarse.** No asumas que una prueba o archivo generado queda aprobado solo porque el agente lo escribió.
3. **No inventes datos.** Si el CSV, el código o el contexto no especifican algo necesario (una dependencia, un dato de entrada, un comportamiento), pregunta antes de asumir.
4. **Cada prueba debe llevar el ID de su caso de `casos.csv`:**
   - **JUnit 5**: `@DisplayName("CP-BE-01 <descripción breve>")` y `@Tag("CP-BE-01")` en el método de prueba.
   - **Jest**: el nombre del test debe iniciar con el ID, p. ej. `test("CP-FE-01 <descripción breve>", () => { ... })`.
5. **Las pruebas validan el comportamiento *correcto* según la columna "Resultado esperado" del CSV, no el comportamiento actual del código.** Si el código tiene un defecto que hace que el resultado esperado no se cumpla, la prueba debe seguir afirmando el resultado esperado (y por tanto fallar) — ver regla de "defecto conocido" abajo. No se ajusta la prueba para que pase con el código defectuoso.
6. **Defectos conocidos:** si una prueba falla porque el código tiene exactamente el defecto descrito en la columna "Defecto relacionado" del CSV, no se modifica la prueba. Se etiqueta como defecto conocido y se deja fallar:
   - **JUnit**: agregar `@Tag("defecto-conocido")` además del `@Tag("CP-XX-NN")` del caso.
   - **Jest**: prefijar el nombre del test con `[DEFECTO]`, p. ej. `test("[DEFECTO] CP-FE-03 <descripción>", ...)`.
7. **No modificar código de producción** (`TPE/src/main/java/...`, `frontend/src/Components/...`, etc.) a menos que se solicite explícitamente. El trabajo de este repo es la suite de pruebas, no corregir el software bajo prueba.
8. **No usar dependencias nuevas sin confirmar.** Backend: usar solo las dependencias ya declaradas en `TPE/pom.xml` (JUnit 5, Mockito, AssertJ vía `spring-boot-starter-test`, `spring-security-test`); si un caso requiere una librería adicional, preguntar primero. Frontend: usar Jest + React Testing Library (ya incluidos vía `react-scripts`/`@testing-library/*`).
9. Trabajar siempre sobre la rama actual (feature branch). No hacer commit/push a `main` ni ejecutar operaciones destructivas de git sin confirmación explícita.

## Fase 2 — Hoja de arranque (actualizado con el cierre de defectos)

Esta sección amplía la guía anterior con el estado de la **Fase 2** del proyecto:
corrección de los defectos de seguridad detectados en la inspección, y la
auditoría agéntica que la acompaña (registrada en Jira y Confluence).

### Qué es el proyecto

The Press Engine / Grupo 13 (SQA, UCAB). La Fase 2 consiste en: (1) la suite de
pruebas unitarias de **Seguridad** (ISO/IEC 25010:2023) ya descrita arriba, (2)
la **corrección de los defectos** que esa suite reveló, y (3) una **auditoría
agéntica** de los ítems de seguridad, registrada en Jira (proyecto SCRUM) y
Confluence (espacio PRO), con evidencia también versionada en este repo bajo
`datos/`, `esquemas/` y `scripts/` (zonas que la corrección de defectos **no**
debe tocar — ver regla abajo).

### Estado actual

> Esto corresponde a la rama `fix/d01-d05-seguridad` / PR #9. Será cierto en
> `main` recién cuando ese PR se fusione; hasta entonces, `main` sigue en el
> estado previo (línea base: 62 pasan, 37 fallan, 1 no ejecutado).

- **100 de 100 casos de `casos/casos.csv` en verde** sobre el código corregido
  (cifras previas a la revisión de Leonardo Reyes en el PR #9; ver abajo):
  backend 72 pruebas (0 fallan), frontend 56 pruebas (0 fallan), `scripts/tests`
  113 (0 fallan).
- **12 defectos corregidos en código**: D-01 a D-07, D-10, D-13, D-14, D-15,
  D-17.
- **2 parciales: D-09 y D-16.**
  - **D-09**: la URL del backend sale de configuración (`REACT_APP_API_URL`)
    solo en `Login.js`; los otros 7 componentes del frontend siguen con
    `http://localhost:8080` fijo (ver `docs/fase2/CONTEXTO.md` para el
    motivo).
  - **D-16**: `reviewedBy`/`reviewedAt` solo se agregaron a `Post`; `User`,
    `Comment` y `WriterApplication` siguen sin `updatedAt`/`updatedBy`.
    Señalado por Leonardo Reyes en su revisión del PR #9.
- **3 pendientes documentados, sin código**: D-08 y D-12 (requieren pruebas de
  integración, fuera del alcance de esta suite unitaria) y D-11 (requiere una
  decisión de producto sobre retención de datos).
- **Revisión de Leonardo Reyes (PR #9, `CHANGES_REQUESTED`, 2026-12-05):**
  pidió corregir 3 puntos antes de fusionar (publicidad tomaba el dueño del
  cuerpo en vez de la sesión — D-03; un WRITER podía ver noticias de otro
  escritor; el bloqueo de login de D-07 permitía enumerar cuentas y bloquear
  cuentas ajenas). Ya corregidos en esta misma rama. Otros 4 puntos quedan
  documentados como pendientes (D-04 sin `max-file-size`; D-16 parcial;
  CP-BE-40 no verifica la identidad real del actor; secreto de prueba en
  `pom.xml`). Detalle completo en `docs/fase2/CONTEXTO.md`, sección "Revisión
  de Leonardo Reyes (PR #9)".

### Reglas del equipo (obligatorias, además de las 9 de arriba)

- **No hacer `push` ni `merge` sin autorización explícita del usuario en cada
  caso.** Mirko es quien fusiona los PR, siempre con la opción **"Create a
  merge commit"** (nunca squash ni rebase).
- **No tocar `datos/registro/`, `esquemas/`, `scripts/` ni `.gitignore`** salvo
  que la tarea lo pida expresamente — son la evidencia de la auditoría agéntica,
  ya fusionada en `main`.
- **No commitear secretos, claves ni tokens.** `APP_JWT_SECRET` (mínimo 32
  caracteres) se define solo como variable de entorno local; nunca en archivos
  del repo. Solo se permite un `.env.example` sin valores reales.
- **No modificar un test existente** salvo que encaje en una de estas 4
  categorías (todas conservando siempre la expectativa/resultado esperado del
  caso):
  1. Quitar un stub de Mockito que quede sin usar (*strict stubbing*) porque el
     código correcto rechaza antes de llegar a usarlo.
  2. Ajustar el montaje (`@Mock`, argumento de constructor,
     `when(...).findById(...)`) cuando una corrección agrega una dependencia
     nueva por constructor.
  3. Volver asíncrona una aserción síncrona (`await`/`findBy*`/`waitFor` + mock
     de `fetch`) cuando el comportamiento correcto pasa a ser asíncrono.
  4. Corregir una aserción lógicamente imposible, verificándolo empíricamente
     antes de tocar nada.
  Cualquier otro cambio a un test existente: parar y avisar, no decidirlo solo.
- **Mantener las ramas** (`fix/d01-d05-seguridad`, `docs/contexto-fase2`, etc.)
  hasta después de la entrega — no borrarlas aunque el PR ya se haya fusionado.

### Cómo correr el proyecto hoy

**Backend** (desde `TPE/`, requiere MongoDB local en `mongodb://localhost:27017`
y la variable `APP_JWT_SECRET` definida, ≥32 caracteres, o la app no arranca):
```bash
export APP_JWT_SECRET="una-cadena-de-prueba-de-al-menos-32-caracteres"
./mvnw spring-boot:run
```

**Pruebas backend**, con el mismo filtro que usa el CI (gate de regresión que
excluye los defectos aún conocidos):
```bash
./mvnw test                                           # todas
./mvnw -B test -DexcludedGroups=defecto-conocido      # gate de CI (igual que .github/workflows/ci.yml)
./mvnw -B verify                                       # pruebas + reporte JaCoCo
```

**Frontend** (desde `frontend/`, con pnpm en local; en CI se usa `npm ci`/`npm
run test:ci` porque el repo versiona `package-lock.json`):
```bash
pnpm install
pnpm run test:ci
CI=true pnpm run test:ci -- --testNamePattern="^(?!.*\[DEFECTO\]).*$"   # gate de CI
```

### Dónde está la verdad de cada cosa

- **Jira** (proyecto `SCRUM`, `https://proyecto-sqa.atlassian.net`): tareas,
  tickets y estados de la Fase 2.
- **Confluence** (espacio `PRO`, página 08,
  `https://proyecto-sqa.atlassian.net/wiki/spaces/PRO/pages/6979588`): el
  informe de la Fase 2.
- **Este repositorio**: el código y la evidencia versionada (`datos/`,
  `esquemas/`, `scripts/`).
- **`Casos_Prueba_Unitarias_Seguridad_G13.xlsx`**: la fuente de los 100 casos,
  en paralelo a `casos/casos.csv`.

### Fechas

- **Entrega: lunes 07/12/2026, 23:59.** Congelar el domingo 06/12; entregar
  antes de las 18:00 del 07/12.
- **Exposiciones: 15 al 18/12/2026** (por confirmar).

### Más contexto

- Historia completa de la Fase 2 (qué se hizo, decisiones, incidentes de
  pruebas, cobertura, riesgos residuales, pendientes): `docs/fase2/CONTEXTO.md`.
- Reparto de tareas por integrante del equipo:
  `docs/fase2/TAREAS_POR_INTEGRANTE.md`.
