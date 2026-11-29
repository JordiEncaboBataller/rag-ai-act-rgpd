# Análisis de fallos

Casos observados en la fase 1. Se ampliará en la fase 3 con el conjunto de evaluación completo.

## 1. m05: artículo equivocado por desajuste de vocabulario
- Pregunta: «¿Qué multas pueden imponerse por incumplir las prácticas de IA prohibidas?»
- Esperado: AI Act art. 99 (Sanciones). Recuperados: arts. 100, 101 y 5.
- Medición: con «multas», el art. 99 queda en los puestos 14, 15, 19 y 48 de 424 trozos;
  con «sanciones», en los puestos 1, 2, 11 y 20.
- Causa probable: el art. 99 se titula «Sanciones» y los arts. 100 y 101 «Multas...»;
  el modelo de embeddings sigue el vocabulario superficial.
- Efecto: el LLM responde con seguridad con la cifra de otro artículo (1.500.000 EUR, art. 100).
- A probar: reordenador, búsqueda híbrida (BM25), BGE-M3, más trozos recuperados.

## 2. Similitudes muy juntas
En m05 todo el ranking va entre 0,84 y 0,89. El umbral de rechazo no se puede fijar a ojo:
hay que calibrarlo con el conjunto de evaluación.

## 3. Respuesta correcta en forma, pobre en contenido (m08, por confirmar)
Cita el art. 37 pero no enumera cuándo es obligatorio designar un delegado de protección de datos.

## 4. Posible mezcla de artículos (m09, por confirmar)
Atribuye al art. 7 un derecho («que se limiten los datos») que parece del art. 18.

## 5. Ruido entre reglamentos (m07, m10)
Para preguntas de RGPD se recuperan también artículos del AI Act (36, 27).