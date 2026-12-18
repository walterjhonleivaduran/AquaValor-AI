# Resultados seleccionados

| Etapa | Protocolo | Resultados |
| --- | --- | --- |
| Implementación inicial | Recuperación documental, 19 consultas de prueba | Hit@5 BoW y TF-IDF 0,474, E5 0,789, RRF 0,579. MRR@5 E5 0,616 y RRF 0,484. |
| Primera optimización | Siete consultas emparejadas, síntesis y revisión dirigida | 59/59 citas cotejadas en el después. Mediana 0,532 s con la primera incluida. |
| Segunda optimización | Trece consultas, más reporte separado de reserva | 29/29 aspectos en el banco, 9/9 en la reserva. Mediana del banco 0,968 s. Dos respuestas de recuperación generativa respaldada. |
| Tercera optimización | 22 consultas emparejadas, más cuatro reservadas | 29/29 aspectos esperados del banco anterior, 251 citas cotejadas y cinco balances comprobados. Mediana posterior a la primera 0,797 s. |
| Consolidación | Reejecución de la suite original y control local en Chrome | 45 pruebas aprobadas, una advertencia de deprecación de LangGraph. Verificación visual de tarjetas, exploración, contexto, cálculos, fuentes, reinicio y tablero. |

La recuperación inicial evalúa ranking de documentos con juicios congelados. Las optimizaciones evalúan respuestas y usan tamaños, criterios y tratamientos de arranque distintos. Las citas cotejadas verifican correspondencia de fuente y pasaje. El juicio semántico independiente y la validación comercial están pendientes.

Los datos publicados aquí son agregados. Los resultados fuente permanecen en `evaluation/results` con registros separados para cada etapa.
