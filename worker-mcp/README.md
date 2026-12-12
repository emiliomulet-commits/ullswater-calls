# ullswater-mcp · conector MCP «Ullswater · Funding & Tenders»

Servidor MCP remoto y público para usar los datos de Ullswater desde ChatGPT, Claude, Gemini y Perplexity.

- **URL:** `https://mcp-funding-tenders.ullswaterinvestments.com/mcp` (Streamable HTTP, sin estado, respuestas JSON)
- **Portada con instrucciones:** `https://mcp-funding-tenders.ullswaterinvestments.com/`
- **Fase 1:** abierto, sin cuenta, solo lectura y **30 consultas al día por usuario**. El usuario se identifica por un
  hash de su IP que cambia cada día, guardado en la tabla `mcp_uso` de D1 `ullswater-ai-ue`, que se limpia a los 7 días.

## Herramientas

| Herramienta | Datos (los mismos JSON públicos de las webs, con caché de 1 h) |
|---|---|
| `buscar_convocatorias_ue` | calls.ullswaterinvestments.com/data/calls.json |
| `resumen_convocatoria_ue` | ídem, con enlace a `/call/<slug>/` |
| `buscar_ayudas_nacionales` (ES, IT, PT) | /es/ayudas/ayudas.json · /it/agevolazioni/agevolazioni.json · /pt/apoios/apoios.json |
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
Recorre `initialize`, `tools/list`, las 5 herramientas y el límite diario contra los datos públicos.

## Fase 2 (cuando `ullswater-cuentas` esté desplegado)

- OAuth 2.1 con el mismo enlace por email de `ullswater-cuentas`.
- `ficha_completa` y `ficha_licitacion` gastan 1 crédito con las reglas de cuentas (gratuito: 2 al mes; Básico: 10 + packs).
- Las preguntas de los usuarios del Básico, sin el límite de 30 al día.
- Envío a los directorios: ChatGPT (portal de envío de plugins), Claude (claude.ai/directory/manage) y Gemini (Connected Apps).
