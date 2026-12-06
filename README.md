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

### CP-BE-25 (`PostServiceTest.should_rejectCreate_when_authorIsReader`)

- **Qué decía:** la prueba configuraba, además del stub necesario
  (`userRepository.findById(...)`), un stub extra
  `when(postRepository.save(any(Post.class))).thenAnswer(...)`.
- **Por qué fallaba con la corrección correcta:** el propio caso (`casos.csv`)
  exige "sin persistencia" para un autor READER, y el test ya lo confirma con
  `verify(postRepository, never()).save(any())`. Con la corrección correcta
  (rechazar el rol antes de llegar a `save()`), ese stub de `save()` nunca se
  invoca. `@ExtendWith(MockitoExtension.class)` usa *strict stubbing* por
  defecto: un stub configurado y no usado se reporta como
  `UnnecessaryStubbingException`, y la prueba falla con un error aun con el
  código corregido correctamente.
- **Qué se cambió (commit `test(CP-BE-25)`):** se quitó únicamente la línea del
  stub de `postRepository.save(...)`. No se tocó `assertThatThrownBy(...)` ni
  `verify(postRepository, never()).save(any())`.

### CP-FE-17 / CP-FE-18 (`App.test.js`, `should_showAdminHeader_forAdminRole` / `should_showWriterHeader_forWriterRole`)

- **Qué decía:** ambas pruebas guardaban una sesión ADMIN (CP-FE-17) o WRITER
  (CP-FE-18) directamente en `localStorage`, renderizaban `<App />` y, **sin
  ningún `await`/`act`/`waitFor` y sin mockear `fetch`**, afirmaban
  sincrónicamente que la cabecera correspondiente ya estaba en el documento.
- **Por qué codificaba el comportamiento defectuoso:** esa aserción síncrona
  solo es satisfacible si `App.js` confía en el rol de `localStorage` de forma
  inmediata, sin verificarlo contra el servidor — que es exactamente el
  comportamiento que D-01/CP-FE-20 identifica como el defecto a corregir. Con
  `App.js` corregido (la cabecera ADMIN/WRITER solo se muestra tras confirmar
  el rol con `GET /api/users/{id}`, una llamada asíncrona), estas dos pruebas
  dejarían de poder pasar tal como estaban escritas: no hay forma de que una
  verificación de red se resuelva antes de una aserción síncrona inmediatamente
  posterior a `render()`.
- **Qué se cambió (commit `test(CP-FE-17,CP-FE-18)`):** se mockeó la
  verificación (`GET /api/users/{id}` devolviendo el usuario con el rol
  esperado) y se cambió la aserción final a `expect(await
  screen.findByText(...))`, que espera la resolución asíncrona en vez de
  asumirla inmediata. La expectativa final (sesión legítima con ese rol ->
  esa cabecera) no cambió. El test sigue pasando igual contra la versión
  anterior de `App.js` (la verificación simplemente no se invoca, y la
  cabecera ya está presente cuando `findByText` la busca).

### CP-BE-33 (`CommentServiceTest.should_rejectComment_when_userNotRegistered`)

- **Qué decía:** `CommentServiceTest` instanciaba `commentService = new
  CommentService(commentRepository, postRepository)` (2 argumentos), sin
  `UserRepository` en el constructor ni mockeado en el archivo. El caso exige
  que `create()` rechace un comentario cuyo `userId` no corresponda a un
  usuario real, pero esa validación es imposible sin consultar un
  `UserRepository` que el test no provee.
- **Por qué era un problema estructural (no un simple "falta implementar"):**
  a diferencia de un valor de configuración (como el secreto JWT, donde un
  valor de prueba estático basta), acá hace falta un repositorio con **datos
  distintos por caso** (`"u1"` existe en CP-BE-31/32, `"fantasma"` no en
  CP-BE-33) — no hay forma de inyectar eso sin agregar la dependencia real al
  constructor.
