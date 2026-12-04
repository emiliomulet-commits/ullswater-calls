# Conversaciones de los chats → Google Sheets

Cada pregunta que alguien hace a cualquier chat de la web (asistente de www, calls, tenders, fichas de licitaciones y ayudas; ES/EN/IT/PT)
se copia como una fila en la hoja de Google **«Ullswater · Conversaciones de los chats de la web»** (Drive de Emilio).

- El Worker `ullswater-ai` (función `sheetLog`) envía cada intercambio a la dirección del secreto `CHAT_LOG_URL`.
  Sin ese secreto no se envía nada (el resto del chat funciona igual).
- `Codigo.gs` es el Apps Script de la hoja: recibe la fila, la añade a la pestaña «Conversaciones» y borra cada noche lo que tenga más de 12 meses.
- Anónimo: código de conversación aleatorio (generado en el navegador, se renueva con «Nueva conversación»), sin IP;
  emails, teléfonos, DNI/NIE e IBAN se sustituyen por [email], [teléfono]… antes de enviarse.
- No se guardan las pruebas automáticas (QA) ni el chat de benchmark.

Columnas: fecha · conversación · nº de pregunta · web · idioma · país · tipo de página · página · título · ficha/código ·
tema detectado · pregunta · respuesta · fuentes · motor · segundos · error · ¿pide ayuda/contacto?

## Puesta en marcha (una vez)

1. Abrir la hoja > Extensiones > Apps Script. Pegar `Codigo.gs` y poner la clave en `CLAVE`.
2. Ejecutar `instalar` (acepta los permisos) y `probar` (debe aparecer una fila de prueba).
3. Implementar > Nueva implementación > Aplicación web. Ejecutar como: yo. Quién tiene acceso: cualquier usuario. Copiar la URL `…/exec`.
4. Cloudflare > Workers > ullswater-ai > Configuración > Variables y secretos > Añadir > tipo Secreto,
   nombre `CHAT_LOG_URL`, valor `<URL …/exec>?k=<CLAVE>`.

Si se cambia el código de Apps Script hay que hacer Implementar > Gestionar implementaciones > editar > Nueva versión (la URL no cambia).
