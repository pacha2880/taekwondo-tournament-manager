---
name: dimensionar
description: Antes de tocar nada por un pedido nuevo del usuario (un cambio, un arreglo, una idea), decidir su tamaño S, M o L y con eso cuánta ceremonia, qué agentes y cuánto razonamiento usar. Usar al recibir cualquier pedido de cambio, también en medio de otra tarea.
---

# Dimensionar un pedido

El primer mensaje al usuario dice el tamaño y una estimación en minutos: «Tamaño S (~10 min): …». Después se hace
sin volver a preguntar, salvo ambigüedades de negocio.

## Cómo medirlo

Se cuenta lo que el pedido obliga a tocar, no lo que podría mejorarse de paso:

| Señal | S | M | L |
|---|---|---|---|
| Reglas de negocio nuevas | 0 (o la dicta el pedido entero) | 1 o 2 | 3 o más |
| Migraciones | 0 | 1 | más de 1, o cambia modelos compartidos |
| Archivos de `app/` | hasta 3 | hasta ~8 | más |
| Contrato de la API | sin cambio, o un campo aditivo | endpoint o campo nuevo | cambio incompatible o varios endpoints |
| Toca auth, privacidad o concurrencia | no | — | sí (sube un tamaño) |

Manda la señal más alta. Ante la duda entre dos tamaños, el menor: si al empezar resulta más grande, se avisa en una
línea y se sube.

## Qué hace cada tamaño

- **S, rápido.** Lo hace la conversación principal, sin subagentes y con poco razonamiento. Rama `fix/...` o
  `docs/...` desde `origin/dev`, el test del caso (si es una regla) y los tests del archivo tocado en local; la suite
  completa la corre el CI del PR. Sin tabla de casos ni revisor, salvo que toque auth o privacidad. Merge con el CI en
  verde.
- **M, un obrero.** Tabla de casos corta en el cuerpo del PR (o en el backlog si queda como regla), un obrero
  `general-purpose` en sonnet con su worktree (encargo como dice la skill `fabrica`), revisor, CI y merge. Razonamiento
  medio.
- **L, la fábrica.** Spec con tablas y una tanda de preguntas de negocio, esqueleto, carriles en paralelo: skill
  `fabrica` completa. Opus para el spec y el esqueleto (razonamiento alto); sonnet para los carriles.

## Si llega en medio de otra tarea

- Un S que no toca archivos de un carril abierto: va en su propia rama ya, en paralelo.
- Un S o M que toca los archivos de un carril abierto: se le pasa a ese obrero (`SendMessage`) o espera a su merge.
- Un L: se suma al backlog, en la versión que corresponde, y entra en la fábrica.