- **Qué se cambió (commit `fix(D-03)`, acordado con el equipo — opción 1 de
  las presentadas):** se agregó `UserRepository` como tercera dependencia de
  `CommentService` (vía `@RequiredArgsConstructor`), y en el test se agregó el
  `@Mock` correspondiente, el tercer argumento en `@BeforeEach`, y un
  `when(userRepository.findById("u1"))...` en CP-BE-32 (CP-BE-31 nunca llega a
  esa validación: su contenido vacío se rechaza antes). Además, los stubs
  `postRepository.findById(...)` y `commentRepository.save(...)` que ya tenía
  CP-BE-33 quedaban sin usar con la corrección correcta (se rechaza por
  usuario no encontrado antes de llegar a esas líneas, con el orden natural de
  comprobaciones de `CommentService.create()`, sin reordenarlas para
  "salvar" el stub) — mismo patrón de *strict stubbing* que CP-BE-25. Se
  quitaron ambos stubs; no se tocó `assertThatThrownBy(...)`.

## Historial de decisiones

### 03/12/2026 — Prevalece la no enumeración de cuentas sobre la ERS 1.1.1 (CP-BE-01, CP-BE-05)

El registro (`UserService.register()`) y el caso `CP-BE-05` entraban en tensión con
la ERS 1.1.1 (que pedía confirmar al usuario si el correo ya estaba registrado) y
con D-14 (no enumerar cuentas existentes). El equipo decidió que prevalece la no
enumeración de cuentas: el mensaje de duplicado es neutro
("No se pudo completar el registro"), sin confirmar la existencia de la cuenta.
Implementado en `fix(D-14)`. `casos/casos.csv` se actualizó en `CP-BE-01`
(Resultado esperado) y `CP-BE-05` (Criterios de aceptación) para reflejar esta
decisión.

## Incidentes

### Incidente #5 — `PublicidadPanel.js` no enviaba `Authorization` al crear una publicidad (regresión de `fix(D-01)`)

- **Cómo se detectó:** en una prueba manual de la app (no por la suite de tests
  unitarios), al usar "Solicitar Publicidad" el backend respondía 401. Ningún
  test unitario lo detectó porque todos simulan `fetch` (`global.fetch =
  jest.fn()`) y nunca llegan al backend real ni validan que la *ausencia* de la
  cabecera `Authorization` cause un 401 real.
- **Causa:** `PublicidadPanel.js` tiene dos llamadas de red en `handleSubmit`:
  la subida de imagen (`POST /api/upload`) sí se migró a `authFetch` en
  `fix(D-04)` (porque esa ruta pasó a exigir autenticación en ese commit), pero
  la creación de la publicidad en sí (`POST /api/advertisements`) quedó como un
  `fetch` directo sin token. Esa ruta ya exigía autenticación desde `fix(D-01)`
  (cayó bajo `anyRequest().authenticated()` al quitar `anyRequest().permitAll()`),
  así que desde ese commit el `fetch` sin `Authorization` empezó a fallar con
  401 — un *oversight* de migración, no un defecto preexistente del repo.
- **Archivo:** `frontend/src/Components/PublicidadPanel.js` — la llamada a
  `POST /api/advertisements` pasa a usar `authFetch` con `user?.token`, igual
  que la llamada de subida tres líneas arriba.
- **Prueba de regresión agregada:** `PublicidadPanel.test.js`, test
  `"regresión fix(D-01): should_sendAuthorizationHeader_whenCreatingAdvertisement"`
  — envía el formulario completo con un usuario con token y verifica que la
  petición `POST /api/advertisements` lleve `Authorization: Bearer <token>`. No
  tiene un ID `CP-FE-XX` propio: protege contra esta regresión puntual, no es
  un caso de `casos.csv`.

## D-01 — Control de acceso por rol en el servidor

**Matriz final de endpoints** (`SecurityConfig`, reglas de ruta + `@PreAuthorize` por controlador):

