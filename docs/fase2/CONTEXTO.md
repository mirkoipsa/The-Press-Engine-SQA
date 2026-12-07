# Contexto de la Fase 2 — corrección de defectos de seguridad

> Este documento reconstruye la historia completa de la Fase 2 para quien no
> estuvo en las conversaciones donde se hizo el trabajo. Todas las cifras y
> hashes de commit citados aquí se verificaron contra `git log`/`git show`
> antes de escribirlos (sobre `origin/fix/d01-d05-seguridad`, sin cambiarse de
> rama). Donde no se pudo verificar un dato (p. ej. el ticket Jira exacto de
> cada defecto), se marca explícitamente como **"por verificar"** — no se
> inventó ningún número ni nombre.

## Resumen ejecutivo

Se corrigieron en código 12 de los 17 defectos de seguridad detectados en la
inspección (D-01 a D-07, D-10, D-13, D-14, D-15, D-17), más una auditoría
mínima para CP-BE-40 (D-05). **2 quedan parciales: D-09 y D-16.** D-08, D-11 y
D-12 quedan documentados como pendientes, sin código. Al final del proceso,
los 100 casos de `casos/casos.csv` pasan sobre el código corregido (backend 72
pruebas, frontend 56, `scripts/tests` 113) — cifras de antes de la revisión de
Leonardo Reyes en el PR #9 (ver "Revisión de Leonardo Reyes (PR #9)" más abajo
para las correcciones posteriores y los puntos aún pendientes).

**Qué significa "100/100" y qué NO significa:** que los 100 casos de prueba
especificados pasan sobre el código ya corregido. **No** significa que la
aplicación esté libre de defectos de seguridad: D-08, D-11 y D-12 siguen sin
resolver (ver sección de pendientes), D-09 y D-16 solo cubren parte de su
alcance, y hay riesgos residuales aceptados conscientemente (ver esa sección)
que no son "defectos" en el sentido de la inspección original, pero sí
limitaciones reales del diseño actual.

## Tabla de defectos D-01 a D-17

Commits verificados con `git show -s --format="%h %ci %s" <hash>` sobre
`origin/fix/d01-d05-seguridad` antes de escribir esta tabla.

