# ullswater-mcp · conector MCP «Ullswater · Funding & Tenders»

Servidor MCP remoto y público para usar los datos de Ullswater desde ChatGPT, Claude, Gemini y Perplexity.

- **URL:** `https://mcp-funding-tenders.ullswaterinvestments.com/mcp` (Streamable HTTP, sin estado, respuestas JSON)
- **Portada con instrucciones:** `https://mcp-funding-tenders.ullswaterinvestments.com/`
- **Uso (v1.2):** abierto, sin cuenta y de solo lectura, con dos límites diarios:
  - **Sin clave:** `LIMITE_IP` consultas al día por IP (200). Las peticiones de Claude, ChatGPT y otros asistentes salen de
    servidores compartidos, así que una IP agrupa a muchos usuarios. La IP se guarda solo como hash diario.
  - **Con clave gratuita:** `LIMITE_CLAVE` consultas al día por clave (30). La clave va al final de la URL del conector
    (`/mcp?key=ull_…`) o en `Authorization: Bearer`. Solo se guarda su hash (tabla `mcp_claves`). Una clave puede ser ilimitada.
  - Contadores en la tabla `mcp_uso` de D1 `ullswater-ai-ue`, que se limpia a los 7 días.

## Claves gratuitas (administración)

Necesita el secreto `ADMIN_TOKEN` en el Worker (panel de Cloudflare → ullswater-mcp → Settings → Variables → Secret).

```
# crear (la clave se muestra una sola vez)
curl -X POST https://mcp-funding-tenders.ullswaterinvestments.com/admin/claves -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" -d '{"email":"cliente@empresa.com","empresa":"Empresa SL"}'
# listar (sin las claves)
curl https://mcp-funding-tenders.ullswaterinvestments.com/admin/claves -H "Authorization: Bearer $ADMIN_TOKEN"
# revocar por prefijo (los 10 primeros caracteres) o por clave
curl -X POST https://mcp-funding-tenders.ullswaterinvestments.com/admin/claves/revocar -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" -d '{"prefijo":"ull_1a2b3c"}'
```
Añade `"ilimitada": true` al crear para suscriptores sin límite. Pendiente: formulario público de alta en la web.

## Herramientas

| Herramienta | Datos (los mismos JSON públicos de las webs, con caché de 1 h) |
|---|---|
| `buscar_convocatorias_ue` | calls.ullswaterinvestments.com/data/calls.json |
| `resumen_convocatoria_ue` | ídem, con enlace a `/call/<slug>/` |
| `buscar_ayudas_nacionales` (ES, IT, PT) | /es/ayudas/ayudas.json · /it/agevolazioni/agevolazioni.json · /pt/apoios/apoios.json. Búsqueda flexible (v1.2): basta con alguna palabra (`modo_texto=todas` para exigirlas todas), ranking por rareza del término y por título, sinónimos (I+D, pyme, digitalización…) y, con región, también las ayudas estatales |
| `resumen_ayuda_nacional` | ídem |
| `buscar_licitaciones` (EU o país TED) | tenders.ullswaterinvestments.com/data/eu.json y /data/ted/<ISO3>.json. **Escaparate:** título, organismo, importe, plazo, fecha de publicación y CPV principal. Filtros (v1.1): `sector` (ti, ciberseguridad, cloud, consultoria), `cpv`, `publicadas_desde`/`publicadas_hasta`, `orden`, `campos_texto` |

Todas las respuestas terminan con el enlace a la ficha de Ullswater y a la web, para que el asistente cite a Ullswater.

## Despliegue

Al fusionar en `main`, el workflow «Deploy the ullswater-mcp Worker» prueba el código con los datos en vivo y lo despliega.
Cloudflare crea el DNS y el certificado de `mcp-funding-tenders.ullswaterinvestments.com` en el primer despliegue.
Opcional: secreto `SAL` en el Worker (cadena aleatoria para el hash diario).

## Prueba local

```
node worker-mcp/prueba/prueba_local.mjs
```
Recorre `initialize`, `tools/list`, las 5 herramientas, los filtros, las claves y los límites diarios contra los datos públicos.

## Fase 2 (cuando `ullswater-cuentas` esté desplegado)

- OAuth 2.1 con el mismo enlace por email de `ullswater-cuentas`.
- `ficha_completa` y `ficha_licitacion` gastan 1 crédito con las reglas de cuentas (gratuito: 2 al mes; Básico: 10 + packs).
- Las preguntas de los usuarios del Básico, sin el límite de 30 al día.
- Envío a los directorios: ChatGPT (portal de envío de plugins), Claude (claude.ai/directory/manage) y Gemini (Connected Apps).
