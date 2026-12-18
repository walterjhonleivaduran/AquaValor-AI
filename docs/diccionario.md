# Diccionario de datos y estratificación

| Carpeta | Contenido |
| --- | --- |
| data/raw/tech | P05_Corpus_documental.zip y P05_Inventario_del_corpus.xlsx |
| data/raw/econ | Corpus_Economico_Comercial_P05.zip e Inventario_Base_Economico_Comercial_P05.xlsx |
| data/manifests | Punteros ingested y active por dominio |
| data/derived/tech | Manifiestos privados, tecnico_cientifica.db, matrices y vectores por versión |
| data/derived/econ | Manifiestos privados, economico_comercial.db, matrices, vectores y serie estructurada |
| evaluation/benchmark | Consultas, localizadores y juicios de relevancia documentales |
| evaluation/results | EDA, auditoría, métricas y trazas de consultas de demostración |

| Campo o grupo | Tipo, procedencia y definición |
| --- | --- |
| document_id | Texto estable con namespace tech o econ. El ID original queda en el nombre del archivo. Las fuentes tabulares conservan también la variante del archivo. |
| title, authors, year, doi, source_url | Metadatos del inventario y manifiesto. Año y DOI pueden estar ausentes. La URL se valida como HTTP o HTTPS. |
| sha256, version, license, active | Huella del original, corte lógico, términos declarados y estado de selección. Los registros excluidos mantienen su motivo. |
| chunk_id, locator, offset | Pasaje estable derivado de documento, huella, localizador y desplazamiento. La página física se registra únicamente en PDF. |
| original_span, clean_text, lexical_tokens | Texto extraído, texto con normalización de Unicode y tokens lematizados cuando existe modelo para el idioma. |
| protected_spans, flags | Cifras, intervalos, taxones y fórmulas reconocidos, y marcas de calidad o de extracción. |
| evidence_id, kind, corpus_version | Identificador de cita y clase chunk, relation o sql, con corte de procedencia. |
| species, fraction, state, scale, amount | Perfil de entrada con valor, origen y fragmento que respalda el valor explícito. No evaluado se guarda como nulo. |
| predicate, polarity, source, target | Arista del grafo con oración original, participantes y polaridad. Una conexión recuperada no demuestra nuevos hechos. |
| hs, period, reporter, partner | Código de seis dígitos, mes AAAA-MM, área informante y país socio en Eurostat. |
| indicator, value, unit, source_position | Medida de valor en EUR o cantidad en 100 kg, valor de la observación y posición del cubo JSON-stat. |
| criteria, weights, coverage, score | Valores 0–1 o nulos. La cobertura suma los pesos observados. El valor de MCDA requiere cobertura suficiente. |

El inventario técnico conserva especie, conservación, proceso y tipo de evidencia. El inventario comercial registra país, grado o familia, limitaciones, acceso y licencia, además de productos y fechas. Los enlaces sin copia siguen siendo referencias. El dataset S012 queda excluido mientras sus términos específicos permanezcan sin confirmar.

Los archivos originales, la base y los índices que incorporan fragmentos se mantienen en privado.
