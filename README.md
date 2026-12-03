# The Press Engine

## Prerequisites
- Java 25 (per the backend Maven configuration).
- Maven wrapper (included).
- Node.js + npm (for the React frontend).
- MongoDB running locally (default: `mongodb://localhost:27017/the_press_engine`).

## Backend (Spring Boot)
```bash
cd TPE
./mvnw spring-boot:run
```

### Configuration
The backend reads the following properties from `TPE/src/main/resources/application.properties`:
- `spring.data.mongodb.uri` (default: `mongodb://localhost:27017/the_press_engine`)
- `spring.data.mongodb.database` (default: `the_press_engine`)
- `file.upload-dir` (default: `uploads` or override with `FILE_UPLOAD_DIR` env var)

## Frontend (React)
```bash
cd frontend
npm install
npm start
```

The frontend runs on `http://localhost:3000` by default and expects the backend on `http://localhost:8080`.

## Historial de defectos de casos de prueba

Registro de casos de `casos/casos.csv` cuya redacción original resultó tener un
defecto propio (no del código bajo prueba), corregido con autorización explícita
del equipo, dejando constancia de qué decía, por qué era imposible de satisfacer,
y qué se cambió.

### CP-BE-10 (`UserServiceTest.should_issueSignedExpiringToken_when_loginSucceeds`)

- **Qué decía:** la prueba decodificaba el token *completo* devuelto por
  `login()` con `Base64.getDecoder().decode(response.token())` (Base64 estándar)
  y, en la misma prueba, exigía además que `response.token().split("\\.")`
  tuviera tamaño 3 (formato JWT `header.payload.firma`).
- **Por qué era imposible:** un JWT real separa sus 3 segmentos con el carácter
  `.`, que no pertenece al alfabeto de Base64 estándar. `Base64.getDecoder()` de
  Java lanza `IllegalArgumentException: Illegal base64 character 2e` apenas
  encuentra un `.` en la entrada (verificado empíricamente con el JDK del
  proyecto). Es decir: ningún token con 3 segmentos separados por `.` podía
  superar la primera línea sin lanzar una excepción, y un token sin `.` no podía
  tener `split("\\.")` de tamaño 3. Las dos aserciones eran mutuamente
  excluyentes para cualquier implementación.
- **Qué se cambió (commit `test(CP-BE-10)`):** se reemplazaron las dos
  aserciones por: (1) `token.split("\\.")` tiene tamaño 3 y el tercer segmento
  (firma) no está vacío; (2) se decodifica **solo** el segundo segmento
  (payload) con `Base64.getUrlDecoder()` y se verifica que no tenga la forma
  `userId:timestamp` (`^[^:]+:\d+$`). El objetivo del caso (token firmado, de 3
  segmentos, sin el formato predecible anterior) no cambió. Se actualizó
  también la columna "Pasos de ejecución (AAA)" y "Criterios de aceptación" de
  `casos/casos.csv` para CP-BE-10 con la misma redacción corregida.

## Quick Start (both)
Open two terminals:

**Terminal 1**
```bash
cd TPE
./mvnw spring-boot:run
```

**Terminal 2**
```bash
cd frontend
npm install
npm start
```
