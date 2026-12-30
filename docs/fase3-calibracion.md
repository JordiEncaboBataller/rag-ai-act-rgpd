# Calibración del umbral de rechazo (fase 3)

Fecha: 2026-12-30. Medido con `eval/retrieval_eval.py` (multilingual-e5-small, índice de 461 trozos).

## Qué se hizo
En la fase 2 el umbral (0,867) se calibró con 24 preguntas. En la fase 3a se escribieron 30 preguntas
nuevas (partición `test`) para comprobarlo. No se mantuvo:

| Con umbral 0,867 | dev (35) | test (30) |
| --- | --- | --- |
| Preguntas del corpus respondidas | 100 % | 90 % |
| Preguntas de fuera rechazadas | 100 % | 90 % |
| Margen (mín. dentro − máx. fuera) | +0,008 | −0,016 |

Las puntuaciones de las preguntas válidas y las de fuera del corpus se solapan: `t06` («protección de
datos desde el diseño», 0,853) y `t01` (0,862) puntúan por debajo de `tc04` («Data Act», 0,869),
`c05` (orden ejecutiva de EE. UU., 0,863) y `c01` (LO 3/2018, 0,862).

## Qué se decidió
Esas 30 preguntas ya se habían visto, así que pasan a `dev` (65 preguntas: 43 del corpus, 22 de fuera)
y se escribieron otras 30 nuevas como `test`. El umbral se fija con `dev`; `test` solo se mide.

Con las 65 preguntas, la similitud del mejor trozo separa bien los dos grupos (AUC 0,994), pero no hay
un umbral que acierte siempre:

| Umbral | Válidas rechazadas | Fuera que pasan |
| --- | --- | --- |
| 0,850 | 0/43 | 5/22 |
| 0,858–0,860 | 1/43 | 3/22 (`tc04`, `c05`, `c01`) |
| 0,865–0,867 | 2/43 | 1/22 (`tc04`) |
| 0,870 | 3/43 | 0/22 |

Se elige **0,860**: las dos equivocaciones no cuestan lo mismo. Una pregunta válida rechazada se pierde;
una de fuera que pasa todavía tiene que superar al propio modelo (que debe responder «No tengo
información sobre eso.») y la validación de citas. Si esa segunda línea de defensa funciona se mide con el
LLM (`eval/run_e2e.py`, fase 3b), no con este script.

Limitaciones: con 43 y 22 preguntas, un solo caso mueve 2-5 puntos; el umbral sale de las mismas
preguntas con las que se evalúa `dev`; y el CI corre en otra CPU, donde las similitudes pueden variar
en la tercera cifra decimal.

## Comprobación con preguntas nuevas
Con el umbral 0,860 y las 30 preguntas nuevas de `test` (20 del corpus, 10 de fuera), medido el 2026-12-30:

| Métrica | dev (65) | test (30) |
| --- | --- | --- |
| hit@4 | 95 % | 95 % |
| MRR | 0,855 | 0,850 |
| Válidas rechazadas por error | 2 % (1/43) | 0 % |
| Fuera rechazadas | 86 % (19/22) | 90 % (9/10) |
| Cercanas rechazadas | 79 % | 83 % |

El umbral se mantiene con preguntas que no se usaron para fijarlo. Las preguntas de fuera que pasan
son todas «cercanas» (`c01`, `c05`, `tc04` en `dev`; `nc03` en `test`): el umbral solo las frena a medias y
la segunda línea de defensa es el propio modelo. Fallo nuevo de recuperación: `n19` (AI Act art. 13 en el
puesto 6; delante salen trozos del Anexo VIII, el mismo ruido de anexos que `m04`).

## Otros hallazgos de recuperación (hit@4 en dev: 95 %, MRR 0,855)
- El artículo esperado suele estar en el puesto 2-4 cuando falla el primero: `t03` (RGPD 13 tras el 15),
  `t04` (RGPD 28 tras el 29), `t06` (RGPD 25 tras el 37), `t13` y `t14` (AI Act 53 y 51 tras el 55),
  `d11` (AI Act 9 tras el 8).
- Siguen fuera de los 4 primeros: `m05` (art. 99, desajuste «multas»/«sanciones») y `d10` (RGPD 24; la
  pregunta es ambigua, las obligaciones del responsable están repartidas en los arts. 24, 25, 30 y 32).