| Endpoint | Acceso |
|---|---|
| `POST /api/users/login`, `POST /api/users/register` | Público |
| `GET /api/posts/**`, `GET /api/comments`, `GET /api/advertisements` | Público (a nivel de ruta; `pendientes`/`escritor/**` quedan restringidos por `@PreAuthorize` en el controlador) |
| `POST /api/upload` | Público (D-04 lo restringe en su propio commit) |
| `GET /uploads/**` | Público (recurso estático) |
| `GET /api/users`, `GET /api/solicitudes` | ADMIN |
| `GET /api/users/{id}` | El propio usuario o ADMIN |
| `PUT /api/users/{id}/role`, `PUT /api/users/{id}` | ADMIN |
| `GET /api/posts/pendientes`, `PUT /api/posts/{id}` (revisión) | ADMIN |
| `GET /api/posts/escritor/{id}`, `POST /api/posts` | WRITER o ADMIN |
| `DELETE /api/comments/{id}` | ADMIN |
| `PUT /api/solicitudes/{id}` | ADMIN |
| `PUT /api/advertisements/{id}`, `DELETE /api/advertisements/{id}` | ADMIN |
| `POST /api/comments`, `POST /api/solicitudes`, `POST /api/advertisements` | Autenticado (cualquier rol) |
| Cualquier otro | Autenticado (`anyRequest().authenticated()`, por defecto) |

**`GlobalExceptionHandler`:** se agregó un handler de `AccessDeniedException` que distingue
anónimo (401) de autenticado-sin-rol (403), con mensajes fijos (nunca `ex.getMessage()`).
Sin él, la excepción de `@PreAuthorize` caía en el `@ExceptionHandler(Exception.class)`
genérico y devolvía 500 en vez de 401/403.

**Nota sobre el frontend (`CP-FE-43`, `CP-FE-47`):** `PanelEscritor.js` y `PanelAdmin.js`
ocultan el formulario de creación / la pestaña de gestión de usuarios según el rol, pero esto
es una mejora de usabilidad (evita mostrar una acción que el servidor igual rechazaría), **no
el control de acceso real**. El control de seguridad genuino vive en el servidor: los
`@PreAuthorize` de cada controlador y la matriz de `SecurityConfig` de arriba.

## D-04 — Subida de archivos pública y sin validación de tipo ni tamaño

**Qué:** `FileStorageService.store()` copiaba la extensión del nombre original del
archivo sin validarla contra ninguna lista, y no verificaba el tamaño declarado por
el cliente; además, `POST /api/upload` estaba en `permitAll` en `SecurityConfig`, sin
exigir autenticación.

**Por qué:** un archivo con extensión ejecutable (`.exe`, `.jsp`, `.html`, o una doble
extensión como `a.png.exe`) podía subirse y quedar servido públicamente desde
`/uploads/**`; y cualquiera, sin sesión, podía subir archivos al servidor.

**Archivos:**
- `TPE/.../service/FileStorageService.java`: agrega `MAX_FILE_SIZE_BYTES` (50 MB) y
  `ALLOWED_EXTENSIONS` (`.jpg`, `.jpeg`, `.png`, `.mp4`, comparadas en minúsculas);
  rechaza con `BadRequestException` lo que no cumpla (CP-BE-46, CP-BE-47).
- `TPE/.../config/SecurityConfig.java`: quita el `permitAll` de `POST /api/upload`;
  cae bajo `anyRequest().authenticated()` (CP-BE-35).
- `frontend/src/Components/PublicidadPanel.js`: valida también la extensión real del
  archivo (`.jpg`/`.jpeg`/`.png`), no solo el MIME type que declara el propio cliente
  (CP-FE-36); usa `authFetch` con el token de sesión para `POST /api/upload`, ahora
  que el backend exige autenticación.

**Casos:** CP-BE-35, 46, 47; CP-FE-36 (CP-FE-34 ya pasaba, sin cambios).

## D-17 — Hash de contraseña expuesto en logs

**Qué:** `@Data` de Lombok genera un `toString()` con todos los campos del `User`,
incluido el hash de la contraseña (`password`).

