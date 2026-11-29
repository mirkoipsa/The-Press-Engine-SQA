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
