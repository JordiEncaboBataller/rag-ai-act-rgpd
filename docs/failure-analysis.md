# Análisis de fallos

Casos observados en la fase 1 (mediciones del 2026-11-29 y del 2026-11-30). Se ampliará en la
fase 3 con el conjunto de evaluación completo.

## 1. m05: artículo equivocado por desajuste de vocabulario
- Pregunta: «¿Qué multas pueden imponerse por incumplir las prácticas de IA prohibidas?»
- Esperado: AI Act art. 99 (Sanciones). Recuperados: arts. 100, 101 y 5.
- Medición: con «multas», el art. 99 queda en los puestos 14, 15, 19 y 48 de 424 trozos;
  con «sanciones», en los puestos 1, 2, 11 y 20.
- Causa probable: el art. 99 se titula «Sanciones» y los arts. 100 y 101 «Multas...»;
  el modelo de embeddings sigue el vocabulario superficial.
- Efecto: el LLM responde con seguridad con la cifra de otro artículo. La cifra equivocada es
  la del art. 100.2 (hasta 1.500.000 EUR, multas a las instituciones, órganos y organismos de
  la Unión). La correcta es la del art. 99.3: hasta 35.000.000 EUR o, si el infractor es una
  empresa, hasta el 7 % de su volumen de negocios mundial.
- Se repite igual tras indexar los anexos (2026-11-30).
- A probar: reordenador, búsqueda híbrida (BM25), BGE-M3, más trozos recuperados.

## 2. Similitudes muy juntas
En m05 todo el ranking va entre 0,84 y 0,89. El umbral de rechazo no se puede fijar a ojo:
hay que calibrarlo con el conjunto de evaluación.

## 3. m08: respuesta incompleta (fallo de generación)
Cita el art. 37 pero enumera dos de los tres casos del art. 37.1 (b y c) y omite el a)
(el tratamiento lo lleva a cabo una autoridad u organismo público). El caso a) está en el
primer trozo del artículo (`rgpd-art37-0`).
- Resultado de `eval/probe.py`: los dos trozos del art. 37 están entre los 4 primeros
  (parte 1 en el puesto 1, parte 0 en el 2), así que el modelo recibe el caso a). No es un
  fallo de recuperación: el modelo de 3B omite un caso al resumir.
- A probar: otro modelo, o pedirle que enumere todos los apartados del artículo.

## 4. Posible mezcla de artículos (m09, por confirmar)
Atribuye al art. 7 un derecho («que se limiten los datos») que parece del art. 18.
No se ha reproducido en la medición del 2026-11-30 (no aparece en los primeros 400 caracteres
de la respuesta). Pendiente de revisar la respuesta completa.

## 5. Ruido entre reglamentos (m07, m10)
Para preguntas de RGPD se recuperan también artículos del AI Act (36, 27).

## 6. m03: condición mal copiada («o» en lugar de «y»)
- Pregunta: «¿Cómo se clasifica un sistema de IA como de alto riesgo?»
- El art. 6.1 exige que el sistema «reúna las dos condiciones» (a y b). La respuesta dice
  «cumple con las condiciones de la letra a) o b)».
- Causa probable: el modelo de 3B parafrasea mal una conjunción.
- A probar: otro modelo, o pedirle que cite el texto literal en los requisitos legales.

## 7. Ruido del Anexo III (m04)
La pregunta sobre alfabetización en IA devuelve entre las fuentes el Anexo III y el art. 50,
sin relación con el tema. Probablemente las listas largas del Anexo III, llenas de «sistemas
de IA», puntúan alto con preguntas genéricas. No afectó a la respuesta, pero ocupa un hueco de
los 4 trozos recuperados. A medir en la fase 3: con qué frecuencia aparecen anexos en preguntas
que no los necesitan.

## 8. m09: contenido de otro artículo atribuido al art. 7 (fase 2)
La respuesta del 2026-12-01 incluye la edad mínima para consentir (16 años, reducible a 13),
que corresponde al art. 8, pero la única cita es el art. 7. La validación solo comprueba que lo
citado estaba entre lo recuperado, no que respalde cada frase. A medir en la fase 3 con la
métrica de fidelidad.

## 9. m03 y m05 se mantienen con validación (fase 2)
m03 sigue diciendo «letra a) o b)» en lugar de «las dos condiciones». m05 cita el art. 100,
que estaba recuperado, así que la validación no tiene nada que corregir: el fallo es de
recuperación (ver el punto 1).

## 10. Latencia dominada por el contexto (fase 2)
Con qwen2.5:3b en CPU, ≈10 ms por token de entrada frente a ≈35 ms por token generado. Con
1.000-2.000 tokens de contexto, procesarlo supone ≈80 % del tiempo. Variantes a medir: `TOP_K`
más bajo y trozos más pequeños, comparando el efecto en la recuperación.

## 11. c01: atribución falsa de una ley que no está en el corpus (fase 3)
Pregunta sobre la LO 3/2018 española. La respuesta dice «La Ley Orgánica 3/2018 establece...» con el
contenido del art. 8 del RGPD, y cita solo ese artículo. Pasa el umbral (0,862) y la validación de
citas. Ver docs/fase3-medicion.md.

## 12. n08: contenido de otro reglamento en una respuesta del RGPD (fase 3)
Dice que se puede reclamar ante «la autoridad de vigilancia del mercado» (AI Act) y cita el art. 80
en lugar del 77. Es la mezcla de reglamentos de los puntos 4 y 5 con consecuencias en el contenido.

## 13. n19: el art. 13 queda en el puesto 6 por ruido de anexos (fase 3)
Delante del art. 13 salen trozos del Anexo VIII (mejor puntuación 0,920). Mismo patrón que m04 (punto 7):
los anexos con listas largas puntúan alto con preguntas genéricas.