| Defecto | Estado | Commit(s) | Ticket Jira | Casos relacionados |
|---|---|---|---|---|
| D-01 | Corregido | `96045a6` (control de acceso por rol) + `1465b86` (incidente #5, `PublicidadPanel` sin token) | por verificar (rango SCRUM-56 a SCRUM-72) | CP-BE-17, 25, 27, 34, 38, 44, 49; CP-FE-20, 43, 47 |
| D-02 | Corregido | `4b1be25` | por verificar | CP-BE-10 |
| D-03 | Corregido, con seguimiento de la revisión del PR #9 | `bf802e7` (corrección original: comentarios, noticias, solicitudes de escritor) + `14eaac1` (seguimiento: publicidad toma el dueño del usuario autenticado, no del cuerpo) + `b303f9a` (seguimiento: un WRITER solo lista sus propias noticias) | por verificar | CP-BE-26, 33, 43; CP-FE-26, 39 |
| D-04 | Corregido | `93d978a` | por verificar | CP-BE-35, 46, 47; CP-FE-34, 36 |
| D-05 | Corregido (mínimo) | `3d916f5` (`reviewedBy`/`reviewedAt` en `Post`) + `dc9eec4` (CP-BE-40, auditoría de `AdvertisementService.delete()`) | por verificar; CP-BE-40 bajo SCRUM-73 | CP-BE-29, 40 |
| D-06 | Corregido | `7a02c1e` | por verificar | CP-BE-50; CP-FE-07 |
| D-07 | Corregido, con seguimiento de la revisión del PR #9 | `1670f9c` (corrección original) + `1f6bddb` (seguimiento: clave email+IP, mismo conteo/respuesta para correo registrado y no registrado) | por verificar | CP-BE-22 |
| D-08 | **Pendiente** (sin código) | `7770bbd` (solo documentación del pendiente) | por verificar | sin caso unitario en `casos.csv` |
| D-09 | **Parcial** | `381594d` | por verificar | CP-FE-06 (CP-FE-10 es D-13, no D-09) |
| D-10 | Corregido | `1e2149a` | por verificar | CP-BE-13 |
| D-11 | **Pendiente** (decisión de producto) | `7770bbd` (solo documentación del pendiente) | por verificar | CP-BE-16 (ya pasaba; la pregunta de retención queda abierta) |
| D-12 | **Pendiente** (sin código) | `7770bbd` (solo documentación del pendiente) | por verificar | sin caso unitario en `casos.csv` |
| D-13 | Corregido | `35d1fc5` | por verificar | CP-BE-20, 21, 32, 37; CP-FE-10 |
| D-14 | Corregido | `ce8f992` | por verificar | CP-BE-05, 09 |
| D-15 | Corregido, con seguimiento | `a5fad31` (no persistir el token) + `fc87d17` (descartar sesión sin token) + `6cf84c8` (PR #13: ya no persiste ni el token ni `{ user }`) | por verificar | CP-FE-14 |
| D-16 | **Parcial** (señalado por Leonardo Reyes en el PR #9) | `3d916f5` | por verificar | CP-BE-29 |
| D-17 | Corregido | `b740437` | por verificar | CP-BE-39 |

Commits de solo documentación/decisión relacionados: `6cc3ba7`, `b38d234`,
`81c76f5` (correcciones de tests, ver sección de incidentes), `e3b4493`
(accesibilidad en `Login.js`, no ligado a un defecto PACS específico),
`13162c4` y `c17ea66` (documentación de decisiones y consolidación en el
README).

## Decisiones del equipo

- **CP-BE-01 y CP-BE-05 (03/12/2026):** el mensaje de correo duplicado al
  registrarse entraba en tensión entre la ERS 1.1.1 (que pedía confirmar al
  usuario que el correo ya existía) y D-14 (no enumerar cuentas). El equipo
  decidió que **prevalece la no enumeración de cuentas**: el mensaje es neutro,
  `"No se pudo completar el registro"`. `casos/casos.csv` se actualizó para
  reflejarlo (`CP-BE-01` Resultado esperado, `CP-BE-05` Criterios de
  aceptación).
- **CP-BE-40 (D-05):** se resolvió con una auditoría **mínima** —
  `AuditService.log(actorId, action, entityId)` que solo escribe en el log del
  servidor (`log.info`), sin almacén persistente dedicado. Esta decisión fue
  **aprobada por el Líder General el 05/12/2026 (SCRUM-73, Done)**: el log del
  servidor es suficiente para el alcance de esta fase; no se amplía a una
  capa de auditoría persistente antes de la entrega.
- **D-05/D-16 como corrección mínima:** se agregaron los campos `reviewedBy` y
  `reviewedAt` a `Post`, poblados desde el `SecurityContextHolder` en
  `PostService.reviewPost()`, sin cambiar la firma del método (un test
  existente, `CP-BE-28`, lo invoca con 2 argumentos). Es la corrección mínima
  que satisface el caso de prueba; no se construyó un sistema de auditoría
  general para publicaciones.

## Incidentes de la suite de pruebas

Cinco incidentes en total, documentados en detalle en el `README.md` del repo:

1. **CP-BE-10** (categoría d): la redacción original decodificaba el token
   completo con `Base64.getDecoder()` (estándar) y, en la misma prueba, exigía
   que ese token tuviera 3 segmentos separados por `.` — mutuamente
   excluyentes para cualquier JWT real (verificado empíricamente: el decoder
   estándar lanza `IllegalArgumentException` apenas encuentra un `.`).
2. **CP-BE-25** (categoría a): un stub de Mockito (`when(postRepository.save(...))...`)
   quedaba sin usar con la corrección correcta del defecto (se rechaza antes de
   llegar a `save()`); *strict stubbing* lo reportaba como error.
3. **CP-BE-22** (categoría a): mismo patrón que CP-BE-25, en el stub de
   `userRepository.save(...)` del caso de bloqueo de intentos de login.
4. **CP-BE-32/33 y el montaje de `AdvertisementServiceTest`** (categoría b):
   `CommentService` necesitó sumar `UserRepository` como tercera dependencia
   de constructor para validar la existencia del usuario (CP-BE-33); eso
   obligó a ajustar el `@Mock`/montaje del test. De forma análoga,
   `AdvertisementServiceTest` sumó `AuditService` como dependencia al agregar
   el caso nuevo CP-BE-40.
5. **CP-FE-17/18** (categoría c): la redacción original afirmaba
   sincrónicamente que una sesión ADMIN/WRITER restaurada mostraba la cabecera
   correspondiente de inmediato — incompatible con la verificación asíncrona
   contra el servidor que D-01/CP-FE-20 introduce. Se mockeó la verificación y
   se esperó su resolución con `findByText`, sin cambiar la expectativa final.
6. **CP-BE-01** (categoría d, ver también "Decisiones del equipo" arriba): el
   mensaje literal que exigía el test original es exactamente el que CP-BE-05
   exige que no aparezca — contradictorios para el mismo camino de código.

**Incidente #5 (production, no de redacción de test):** `PublicidadPanel.js`
dejó de enviar el token al crear una publicidad (`POST /api/advertisements`)
tras `fix(D-01)`, porque esa llamada nunca se migró a `authFetch` (solo se
migró la llamada de subida de imagen, en `fix(D-04)`). **Ningún test unitario
lo detectó**, porque todos simulan `fetch` (`global.fetch = jest.fn()`) y
nunca llegan al backend real ni comprueban que la *ausencia* de
`Authorization` cause un 401 real. Lo detectó una **prueba manual** de la app.
Corregido en `1465b86`, con una prueba de regresión nueva en
`PublicidadPanel.test.js`.

**Lección:** las pruebas unitarias con `fetch` simulado no pueden detectar que
un componente se haya olvidado de autenticarse — simulan la respuesta, no
validan que la petición real cumpla los requisitos del backend. Esto justifica
tener, además de la suite unitaria: (a) pruebas de integración reales contra
un backend levantado (relevante también para D-08 y D-12, ver pendientes), y
(b) una prueba manual de humo (*smoke test*) del recorrido completo antes de
cada entrega.

## Cobertura: antes y después

**Antes (línea base, CI del PR #3):** cifras medidas al inicio del trabajo de
corrección de defectos, antes de ningún commit de esta fase.
- Backend (JaCoCo): instrucciones 74,65%, ramas 46,43%, líneas 75,39%.
- Frontend (Jest): sentencias 60,88%, ramas 47,90%.

**Después (snapshot del PR #9, no es el estado final — ver actualización más
abajo; verificado contra `cobertura.md` y los reportes generados el
2026-12-03 sobre el commit `1465b86`):**
- Backend (JaCoCo): instrucciones **72,02%**, ramas **50,00%**, líneas
  **74,71%**; paquete `service` 81,6% líneas, paquete `controller` 5,4% líneas
  (bajo porque los tests de controlador usan `@WebMvcTest` con los servicios
  mockeados — prueban la capa de seguridad HTTP, no el cuerpo de los métodos).
- Frontend (Jest): sentencias **66,1%**, ramas **52,76%**, funciones **53,1%**,
  líneas **67,09%**.

Instrucciones backend bajó (74,65% → 72,02%) porque se agregó código nuevo
(filtros, servicios de auditoría, validaciones) más rápido de lo que se
agregaron pruebas que lo ejerciten línea por línea; ramas y sentencias
frontend subieron.

**Actualización (verificada contra el run de CI 103 de `main`, commit
`6f375f7`, tras el PR #14):**
- Backend (JaCoCo): instrucciones **73,55%** (1794/2439), ramas **54,00%**
  (81/150), líneas **76,76%** (403/525); paquete `service` **82,01%** líneas
  (269/328).
- Frontend (Jest): sentencias **66,05%** (434/657), ramas **52,76%** (248/470),
  funciones 77/145, líneas 421/628.

**Umbrales de cobertura (aprobados por el Líder General el 06/12/2026,
SCRUM-49; activos en el CI desde el PR #19, commit `7c6d426`):**
- Backend: instrucciones ≥ 60%, ramas ≥ 50%, líneas ≥ 70%, paquete `service` ≥ 80%.
- Frontend: sentencias ≥ 65%, ramas ≥ 50%.

## Revisión de Leonardo Reyes (PR #9)

Leonardo Reyes revisó el PR #9 (`CHANGES_REQUESTED`, 2026-12-05, sobre el
commit `1465b86`) y encontró 7 puntos. Pidió corregir los 3 primeros antes de
fusionar; los otros 4 quedaron documentados aquí como pendientes — de esos 4,
2 (los puntos 4 y 6) se resolvieron después en el PR #14, ver nota en cada uno.

**Corregidos en esta rama:**
1. **D-03 incompleto (publicidad):** `POST /api/advertisements` tomaba
   `userId`/`userName` del cuerpo; cualquier usuario autenticado podía crear
   una publicidad a nombre de otro. Corregido en `14eaac1`: el id sale de la
   sesión verificada y el nombre se resuelve siempre desde `UserRepository`.
2. **WRITER veía noticias de otro escritor:** `GET /api/posts/escritor/{authorId}`
   solo exigía rol WRITER o ADMIN, sin comprobar que `authorId` fuera el
   propio usuario. Corregido en `b303f9a`: `@PreAuthorize("hasRole('ADMIN') or
   #authorId == authentication.name")`.
3. **D-07 frente a D-14 (enumeración y bloqueo de cuentas ajenas):** un correo
   inexistente nunca acumulaba fallos (se lanzaba la excepción antes de
   registrar el intento), y la clave de bloqueo era solo el correo, por lo que
   cualquiera podía bloquear la cuenta de otra persona. Corregido en
   `1f6bddb`: clave `correo normalizado + IP del cliente`, misma respuesta y
   conteo para correo registrado y no registrado.

**Documentados como pendientes (no corregidos en esta rama):**
4. **D-04, sin `max-file-size` configurado:** no hay
   `spring.servlet.multipart.max-file-size`; Spring corta en 1 MB (su valor
   por defecto) y la excepción cae en el manejador genérico (500), mientras el
   frontend acepta hasta 5 MB. El tope de 50 MB mencionado en el requisito
   nunca se alcanza. `CP-BE-47` no lo detecta porque simula el archivo en vez
   de subirlo realmente. Requiere agregar la propiedad de configuración y
   decidir el manejo de la excepción asociada (`MaxUploadSizeExceededException`)
   — cambio fuera del alcance acordado para esta tarea.
   **Resuelto en el PR #14** (commits `7fd0c8e`, `34d6a0e`, fusionado en
   `940dd9c`): `application.properties` fija `max-file-size=50MB`,
   `max-request-size=52MB` y `server.tomcat.max-swallow-size=52MB`;
   `GlobalExceptionHandler` agrega handlers para `MaxUploadSizeExceededException`
   (413) y `MultipartException` (400); y `UploadMultipartLimitIntegrationTest`
   prueba el límite con un servidor real.
5. **D-16 es parcial:** `reviewedBy` y `reviewedAt` (ver D-05/D-16 arriba)
   solo se agregaron a `Post`. `User`, `Comment` y `WriterApplication` siguen
   sin `updatedAt` ni `updatedBy`. Señalado por Leonardo como ya corregido de
   su lado en SCRUM-71 y en la página 08 de Confluence (por verificar el
   estado real de ese ticket desde este repo).
6. **CP-BE-40 no verifica identidad real:** el test verifica
   `auditService.log(any(), eq("DELETE_ADVERTISEMENT"), eq("ad-1"))` — el
   `any()` en el primer argumento no comprueba que el valor registrado sea
   efectivamente el id de quien hizo la petición, aunque el caso pide "quién y
   cuándo". Requiere fijar el `actorId` esperado en el test (p. ej. con
   `@WithMockUser` o mockeando `SecurityContextHolder`) — no se tocó para no
   exceder el alcance de esta tarea (solo se pidió corregir los puntos 1 a 3).
   **Resuelto en el PR #14** (commit `c7a60a9`, fusionado en `940dd9c`):
   `AdvertisementServiceTest` ahora fija la autenticación a `"user-42"` y
   verifica `eq("user-42")` en vez de `any()`; limpia `SecurityContextHolder`
   tras la prueba.
7. **Secreto de prueba en `pom.xml`:** `TPE/pom.xml` trae un valor fijo de
   prueba para `app.jwt.secret`, usado solo por Surefire. Leonardo propone
   pasarlo a variable de entorno en el CI en vez de dejarlo en el archivo
   versionado. No se tocó: cambiar `pom.xml`/el workflow de CI no estaba
   entre los 3 puntos autorizados para corregir en esta tarea.

Si el equipo decide fusionar el PR #9 sin resolver los puntos 4 a 7, Leonardo
pidió que se registren como defectos abiertos en Jira y como riesgos
residuales en la página 08 de Confluence.

## Riesgos residuales

- **El rol viaja embebido en el JWT y es válido hasta su expiración** (2 horas
  por defecto, `APP_JWT_EXPIRATION_MINUTES`). No hay revocación de tokens
  activos: si a alguien se le cambia el rol o se le suspende la cuenta, su
  token ya emitido sigue funcionando con los permisos viejos hasta que expire.
- **El limitador de intentos de login (D-07) es en memoria, por instancia** de
  la aplicación. No protege contra ataques distribuidos entre varias réplicas
  detrás de un balanceador.
- **La auditoría de CP-BE-40 solo escribe en el log del servidor**, no en un
  almacén persistente dedicado (ver "Decisiones del equipo": aprobado por el
  Líder General el 05/12/2026, SCRUM-73 Done).
- **Al refrescar la página hay que iniciar sesión de nuevo** (D-15): como el
  token no se persiste en `localStorage`, y una sesión restaurada sin token se
  descarta por completo, cualquier recarga cierra la sesión activa. Desde el
  commit `6cf84c8` (PR #13), tampoco se persiste `{ user }`: no se escribe
  ningún dato de sesión en `localStorage`.
- **Cookie `JSESSIONID` presente:** Spring Security crea una sesión HTTP por
  defecto salvo que se configure `SessionCreationPolicy.STATELESS`
  explícitamente; eso no se aplicó en esta fase (la autenticación real es
  igual vía JWT sin estado, pero la cookie de sesión de Spring sigue
  presente). *Por verificar con más detalle si esto tiene algún efecto
  práctico en esta app o es inocuo.*
- **D-09 parcial:** los otros 7 componentes del frontend con
  `http://localhost:8080` fijo (`PanelAdmin.js`, `PanelEscritor.js`, `App.js`,
  `CommentsSection.js`, `PublicidadPanel.js`, `NewsFeed.js`, `Register.js`) no
  se migraron a `REACT_APP_API_URL` porque `PanelEscritor.test.js` (un caso ya
  pasante) compara la URL de la petición de forma literal
  (`'http://localhost:8080/api/posts'`), y bajo Jest `NODE_ENV` es `'test'` —
  el nuevo valor por defecto (HTTPS fuera de `development`) rompía esa
  comparación. Migrarlos requiere aprobación del equipo y, probablemente,
  ajustar ese test (fuera de las 4 categorías pre-autorizadas tal como está
  hoy). En cualquier despliegue real hay que definir `REACT_APP_API_URL` con
  la URL HTTPS real del backend — hoy solo `Login.js` la respeta.

## Pendientes, con el motivo de cada uno

- **D-08 y D-12:** sin caso unitario asociado en `casos.csv`; requieren
  pruebas de integración (contra un backend/base de datos reales), fuera del
  alcance de la suite unitaria de esta fase.
- **D-11:** requiere una decisión de diseño/producto sobre la política de
  retención de datos de cuentas eliminadas (¿se purga el documento?, ¿se
  anonimiza?, ¿por cuánto tiempo se conserva?) — no es algo que una prueba
  unitaria sobre un repositorio simulado pueda decidir ni verificar.
- **Reinspección R2 y recálculo de M1 a M7** (tickets SCRUM-38 y SCRUM-39, por
  verificar en Jira): pendiente, para confirmar el efecto real de las
  correcciones de esta fase sobre las métricas de la inspección original.
- **Columna Z del Excel** `Casos_Prueba_Unitarias_Seguridad_G13.xlsx`:
  necesita datos de ejecuciones para completarse. El archivo más cercano que
  existe hoy en el repo es `datos/registro/ejecuciones_agente.csv` (verificado
  con `ls`); por verificar si es exactamente ese el que alimenta la columna Z
  o si hace falta otro.
- **Tabla de costos en Confluence (v0.3):** pendiente, por verificar su
  estado actual en Confluence directamente.
- **Auditores restantes** (ticket SCRUM-44, por verificar): pendiente.
- **Pipeline y dashboard** (ticket SCRUM-45, por verificar): pendiente.
- **Gobernanza de IA en el PACS** (ticket SCRUM-46, por verificar): pendiente.

## Cadena de pull requests

- **PR #2 y #3:** fusionados (confirmado por el historial de `main`; el PR #3
  es la referencia de la línea base de cobertura "antes" citada arriba).
- **PR #4 a #7:** llegaron a `main` a través del **PR #8** — se habían
  fusionado por error en ramas intermedias de una cadena de PRs apilados
  (*stacked PRs*), y el PR #8 los trajo a `main` de una sola vez. Confirmado
  en el merge commit `4e2d648` ("Merge pull request #8 from
  mirkoipsa/feat/espejo-iterativo"), que es el último commit de `main` antes
  de esta fase.
- **PR #9** (`fix/d01-d05-seguridad`): fusionado el 05/12/2026 en `a0c82873`.
  Leonardo Reyes lo revisó el 2026-12-05 y dejó `CHANGES_REQUESTED` (ver
  "Revisión de Leonardo Reyes (PR #9)" arriba); los 3 puntos que pidió
  corregir antes de fusionar quedaron resueltos en commits posteriores de esa
  misma rama, ya fusionados en `main`.


## Estado de cierre y decisiones del Líder General (06/12/2026)

Esta sección es la actualización vigente al 06/12/2026 y prevalece sobre los pendientes históricos descritos arriba cuando exista contradicción. No elimina el registro de cómo evolucionó el trabajo.

### Reinspección R2 y métricas PACS

- SCRUM-38 se completó como actividad de reinspección y la desviación fue aprobada por el Líder General. R2 se ejecutó sobre las mismas versiones del Brief v1.1, ERS v1.0 y DAS v1.1 porque el equipo autor no entregó versiones corregidas. Por tanto, R2 verificó esas versiones; no acredita correcciones del equipo autor.
- Resultados R2: M1 17,1 %; M2 15,7 hallazgos por 100 ítems e ISP 0,57; M3 93,3 % (alcanzada); M4 44 %; M5 0 de 11 hallazgos corregidos/cerrados; M6 no evaluable (denominador 0); M7 94,8 % (alcanzada). Los 11 hallazgos se mantienen abiertos.
- SCRUM-39 registra el recálculo. Las tablas de métricas y la desviación están documentadas en las páginas 04 y 07 de Confluence.

### Decisiones de defectos y riesgos residuales

- **D-08 / SCRUM-63:** riesgo residual aceptado para la entrega; se difiere la paginación integral. La exposición se limita a las colecciones públicas de posts, comments y advertisements sin paginación. Los listados de users y solicitudes requieren ADMIN y los subrecursos tienen restricciones adicionales por endpoint. No describir todos los listados de la API como públicos.
- **D-09 / SCRUM-64:** se mantiene parcial. Login.js usa REACT_APP_API_URL; los otros siete componentes (PanelAdmin, PanelEscritor, App, CommentsSection, PublicidadPanel, NewsFeed y Register) siguen con URL fija. La migración integral y el ajuste de PanelEscritor.test.js se difieren; el despliegue real debe configurar la URL HTTPS.
- **NC-04 / SCRUM-91:** PR #14 (fusionado en `940dd9c`) fija `spring.servlet.multipart.max-file-size=50MB`, `max-request-size=52MB` y `server.tomcat.max-swallow-size=52MB`, y agrega `UploadMultipartLimitIntegrationTest` (prueba HTTP de integración con servidor real que confirma el límite efectivo del contenedor Servlet). NC-04 y NC-09 siguen abiertas en Jira hasta su cierre formal.
- **NC-09 / SCRUM-93:** PR #14 fija una autenticación conocida (user-42) y verifica exactamente actorId, acción y entidad en CP-BE-40; limpia SecurityContext tras la prueba. Mantener abierta hasta revisión humana.
- **NC-10 / SCRUM-92:** riesgo residual aceptado para la entrega. El valor fijo está limitado a Surefire/pruebas, no es secreto de producción, pero incumple la regla interna; externalizarlo después. No declarar corregido.
- **SCRUM-73:** se mantiene auditoría mínima en el log del servidor (actor, acción, entidad y fecha), sin persistencia Mongo antes de la entrega.
- **SCRUM-78:** diseño del investigador de alucinaciones aprobado como trabajo futuro; implementación diferida. La compuerta humana sigue siendo obligatoria.
- **SCRUM-76 y SCRUM-77:** auditoría ISO/IEC/IEEE 29119 y cobertura de las 22 subcaracterísticas de seguridad restantes se difieren hasta después de la entrega.

### Reuniones, auditoría y trazabilidad

- **REV-03 / SCRUM-36:** la reunión planificada para el 28/10/2026 no se realizó. La reunión del 30/11/2026 con el profesor fue sobre arquitectura; el PACS no se revisó. No existe acta REV-03.
- **REV-04 / SCRUM-37:** se realizó el 09/11/2026, presencial. La fecha y modalidad se corrigieron en las Tablas 9.2 y 6.1 del PACS. El acta REV-04 sigue pendiente de incorporar como acción documental separada.
- **NC-11:** cerrada respecto de la fecha/modalidad una vez corregidas las tablas del PACS; no implica que el acta pendiente ya exista.
- **NC-12:** PR #9 y PR #13 se fusionaron antes de la aprobación humana requerida. Las revisiones posteriores del 06/12/2026 mitigaron la desviación, pero no eliminan el hecho histórico.
- **NC-13:** el PR #15 (`chore/scrum-83-recalculo-metricas`) se fusionó con squash (commit `4698510`, un solo padre `d1d595e`), no con "Create a merge commit" como exige la regla del equipo. La rama original (`e5c53e4`) tenía un único commit y el árbol de archivos resultante es idéntico, así que no hubo pérdida de contenido ni de historial relevante; pero `git branch --merged main` no reconoce esa rama como fusionada, y es la única desviación de este tipo entre los 20 PR fusionados a la fecha (los otros 19 tienen un commit de fusión de 2 padres).
- **PR #14:** fusionado el 06/12/2026 en `940dd9c`; CI runs 83 y 84 en verde sobre `34d6a0e`. Revisiones registradas en GitHub: la aprobación del Líder Funcional (`MikelM2006`, 2026-12-06T20:18:16Z y 20:18:38Z) y la revisión de `LeoReyes2701` (`CHANGES_REQUESTED`, 2026-12-06T19:32:27Z). Revisión posterior del Escriba-Auditor registrada en GitHub (comentario de `LeoReyes2701` en el PR #14, 2026-12-06T21:10:53Z): confirma que sus observaciones quedaron resueltas (50/52 MB, respuesta 413 y prueba HTTP con servidor real). Su revisión formal previa sigue registrada como `CHANGES_REQUESTED` sobre `c7a60a9`. NC-04 y NC-09 siguen abiertas en Jira hasta su cierre formal.
- **PR #18:** recálculo de `datos/metricas.json` con JaCoCo de CI tras el PR #14; fusionado por Leonardo Reyes el 06/12/2026 en `6989e8a` sin revisión previa de otra persona (misma excepción que NC-12). Revisión posterior a cargo de Leonardo Reyes, registrada en la página 09.
- **PR #17 / SCRUM-79:** auditor determinista sin modelo (AD-01 a AD-04); revisado por Leonardo Reyes (scripts/tests 131/131; AD-03 marca el residual aceptado de D-09). Limitación: AD-04 busca `APP_JWT_SECRET` y no detecta el valor fijo `app.jwt.secret` de `TPE/pom.xml`, por lo que reporta CUMPLE aunque NC-10 sigue como riesgo residual aceptado.

### Costos de las corridas del agente (F2-M12)

El tope de 4,00 USD corresponde a cada sesión de espejo; el acumulado se reinicia al comenzar una nueva sesión. Cada ejecución tiene tope de 1,50 USD y 600 segundos. La corrida simple (0,451004 USD) y la corrida espejo (2,702755 USD) son modos/sesiones distintos y no deben sumarse contra un único tope de 4,00 USD.

### Etiquetado de evidencia

La etiqueta histórica `fase2-evidencia-v1` permanece intacta y apunta a `bc10c805be6e6a3ad781592b81de89e69590b9b8` (merge del PR #10). No se mueve ni se reescribe. La etiqueta `fase2-evidencia-v2` ya existe y apunta a `6f375f752b45e75a451dc6b110804df48d5effd8` (merge del PR #17). `main` avanzó después con el PR #19 (umbrales de cobertura) y el PR #20 (pipeline encadenado), hasta `2ef3ff4`; v2 queda detrás de esos dos merges y aún no se ha creado una etiqueta de cierre posterior que los cubra.
