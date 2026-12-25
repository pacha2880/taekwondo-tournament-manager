# Reglas del debate

**La pregunta de Pacha:** «Evalua la posibilidad de optimizar todo el backend, nos conviene hacer micro optimizaciones iterativamente o migrarlo a
rust? Considera que tenemos muchos recursos y tiempo para hacerlo. Igual estoy pensando pasarlo de render a workers de cloudfare. Piensa esas tres.»

- Tres vueltas. En cada una, tres posturas escritas por agentes sin memoria de las anteriores ni de las otras.
- **Reiniciar es reiniciar.** Una vuelta recibe `hechos.md`, `plataformas.md` y las lecciones de la anterior: hechos nuevos, argumentos que se cayeron y preguntas sin
  responder. No recibe quién iba ganando ni lee los archivos de esa vuelta.
- Cada vuelta tiene dos tiempos: `postura-*.md` (sin ver a las otras) y `replica-*.md` (ataca a las otras dos, contesta, concede y deja su postura final).
- Las posturas pueden cambiar de forma entre vueltas y combinarse. Conceder no es perder. No se busca empate ni ganador: eso queda para `recomendacion.md`.
- Hay tiempo y recursos de sobra, así que «es mucho trabajo» no alcanza para descartar nada. Sí cuentan el riesgo para un torneo real, el beneficio que alguien
  notaría y lo que cuesta mantenerlo después.
- Cada afirmación dice si es **medida**, **leída** o **supuesta**. Un número sin fuente no vale.

## Quiénes viven con la decisión

Pacha programa el backend con agentes de Claude y conoce mucho C++; el equipo es Pacha, Kike (frontend, consume el contrato OpenAPI) y Abel (el cliente, organiza torneos). La mesa de
control carga rounds desde el celular, con mala señal, el día del torneo. Hay datos de menores.
