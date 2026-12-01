# Medición de la fase 2

Fecha: 2026-12-01. Mismas 11 preguntas manuales y misma configuración que la fase 1
(qwen2.5:3b en CPU, multilingual-e5-small, top 4, 250 tokens), más rechazo por umbral (0,867),
validación de citas y hasta 2 reintentos.

| Métrica | Fase 1 | Fase 2 |
| --- | --- | --- |
| Esperado entre lo recuperado | 10/11 | 10/11 |
| Esperado citado | 10/11 (comprobado con regex) | 10/11 (citas validadas contra lo recuperado) |
| Preguntas válidas rechazadas por error | no existía | 0/11 |
| Preguntas fuera del corpus rechazadas | no existía | 12/12 (las mismas de la calibración) |
| Respuestas que necesitaron reintento | no existía | 0/11 |
| Latencia media | ≈22 s | 22,0 s (20,6 s sin la primera, que carga el modelo) |
| Tokens de entrada | — | 1.035-2.050 (media ≈1.640) |
| Tokens generados | — | 44-178 (media ≈92) |

Observaciones:
- Margen del umbral: la pregunta válida más baja puntúa 0,870 y la rechazada más alta 0,863.
  Calibrado con 24 preguntas; hay que recalibrarlo en la fase 3 con datos independientes.
- La validación nunca se activó en esta muestra: el modelo cumplió el formato a la primera.
- La validación comprueba que lo citado estaba recuperado, no que respalde la respuesta
  (ver m09 y m05 en `docs/failure-analysis.md`).
- La latencia depende sobre todo de los tokens de entrada (≈10 ms cada uno, frente a ≈35 ms por
  token generado), así que `TOP_K` y el tamaño de los trozos son las palancas.