**Por qué:** cualquier log que imprima un objeto `User` (por error, por depuración,
por una excepción no controlada) filtraría el hash BCrypt de la contraseña.

**Archivos:** `TPE/.../model/User.java`: agrega `@ToString.Exclude` al campo
`password`.

**Casos:** CP-BE-39.

## D-06 — Mensajes de error internos expuestos al cliente

**Qué:** `GlobalExceptionHandler.handleGeneric()` devolvía `ex.getMessage()` tal cual
en la respuesta 500 (p. ej. una cadena de conexión a MongoDB); `Login.js` mostraba
ese mismo mensaje sin importar su origen.

**Por qué:** un error interno no controlado podía filtrar detalles técnicos del
servidor (rutas, cadenas de conexión, trazas) directamente al cliente.

**Archivos:**
- `TPE/.../exception/GlobalExceptionHandler.java`: `handleGeneric()` devuelve un
  mensaje fijo ("Error interno del servidor") y registra el detalle completo con
  `log.error(...)` en el servidor. Los handlers específicos (`BadRequestException`,
  `ResourceNotFoundException`, `UnauthorizedException`, `AccessDeniedException`) no
  se tocan: siguen devolviendo su mensaje controlado.
- Se revisaron los `throw new RuntimeException/IllegalStateException` del código
  (`JwtTokenService`, `FileStorageService`): ninguno expone datos de usuario (correo
  duplicado, credenciales ya usan `BadRequestException`/`UnauthorizedException`); no
  hizo falta convertir ninguno.
- `frontend/src/Components/Login.js`: si la respuesta es `>= 500`, muestra un
  mensaje genérico fijo en vez de `errorBody.message`; para el resto de los códigos
  (401, 400, etc.) sigue mostrando el mensaje del servidor, que ya es controlado.

**Casos:** CP-BE-50; CP-FE-07.

## D-14 — Mensajes que permiten enumerar cuentas

**Qué:** `register()` revelaba con su mensaje de error que un correo ya existía
("El correo ya se encuentra registrado"); `login()` validaba el estado de la cuenta
(BANNED/DELETED) **antes** que la contraseña, así que un intento con contraseña
incorrecta igual confirmaba que la cuenta existía y estaba suspendida/eliminada.

**Por qué:** ambos permiten enumerar cuentas registradas (por correo o por estado)
sin conocer la contraseña real.

**Archivos:** `TPE/.../service/UserService.java`:
- `register()`: mensaje neutro ("No se pudo completar el registro") en vez de
  confirmar la existencia del correo.
- `login()`: se reordena para validar la contraseña primero; solo si coincide se
  revela el estado (BANNED/DELETED) con su mensaje específico. Con contraseña
  incorrecta, siempre "Credenciales incorrectas", sin importar el estado real.

**Nota sobre un caso de prueba (test incluido en este mismo commit, categoría (d)):**
`CP-BE-01` (no es defecto conocido) exigía literalmente el mensaje viejo
("El correo ya se encuentra registrado"), que es exactamente el mensaje que
`CP-BE-05` exige que no aparezca — contradictorios para el mismo camino de código.
Verificado empíricamente antes de corregir. Se ajustó solo el `.hasMessage(...)` de
`CP-BE-01` al mensaje neutro nuevo; no se tocó `isInstanceOf(...)` ni
`verify(never()).save(...)`. Va en este commit (no en uno aparte) porque no podía
quedar en verde contra el código sin corregir.

**Casos:** CP-BE-05, 09.

## D-10 — Listado de usuarios expone datos a quien no es administrador

**Qué:** `UserService.findAll()` devolvía correo y último acceso de todos los
usuarios sin importar el rol de quien consulta.

**Por qué:** solo un administrador (o el propio usuario, para su propio perfil)
debería ver esos datos de otra persona.

**Archivos:** `TPE/.../service/UserService.java`: `findAll()` lee el
`SecurityContextHolder`; si el llamante es ADMIN, o si el registro es el suyo
propio (`authentication.getName() == user.getId()`), devuelve el DTO completo;
para el resto, un DTO con `email` y `lastLoginAt` en `null` (nuevo método privado
`toMaskedDto`, sin cambiar la firma del record `UserDto`).

