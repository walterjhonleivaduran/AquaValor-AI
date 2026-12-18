# Manual de ejecución y demostración

## Uso de la aplicación

1. Ejecuta Streamlit con el comando del README en PowerShell y abre http://127.0.0.1:8501.
2. Selecciona un caso público o escribe la especie, fracción y conservación. Agrega escala y equipo si conoces esos datos.
3. Revisa los pasajes citados. Abre cada vínculo y localiza la página física, bloque HTML, sección JATS o posición JSON-stat. Los pasajes se conservan en el idioma de origen.
4. Usa «Explorar alternativa» para revisar criterios cubiertos, supuestos y datos faltantes. Si se comparan varias rutas, lee la cobertura junto con el estado técnico, comercial y económico.
5. Cambia a «Indicadores» para ver los resultados que ya existan en evaluation/results.

## Guion de demo en vivo

| Consulta | Qué mostrar | Comprobación |
| --- | --- | --- |
| Gelatina de piel de tilapia | Método o conservación descritos | La página física sustenta el pasaje citado |
| Hidrolizado de residuos frescos de anchoveta | Comparación piloto o condiciones de manejo | Distinguir fresco al origen y congelado antes del ensayo |
| Biocalcio de espinas de atún | Caracterización o tratamiento experimental | Evitar extrapolar a grado sanitario o efecto clínico |
| Importaciones HS 350300 | Instantánea Eurostat filtrada por período | Verificar EUR frente a unidades de 100 kg |
| Precio exacto de biocalcio en Coishco | Abstención por falta de precio verificable | Diferenciar partida agregada de producto y grado |
| Material fuera de alcance | Aclaración y abstención | La respuesta no atribuye resultados al material |

Conserva abierta la página en la primera consulta. La carga inicial de pesos puede tardar varios segundos en CPU. Las consultas de ejecución se registran por identificador de traza y estado en la evaluación reproducible. La aplicación no guarda las consultas libres en disco.

## Diagnóstico

- Estado «componente indisponible» durante la búsqueda. Comprueba los ZIP y el XLSX en su dominio y vuelve a ejecutar ingesta e indexación. Revisa el manifiesto de activación.
- Estado estricto sin Prompt Guard. Ejecuta la comprobación de bootstrap con acceso oficial. Usa el modo por reglas solo con autorización y con el aviso visible.
- DLL de inferencia con 0xC000001D. Usa la rueda verificada y vuelve a probar. El comando python -c "import llama_cpp; llama_cpp.llama_backend_init()" comprueba el inicio del backend.
- Citas sin coincidencia literal. Abre la fuente, verifica página y contexto, y prueba una reformulación. Conserva la abstención si los datos siguen siendo insuficientes.
