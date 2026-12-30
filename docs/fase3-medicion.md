# Medición de punta a punta (fase 3)

Fecha: 2026-12-30. `eval/run_e2e.py` con la API real (qwen2.5:3b en CPU, multilingual-e5-small, top 4,
umbral 0,860). Partición `test` (30 preguntas nuevas) y las preguntas «cercanas» de `dev` (14).

## Resultados automáticos

| Métrica | test (30) | cercanas de dev (14) |
| --- | --- | --- |
| Preguntas del corpus respondidas | 20/20 | — |
| Con el artículo esperado entre las fuentes citadas | 18/20 (90 %) | — |
| Preguntas de fuera rechazadas | 10/10 | 13/14 (93 %) |
| · por el umbral / por el modelo | 9 / 1 | 11 / 2 |
| Respuestas con reintento de validación | 0 | 0 |
| Latencia media (solo las que llaman al LLM) | 15,4 s | 17,0 s |
| Tokens generados (media) | 72 | 41 |

El umbral deja pasar cuatro preguntas «cercanas» (`c01`, `c05`, `tc04`, `nc03`) y el modelo frena tres
(responde «No tengo información sobre eso.»). La cuarta, `c01`, se respondió con una atribución falsa
(ver abajo).

## Revisión manual de las 20 respuestas de test (a mano, contra el texto del artículo)

Es una lectura del autor, no un juez automático; con 20 respuestas, una más o menos mueve 5 puntos.

| Veredicto | Casos | N |
| --- | --- | --- |
| Correcta | n01, n02, n04, n06, n07, n11, n12, n13, n15, n16, n17, n20 | 12 |
| Correcta pero superficial o incompleta | n03, n05, n09, n10, n14, n18 | 6 |
| Incorrecta | n08, n19 | 2 |

Detalle de lo que no es correcta del todo:
- **n08 (incorrecta).** Pregunta por ante quién se reclama. El art. 77 dice «ante una autoridad de control»
  (residencia habitual, lugar de trabajo o de la infracción). La respuesta añade «la autoridad de vigilancia del
  mercado» (concepto del AI Act) y «ante un responsable o encargado», y cita el art. 80 en vez del 77, que sí
  estaba entre lo recuperado.
- **n19 (incorrecta).** El art. 13 (información a los responsables del despliegue) quedó en el puesto 6 de
  la recuperación, tras trozos del Anexo VIII. La respuesta describe el art. 26.5 (vigilar el sistema), no lo que
  se pregunta.
- **n05 (incompleta).** Cita el art. 32 pero describe sobre todo el art. 25 (minimización, accesos) y no menciona
  el cifrado, la resiliencia ni la restauración de la disponibilidad.
- **n03 (omisión).** En el supuesto c) del art. 18.1 omite «pero el interesado los necesite para reclamaciones»,
  con lo que el supuesto queda sin sentido.
- **n09.** Dice «como mínimo 16 años» y omite que los Estados pueden rebajarlo hasta 13.
- **n10.** Atribuye a «microempresas y pymes» la elaboración de códigos de conducta; el art. 40 solo las
  menciona como destinatarias de las necesidades que hay que tener en cuenta.
- **n14, n18.** Correctas pero muy generales.

## Fallo de las preguntas de fuera: c01
«¿Qué dice la Ley Orgánica 3/2018 española sobre el consentimiento de los menores?» pasa el umbral (0,862)
y el modelo responde «La Ley Orgánica 3/2018 establece que para menores de 16 años...», con el contenido del
art. 8 del RGPD atribuido a una ley que no está en el corpus. La validación lo acepta porque la única cita
(RGPD, Artículo 8) estaba entre lo recuperado: comprueba la etiqueta, no que lo afirmado salga del texto.

## Conclusiones
- Rechazo: el umbral frena lo evidente y el modelo frena parte de lo dudoso, pero de las cuatro
  «cercanas» que pasan el umbral, una se cuela con una respuesta engañosa.
- Calidad: con 20 respuestas, 12 correctas, 6 incompletas y 2 incorrectas. Ambos errores graves tienen un
  patrón: el modelo mezcla contenido de otro artículo o de otro reglamento y la validación de citas no lo ve.
- Próximos pasos medibles: (1) mejorar la recuperación de los casos con el artículo en el puesto 2-6 y el
  ruido de anexos (`n19`, `m04`); (2) una comprobación de fidelidad que detecte normas nombradas en la
  respuesta que no están en el contexto (habría parado `c01` y `n08`).