**Casos:** CP-BE-13.

## D-05 / D-16 — Sin auditoría de la revisión de noticias

**Qué:** `Post` no registraba quién aprobó/rechazó una noticia ni cuándo.

**Por qué:** una acción administrativa crítica (aprobar/rechazar contenido) quedaba
sin rastro de quién la ejecutó.

**Archivos:**
- `TPE/.../model/Post.java`: agrega `reviewedBy` (String) y `reviewedAt`
  (LocalDateTime). MongoDB no requiere migración de esquema (es NoSQL) — no hay
  scripts SQL en el repo que actualizar.
- `TPE/.../service/PostService.reviewPost()`: puebla ambos campos leyendo el
  `SecurityContextHolder` (mismo patrón que D-10), sin cambiar la firma del método
  (un test existente, CP-BE-28, lo invoca con 2 argumentos).
- `TPE/.../dto/PostResponse.java`: expone los dos campos nuevos en la respuesta.

**Casos:** CP-BE-29.

## D-13 — Validaciones de entrada débiles o ausentes

**Qué y archivos (cada caso implementado tal como lo especifica `casos.csv`):**
- `UserRegistrationRequest.java` (CP-BE-20): agrega `@Pattern` que exige al menos una
  mayúscula y un dígito en la contraseña (además del `@Size(min=8)` ya existente).
- `UserRegistrationRequest.java` (CP-BE-21): agrega `@Pattern` que exige un dominio
  con TLD en el correo (`@Email` de Hibernate Validator no lo exige; aceptaba
  `"ana@mail"` sin punto).
- `CommentService.java` (CP-BE-32): el caso especifica "sanitizado/escapado **o**
  BadRequest"; el test exige que `create()` devuelva una respuesta (no que lance
  excepción), así que se implementó como saneamiento: una `Pattern` que quita
  cualquier `<...>` del contenido antes de guardarlo (defensa en profundidad; el
  frontend ya escapa al renderizar, CP-FE-27).
- `AdvertisementService.java` (CP-BE-37): valida que `brand` no sea nulo/vacío antes
  de `.trim()`, lanzando `BadRequestException` en vez de `NullPointerException`.
- `frontend/src/Components/Register.js` (CP-FE-10): agrega la misma validación de
  complejidad de contraseña (mayúscula + número) en el cliente, antes de enviar el
  formulario.

**Casos:** CP-BE-20, 21, 32, 37; CP-FE-10.

## D-09 — URL del backend fija en el código (sin HTTPS)

**Qué:** `Login.js` (y el resto de los componentes) llamaban a
`http://localhost:8080` directamente, sin pasar por ninguna variable de entorno.

**Por qué:** una URL fija en el código impide desplegar contra otro backend sin
recompilar, y no garantiza HTTPS en producción.

**Archivos:**
- Nuevo `frontend/src/api/config.js`: exporta `API_BASE_URL`, leído de
  `REACT_APP_API_URL`; sin esa variable, cae a `http://localhost:8080` en
  desarrollo (`NODE_ENV === 'development'`) o a un dominio de documentación
  reservado (RFC 2606, HTTPS) en cualquier otro entorno.
- `frontend/src/Components/Login.js`: usa `API_BASE_URL` (CP-FE-06).
- `frontend/.env.example`: documenta `REACT_APP_API_URL` sin valores reales.

**Alcance limitado a `Login.js` (no un refactor general):** se evaluó aplicar
`API_BASE_URL` a los 8 componentes que hoy tienen la URL fija, pero
`PanelEscritor.test.js` (caso que ya pasa, no es un defecto) filtra las llamadas a
`fetch` comparando literalmente `url === 'http://localhost:8080/api/posts'`. Bajo
Jest, `NODE_ENV` es `'test'` (no `'development'`), así que con el default nuevo esa
comparación dejaría de coincidir — una regresión que no entra en ninguna categoría
de corrección de test pre-autorizada. Se revirtió el cambio en los otros 7 archivos
y se dejó limitado a `Login.js`, que es lo que exige `CP-FE-06`. Generalizarlo al
resto de los componentes queda pendiente (requeriría revisar/ajustar ese test).

