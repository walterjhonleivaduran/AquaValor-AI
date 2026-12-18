# Banco de evaluación documental

El equipo técnico redactó 25 consultas y las anotó contra localizadores comprobables en los originales. Las consultas dirigidas a un documento miden hallazgo de referencias, no validación industrial. El conjunto de desarrollo tiene seis consultas. El conjunto de prueba tiene diecinueve y no comparte documentos etiquetados con desarrollo. Varias preguntas apuntan a un mismo estudio. Los documentos del corpus permanecen juntos en el índice para ambos conjuntos.

Los juicios son binarios e incompletos. Se registran documento, localizador físico y ancla breve de verificación. En la corrida principal se mide recuperación a nivel de documento. Las localizaciones se comprueban además al congelar el banco. La selección de referencias y etiquetas se hizo mediante inspección de fuentes, sin usar rankings del sistema como etiquetas. El banco no acredita doble anotación humana independiente. Las consultas de perfil son casos de prueba redactados y sus valores esperados provienen del texto de entrada.

Los estimadores de ranking incluyen los documentos etiquetados como denominador. Precision@5 divide por cinco. Recall@5 no estima exhaustividad bibliográfica cuando faltan juicios. El repositorio mantiene el corpus autorizado, los textos completos y los índices en almacenamiento local.
