# Tareas por integrante — cierre de la Fase 2

> **Nota sobre este documento:** la instrucción que pidió este archivo se
> cortó a mitad de la sección "Dependencia central" (el mensaje terminaba en
> "...recálculo de métricas M1 a M7 y reinspección R2 → dashboard, Confluence
> final y..."), y no se recibió el resto ni el reparto específico por persona
> (nombres, tickets individuales, dependencias entre tareas de cada quien).
> No se inventaron nombres ni asignaciones — donde falta el dato, se deja
> **"(pendiente — completar con el equipo)"**, siguiendo la misma regla de "no
> inventar datos" del resto de esta fase. Este documento se puede ampliar con
> un commit posterior sobre esta misma rama o una nueva, una vez se tenga esa
> información.

## Dependencia central (esto sí viene dado y verificado contra el estado real de los PR)

El **PR #9** (`fix/d01-d05-seguridad` → `main`) debe fusionarse primero — es la
base de todo lo que sigue. Orden:

1. **Fusión del PR #9** (pendiente de revisión humana de Mirko; CI ya en
   verde — ver `docs/fase2/CONTEXTO.md`).
2. **Tickets de Jira a "Hecho"** y aplicar la etiqueta **`fase2-evidencia-v1`**
   a los tickets correspondientes a los defectos cerrados en el PR #9.
3. **Recálculo de métricas M1 a M7** y **reinspección R2** (tickets SCRUM-38 y
   SCRUM-39, por verificar en Jira) — deben correr sobre el código **ya
   fusionado** en `main`, no sobre la rama.
4. **Dashboard, Confluence final y (pendiente — completar con el equipo):**
   la instrucción original se cortó aquí. Falta precisar qué sigue después del
   dashboard y la actualización final de Confluence (¿el informe para
   exposición?, ¿el cierre de qué otros tickets?).

## Reparto por integrante (pendiente — completar con el equipo)

No hay en este momento una lista verificada de integrantes del Grupo 13 ni de
qué tarea/ticket le corresponde a cada quien, disponible para quien escribió
este documento. Plantilla a completar (una fila por persona):

| Integrante | Qué le toca | Ticket(s) | Depende de | Criterio de "terminado" |
|---|---|---|---|---|
| (pendiente) | (pendiente) | (pendiente) | (pendiente) | (pendiente) |
| (pendiente) | (pendiente) | (pendiente) | (pendiente) | (pendiente) |
| (pendiente) | (pendiente) | (pendiente) | (pendiente) | (pendiente) |

**Candidatas a tareas individuales**, a partir de los pendientes ya
documentados en `docs/fase2/CONTEXTO.md` (falta asignar a quién y con qué
ticket exacto — los números de ticket son los citados por el equipo, **sin
verificar en Jira**):

- Revisar y, si corresponde, aprobar el PR #9 (Mirko, según lo acordado:
  fusiona con "Create a merge commit").
- Decisión de producto sobre D-11 (retención/purga de cuentas eliminadas).
- Pruebas de integración para D-08 y D-12.
- Confirmar en SCRUM-73 si la auditoría mínima de CP-BE-40 (solo log del
  servidor) es suficiente o si hace falta un almacén persistente.
- Aprobar o ajustar los umbrales de cobertura propuestos (SCRUM-49).
- Reinspección R2 y recálculo de M1 a M7 (SCRUM-38, SCRUM-39).
- Completar la columna Z del Excel `Casos_Prueba_Unitarias_Seguridad_G13.xlsx`
  con los datos de `datos/registro/ejecuciones_agente.csv` (o el archivo que
  el equipo confirme).
- Actualizar la tabla de costos en Confluence a v0.3.
- Asignar a los auditores restantes (SCRUM-44).
- Armar el pipeline y el dashboard (SCRUM-45).
- Definir la gobernanza de IA en el PACS (SCRUM-46).
- Decidir si se migra D-09 al resto de los 7 componentes del frontend (hoy
  solo cubre `Login.js`; ver el riesgo residual correspondiente en
  `docs/fase2/CONTEXTO.md`).

## Cómo completar este documento

1. Reemplazar la tabla de "Reparto por integrante" con los nombres reales,
   un ticket Jira verificado por fila (no asumido), y la dependencia real
   entre tareas.
2. Verificar cada número de ticket citado arriba contra Jira antes de darlo
   por bueno — ninguno se confirmó al escribir este documento.
3. Completar el punto 4 de "Dependencia central" con el resto de la cadena
   que el mensaje original no llegó a especificar.