**Requisito de despliegue:** en producción, `REACT_APP_API_URL` debe apuntar
siempre a una URL `https://` real del backend.

**Casos:** CP-FE-06.

## D-07 — Sin límite de intentos de login

**Qué:** `UserService.login()` aceptaba intentos ilimitados; no había forma de
bloquear ataques de fuerza bruta contra una cuenta.

**Por qué:** sin límite de intentos, un atacante puede probar contraseñas
indefinidamente contra el mismo correo.

**Archivos:** `TPE/.../service/UserService.java`: agrega un limitador en memoria
(`Map<String, LoginAttemptState>`, campo de instancia con inicializador — Lombok
`@RequiredArgsConstructor` no lo suma al constructor de 2 argumentos que ya usan los
tests). Tras `APP_LOGIN_MAX_ATTEMPTS` (por defecto 5) fallos consecutivos del mismo
correo dentro de `APP_LOGIN_LOCK_MINUTES` (por defecto 15) minutos, la cuenta queda
bloqueada ese mismo tiempo: `login()` la rechaza de inmediato (antes de siquiera
buscar el usuario), incluso con la contraseña correcta. Un intento exitoso limpia el
contador. Configurable por system property o variable de entorno, mismo patrón que
`JwtTokenService` (no requiere Spring `@Value`, funciona también en pruebas que
instancian `UserService` directamente).

**Riesgo residual (es por instancia):** el contador vive en memoria de un único
proceso. Con varias réplicas de la aplicación detrás de un balanceador, cada una
lleva su propio conteo — un atacante distribuido entre réplicas podría superar el
límite real. Mitigarlo requeriría un almacén compartido (p. ej. Redis), fuera de
alcance de esta corrección.

**Nota sobre un caso de prueba (test incluido en este mismo commit, categoría (a)):**
`CP-BE-22` tenía un stub `when(userRepository.save(...))...` que queda sin usar con
la corrección correcta (el 6.º intento se rechaza por bloqueo antes de llegar a
`save()`). Se quitó solo esa línea; no se tocó ningún `assertThatThrownBy(...)`.

**Casos:** CP-BE-22.

