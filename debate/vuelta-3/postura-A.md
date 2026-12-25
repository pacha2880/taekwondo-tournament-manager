# Postura A, vuelta 3: el mínimo que cumple, y parar

## Tesis

Python se queda en Render. Bastan cuatro cambios, unas 80 líneas, sin tocar el contrato. Después, optimizar no lo nota nadie. Lo que sobra rinde más en publicar, decidir reglas y ensayar en el local.

La lectura pública más chica que encontré no necesita a Kike, ni Cloudflare, ni resumen, ni foto. Es una **copia corta de cada respuesta pública** en el proceso: 68 líneas (`/tmp/a-3/copia.py`). Vale 1 s, o 5 si nadie escribió. Se renueva por detrás, de a dos. Si la base falla, sirve hasta 120 s. Lo que lleva token no pasa por ella.

## Lo que medí

[M] 0,5 CPU, base a 2,4 ms, cuatro mesas guardando un round por segundo cada una, sin caché delante.

| Lo que llega a Python | Páginas/s | p95 al guardar |
|---|---|---|
| Nada | 0 | 67 y 69 ms |
| Página de hoy, 61 pedidos, con copia | 20 | 65 a 77 ms (5 corridas) |
| Lo mismo | 40 | 85 a 92 ms (3) |
| Resumen por categoría, **sin** copia | 40 | 5.397 y 7.404 ms |
| Resumen, con copia | 300 | 71 y 74 ms |
| 70 % llaves al azar, 30 % torneo con resumen, con copia | 100 | 88 a 116 ms (4) |

- [M] Nadie había medido la mezcla de llaves, y es la carga más dura. Sin copia, con 20 por segundo dio 5.212 ms (1). Renovar por detrás es necesario: sin eso, la copia se hundió con 100 (7.103 ms).
- [M] Con esa mezcla, un round tardó en verse en la API 1,1 s de mediana y 2,6 como máximo (14 rounds).
- [M] El JSON fue igual en 376 rutas, salvo el orden de los combates. Con la base cortada 20 s, una llave ya copiada siguió dando 200; una sin copia, 500.

## Plan, en orden

1. **La copia**, 68 líneas más pruebas. Alcanza con p95 al guardar de 100 ms o menos y 40 páginas por segundo.
2. **Inscripciones, una línea** en `_select_registrations`: cargar juntos atleta y club. [M] Baja de 973 a 44 ms, con el mismo JSON.
3. **Vigilante de correos, una constante:** de 60 s a una hora. Por cuenta, Neon pasa de 182 a unas 15 CU-hora al mes por esta causa. El correo de cierre saldría hasta una hora tarde: lo decide Abel. Alcanza si Neon se duerme sin visitas.
4. **Kike, unas 10 líneas** en `match-score-form.tsx`: atrapar el fallo de red de `addRound`, conservar los puntos y ofrecer reintentar. [L] React manda ese error al [límite de error](https://react.dev/reference/react/useActionState). Alcanza si en modo avión los puntos siguen en pantalla.

Además, Render Starter el mes del torneo.

**Del N+1, lo que no.** La cola y `/live` bajan de unos 300 ms a 40 y 54 [M], pero el frontend todavía no las pide [C]: se hace cuando Kike las adopte. La llave baja de 71 a 29 ms sin ayudar a la mesa.

**PARAR:** los cuatro puestos, y un ensayo de una tarde con p95 al guardar de 100 ms o menos en el servidor y ningún `500`. Se reabre si un torneo real pasa de 150 ms.

## Dónde poner lo que sobra

1. **Publicar.** [C] Producción está en 0.10.0 y cuatro versiones esperan en `dev`.
2. **Reglas en duda de `docs/BACKLOG.md`.** [M] En tres torneos de prueba, Festival da del 29 al 33 % de los puntos. Si falta el 15 % de esos niños y no suman, cambia el club campeón en el 36, 43 y 1 % de 200 sorteos. [S] El 15 % y el reparto son inventados. Después, las otras dudas de nivel A.
3. **Ensayo en el local:** cuatro celulares, su señal, un corte y un reinicio.

## Qué gana cada uno

La **mesa** guarda igual con público y no pierde lo escrito. El **público** ve la última copia si cae la base. **Kike** no recibe un contrato nuevo. **Abel** tiene un ranking defendible. **Pacha** mantiene un archivo más, no otra plataforma.

## Riesgos y lo que no resuelve

- La copia suma hasta 5 s de retraso, más los de Next y la página.
- Con 100 páginas por segundo la CPU queda casi llena; con mesas más lentas medí 177 ms (39 rounds).
- **El hueco mayor:** el admin va con token, no usa la copia y pide 58 llaves. Si el ensayo lo muestra, el quinto cambio es el resumen, unas 35 líneas y Kike.
- Sin servidor no hay copia; sin servidor o sin señal, la mesa no guarda.
- No medí la memoria con la copia llena (500 respuestas).

## Qué me haría abandonarla

- El ensayo pasa de 150 ms aun con el resumen.
- Abel necesita cargar rounds sin internet: ahí manda el celular.
- Varios torneos grandes a la vez no caben en 1 CPU.
