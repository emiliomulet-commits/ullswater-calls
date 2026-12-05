# Conversaciones de los chats → Google Sheets

Cada pregunta que alguien hace a cualquier chat de la web (asistente de www, calls, tenders, fichas de licitaciones y ayudas; ES/EN/IT/PT)
acaba como una fila en la hoja de Google **«Ullswater · Conversaciones de los chats de la web»**, en la carpeta de Drive
**ULLSWATER_CHATS_WEB_ANCLA** de Emilio.

- El Worker `ullswater-ai` (función `sheetLog`) guarda cada intercambio en la tabla D1 `chat_log` (12 meses, purga diaria del cron).
- `GET /chatlog?after=<id>&k=<clave>` devuelve hasta 500 filas nuevas. La clave está en la tabla D1 `config` (k = `chatlog_key`), nunca en el repo.
- `Codigo.gs` es el Apps Script de la hoja: cada 10 minutos llama a `/chatlog` y añade las filas; cada noche borra lo de más de 12 meses.
- Anónimo: código de conversación aleatorio (generado en el navegador, se renueva con «Nueva conversación»), sin IP;
  emails, teléfonos, DNI/NIE e IBAN se sustituyen por [email], [teléfono]… antes de guardarse.
- No se guardan las pruebas automáticas (QA) ni el chat de benchmark.
- Las preguntas anteriores al 5-dic-2026 se cargaron desde la tabla `questions` (sin respuesta, conversación «antiguo»).

Columnas: fecha · conversación · nº de pregunta · web · idioma · país · tipo de página · página · título · ficha/código ·
tema detectado · pregunta · respuesta · fuentes · motor · segundos · error · ¿pide ayuda/contacto?

## Puesta en marcha (una vez)

1. Abrir la hoja > Extensiones > Apps Script. Pegar `Codigo.gs` y poner la clave en `CLAVE`.
2. Ejecutar `instalar` y aceptar los permisos de Google (leer/escribir la hoja, conectarse a un servicio externo, activadores).