**Seguimiento (revisión PR #9, Leonardo Reyes, punto 3):** la primera versión de
este fix tenía dos problemas. (1) La clave del bloqueo era solo el correo
normalizado; un correo inexistente lanzaba la excepción de "credenciales
incorrectas" antes de registrar el fallo, así que nunca acumulaba intentos ni
se bloqueaba — a diferencia de un correo registrado, lo que permitía enumerar
cuentas por el comportamiento tras repetidos intentos. (2) Al depender solo
del correo, cualquiera podía bloquear la cuenta de otra persona fallando el
login repetidamente con su correo, desde cualquier IP.

Se corrigió así: `UserService.login()` ahora resuelve siempre el usuario
(`Optional<User>`) y evalúa la contraseña contra él solo si existe, de modo
que un correo registrado y uno no registrado con contraseña incorrecta
producen exactamente el mismo mensaje, el mismo código HTTP y el mismo
conteo de intentos fallidos. La clave de bloqueo pasó de ser el correo a ser
`correo normalizado + "|" + IP del cliente` (`UserService.buildAttemptKey`),
tomada de `HttpServletRequest.getRemoteAddr()` en `UserController.login()`;
así, bloquear una cuenta exige fallar repetidamente desde la misma IP que la
víctima, no basta con conocer su correo. Se agregó el sobrecargado
`login(LoginRequest)` (sin IP) que delega en `login(LoginRequest, String)`
usando una IP fija (`"sin-ip"`), para que las pruebas existentes que llaman
al método de un solo argumento sigan compartiendo un único cubo y su
comportamiento no cambie.

**Riesgo residual (IP detrás de proxy):** `getRemoteAddr()` toma la IP tal
como la reporta la petición. Detrás de un proxy o balanceador que no
reenvíe/normalice cabeceras como `X-Forwarded-For` de forma confiable,
varios clientes distintos pueden observarse con la misma IP (la del proxy),
lo que agruparía sus intentos bajo la misma clave de bloqueo. Resolverlo de
forma segura requeriría configurar explícitamente qué proxies son
confiables y qué cabecera usar, fuera de alcance de esta corrección.

**Pruebas de regresión nuevas:**
`should_lockAndRespondTheSame_forRegisteredAndUnregisteredEmail` y
`should_notLockVictimAccount_when_attackerFailsFromDifferentIp` en
`UserServiceTest`.

## D-15 — Token de sesión persistido en localStorage

**Qué:** `App.js` guardaba la sesión completa (incluido el token) en
`localStorage`.

**Por qué:** `localStorage` es legible por cualquier script si existe una
vulnerabilidad XSS; persistir el token ahí lo expone a robo.

**Archivos:** `frontend/src/App.js`: el `useEffect` que sincronizaba la sesión
con `localStorage` ya no persiste ningún dato de sesión (ni `{ user }` ni el
token); solo limpia la clave `tpe-session` con `removeItem` cuando no hay
sesión activa. El token vive únicamente en el estado de React (memoria)
durante la sesión de la pestaña.

**Seguimiento:** la primera versión de este fix dejaba un estado a medias: tras
recargar, la sesión (sin token) se restauraba igual y la app mostraba al usuario
como logueado (cabecera de lector) mientras cualquier petición autenticada
fallaba silenciosamente. Se corrigió: si la sesión restaurada de `localStorage`
no trae token, se descarta por completo (se limpia `localStorage` y se muestra
el login) en vez de quedar a medio autenticar.

**Seguimiento (commit `6cf84c8`, PR #13):** se quitó por completo la escritura
en `localStorage` (antes se guardaba `{ user }`, sin el token). El riesgo
residual no cambia: la sesión restaurada ya se descartaba siempre, porque el
objeto que se escribía nunca traía `token`; lo que se guardaba antes no
cumplía ninguna función real, solo se escribía y se descartaba en la siguiente
carga sin usarse.

**Riesgo residual aceptado:** tras recargar la página, hay que volver a iniciar
sesión — para cualquier rol, no solo ADMIN/WRITER. Es la contrapartida esperada
de no persistir el token.

**Casos:** CP-FE-14.

## Pendientes documentados (sin código): D-11, D-08, D-12

- **D-11 (borrado lógico / retención de datos):** `CP-BE-16` (ya pasa) verifica que
  la acción `DELETE` marca la cuenta como `DELETED` y bloquea el login, pero el
  propio caso también pregunta si el documento del usuario debería purgarse o
  anonimizarse en la base de datos tras eliminarlo. Es una decisión de
  producto/política de retención de datos (¿cuánto tiempo se conserva un usuario
  eliminado?, ¿se anonimiza o se borra?), no algo que una prueba unitaria sobre el
  repositorio simulado pueda verificar por sí sola. Requiere decisión de diseño de
  negocio antes de implementar cualquier cambio.
- **D-08 y D-12:** no tienen ningún caso unitario asociado en `casos/casos.csv`.
  Verificarlos requeriría pruebas de integración (con una base de datos o servidor
  real), que están fuera del alcance de la suite de pruebas unitarias de este
  repositorio. Quedan pendientes de una futura suite de integración.

## CP-BE-40 (D-05) — Auditoría mínima de eliminación de publicidad

**Qué:** `AdvertisementService.delete()` no dejaba ningún rastro de quién eliminó una
publicidad ni cuándo; no existía siquiera el caso de prueba en la suite (requería un
colaborador de auditoría que no existía en producción).

**Archivos:**
- Nuevo `TPE/.../service/AuditService.java`: capa mínima de auditoría —
  `log(actorId, action, entityId)` deja constancia en el log del servidor
  (`log.info`). Un almacén persistente (colección Mongo dedicada) queda fuera de
  alcance de esta corrección mínima.
- `TPE/.../service/AdvertisementService.java`: `delete()` ahora llama a
  `auditService.log(...)` tras eliminar, con el id del admin autenticado (leído del
  `SecurityContextHolder`, mismo patrón que D-05/D-10).
- `AdvertisementServiceTest.java`: se agregó `AuditService` como dependencia del
  constructor (no existía antes ningún colaborador mockeable para este caso); se
  agregó el **caso nuevo** `CP-BE-40` (no existía en la suite, no es una
  modificación de un test existente).

**Casos:** CP-BE-40.

## Configuración (variables de entorno) y riesgos residuales

### Variables de entorno

**Backend (`TPE/`):**
- `APP_JWT_SECRET` (obligatoria, sin valor por defecto, mínimo 32 caracteres): la
  app **falla al arrancar** si falta o es demasiado corta
  (`JwtTokenService.validateConfiguredSecret()`, invocado desde
  `SecurityConfig#securityFilterChain`). En pruebas, Maven Surefire la fija vía
  `systemPropertyVariables` en `pom.xml` (valor de prueba, nunca usado en
  producción).
- `APP_JWT_EXPIRATION_MINUTES` (opcional, por defecto 120 = 2 horas).
- `APP_LOGIN_MAX_ATTEMPTS` (opcional, por defecto 5) y `APP_LOGIN_LOCK_MINUTES`
  (opcional, por defecto 15): límite de intentos de login (D-07).
- `FILE_UPLOAD_DIR` (opcional, por defecto `uploads`): ya existía antes de esta
  tarea.

**Frontend (`frontend/`):**
- `REACT_APP_API_URL` (opcional): URL base del backend para `Login.js`
  (`src/api/config.js`, D-09). Sin definir, cae a `http://localhost:8080` en
  desarrollo o a un dominio de documentación reservado (HTTPS) en cualquier otro
  entorno. **En producción, siempre debe apuntar a una URL `https://` real.** Ver
  `frontend/.env.example`.
  - Nota: por una limitación de alcance documentada en D-09, `REACT_APP_API_URL`
    solo aplica hoy a `Login.js`; los demás componentes siguen con
    `http://localhost:8080` fijo (ver esa sección para el motivo).

### Riesgos residuales (aceptados, no son defectos pendientes de arreglar)

- **El rol embebido en el JWT es válido hasta su expiración (2 horas por
  defecto):** si un administrador deja de serlo (p. ej. `PUT
  /api/users/{id}/role`) o es suspendido/eliminado durante ese lapso, su token ya
  emitido sigue siendo válido con el rol y los permisos que tenía al emitirse,
  hasta que expire o se reautentique. No hay revocación de tokens activos.
- **El limitador de intentos de login (D-07) es por instancia de la
  aplicación:** el contador vive en memoria de un único proceso; con varias
  réplicas detrás de un balanceador, cada una lleva su propio conteo. Un ataque
  distribuido entre réplicas podría superar el límite real.
- **El ocultamiento de UI en el frontend (D-01: `CP-FE-43`, `CP-FE-47`;
  `PanelEscritor.js`, `PanelAdmin.js`) es una mejora de usabilidad, no el control
  de acceso real:** el control de seguridad genuino vive en el servidor
  (`@PreAuthorize` de cada controlador y la matriz de `SecurityConfig`).
- **Tras D-15, el token de sesión no sobrevive a un refresh de página:** como el
  token nunca se persiste, una sesión restaurada desde `localStorage` sin token
  se descarta por completo (no queda un estado a medias de "logueado pero sin
  poder hacer peticiones autenticadas") — **hay que volver a iniciar sesión** tras
  cada recarga de página, para cualquier rol (ver sección D-15). Desde el
  commit `6cf84c8` (PR #13), tampoco se persiste `{ user }`: no se escribe
  ningún dato de sesión en `localStorage`.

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
