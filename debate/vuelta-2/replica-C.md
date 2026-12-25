# Réplica C2: el borde pasa de plan a respaldo

## Lo que medí

Páginas que llegan a ritmo fijo a Python, sin caché de Vercel ni ETag, con cuatro mesas guardando. 0,5 CPU, base a 2,4 ms [M]. Cien por segundo son 500 personas cada 5 s (cuenta).

| La página pide | Páginas/s | p95 al guardar, ms (por corrida) | CPU del límite |
|---|---|---|---|
| Nada | 0 | 66 | 9 % |
| Foto de A, 1 pedido | 300 | 106, 74 | 32 % |
| Foto de A, Kike sin cambios | 10 | 107, 80 | 27 % |
| Resumen, los 3 pedidos de A | 20 | 190, 152 | 80 % |
| Resumen, los 3 pedidos de A | 40 | **5.591, 4.502** | 100 % |
| Mi borde, 1 pedido | 300 | 81 | 30 % |

## Contra A

- **«El resumen empata» no aguanta.** A midió unas 10 páginas por segundo; con 40 se hunde, porque arrastra `/categories`. Pedido solo, a 100, dio 108 ms (una corrida) [M].
- **Un número suyo falla en su contra.** Con Kike sin cambios y 20 páginas informó 459 ms; a ritmo parecido obtuve 107 y 80. Sospecho de su cliente de prueba [S].
- **No cuenta los bytes.** Su resumen pesa 48 KB; con gzip, 2,9 [M]. `app/` no comprime [C]. Render Hobby incluye [5 GB de salida al mes](https://render.com/docs/outbound-bandwidth) y sin tarjeta apaga los servicios [L]. A 100 páginas por segundo duran 17 minutos; con gzip, casi 5 horas (cuentas).
- **La caída queda a medio diseñar.** El último dato bueno no puede vivir en la memoria de una instancia. Además, `client.ts` espera 90 s [C]: con Render colgado, llegaría tarde.

## Contra B

- **El compilador no es exclusivo de Rust.** Escribí en Python los siete `match` de su núcleo con `assert_never` y agregué «expulsado»: mypy y pyright marcaron 7 de 7 [M]. B comparó Rust exhaustivo con Python sin esa forma.
- **Su mejor idea no necesita Rust.** Para la cola sin señal, `round_number` ya rechaza repetidos [C].
- Admite no tener un problema probado para su paso 5: sobra.

## Lo que dicen contra mí

- **«Nombres de menores en otro servicio.»** Cierto. Vercel ya los recibe: guardar la copia allí no suma proveedor.
- **`use cache: remote`.** Como caché principal en Hobby no alcanza: [cuenta unidades de 8 KB](https://vercel.com/docs/runtime-cache) [L], 48 KB son 6, y el millón de lecturas mensual dura 28 minutos a 100 páginas por segundo (cuenta). **Como última copia buena sí:** comprimida, escrita a lo sumo cada 30 s por instancia y leída solo si Render falla. Vercel puede desalojarla [L].

## Concesiones

1. Por carga, Cloudflare no hace falta: la foto aguantó 300 páginas por segundo con un tercio de su CPU.
2. Escribí que «el resumen en Python gana». A 40 páginas por segundo, no.
3. Con Kike sin cambios y 20 páginas por segundo, mi borde local sirvió 225 de 300, con p95 de 3,5 s; la foto, las 300, con 0,1 s [M, una corrida cada uno].
4. Si Render cae, mi borde salva al público, no a la mesa. A ella solo la atiende el paso 6 de B.

## Postura final

Cambio: **la base es A**, con cuatro agregados.

1. Resumen de un solo pedido, con gzip y ETag.
2. Última copia buena en la caché compartida de Vercel, con su edad a la vista.
3. Espera de unos 3 s en lo público, cuando Render ya no duerma.
4. La cola sin señal de B, en TypeScript, si la mesa confirma el problema.

Cloudflare entra solo si esa copia no sobrevive a una caída, o si se quieren cientos de pantallas SSE directas. Rust, por ahora, no; `assert_never`, sí.

## La prueba más barata

Una hora con `dev`, una vista previa de Vercel y 20 teléfonos:

- **Contar pedidos y bytes en Render por página vista:** cuánto absorbe Vercel.
- **Apagar Render cinco minutos:** si se sigue viendo la última copia, sobra Cloudflare; si no, vuelve mi borde.
- **Poner en modo avión el celular de la mesa:** si eso pasa en un torneo real, la cola de B va primero.
