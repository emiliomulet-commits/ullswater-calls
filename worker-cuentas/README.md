# ullswater-cuentas · cuentas, créditos y pagos

Worker de Cloudflare para el autoservicio de Ullswater: acceso con enlace por email, empresa con NIF, monedero de créditos,
Stripe Checkout (plan Básico y packs), portal de cliente de Stripe y avisos a ventas por uso intensivo (PQL).
Diseño: capítulos 2, 4, 5 y 8 del documento de la plataforma y el modelo de negocio aprobado el 5 de diciembre de 2026.

**Estado: modo prueba.** No está desplegado. La web todavía no enlaza a la cuenta: las fichas siguen con la descarga
gratuita por email hasta que se decida el cambio (ver «Después de las pruebas»).

## Reglas que aplica

| Regla | Dónde |
|---|---|
| Solo empresas y autónomos con NIF de España, Italia o Portugal. Dígito de control siempre; VIES obligatorio para IT y PT (inversión del sujeto pasivo), informativo para ES | `nifValido`, `vies`, `postEmpresa` |
| Plan gratuito: 2 créditos al mes natural | `asegurarGratis` |
| Plan Básico 90 €/mes + IVA: 10 créditos por periodo de Stripe + 150 preguntas de chat al mes | webhook `invoice.paid`, `Cuentas.preguntaChat` |
| Packs 39/89/159 € + IVA = 10/25/50 créditos, 12 meses de validez, solo con Básico activo, tope de 50 créditos extra al mes (cuenta también los pagos abiertos) | `comprar`, `packsDelMes` |
| 1 crédito = 1 ficha, o 25 preguntas de chat por encima de la cuota | `ficha`, `Cuentas.preguntaChat` |
| Se gasta primero lo que antes caduca; volver a descargar la misma ficha en 30 días no gasta | `cargar`, `ficha` |
| Si la entrega falla, se devuelve el crédito en el acto | `ficha` → `devolver` |
| Los créditos solo se abonan con avisos firmados de Stripe; cada factura o pago abona una sola vez | `webhook`, `abonar` (origen único) |
| Reembolso → se retiran los créditos del pack; disputa → se congelan; perdida → se retiran | `webhook` |
| Baja del Básico → plan gratuito; conserva los packs, pero no puede comprar más | `customer.subscription.deleted` |
| Clientes del Payment Link anterior: al dar de alta la empresa con el mismo email se enlaza su suscripción y se abona la cuota del mes | `enlazarSuscripcionAnterior` |
| Puntos PQL (90 días): tope de packs 40, 2 packs en 60 días 25, 3 dispositivos en 30 días 20, «Hablar con un consultor» 100. A 60 → email a ventas «ofrecer cita»; a 100 → «llamar» | `pql`, `avisoVentas` |

Saldo = suma del libro mayor (`cta_movimientos`); no existe ningún campo de saldo editable. Correcciones solo con
`/admin/ajuste` y un motivo.

## Tablas (D1 `ullswater-ai-ue`, jurisdicción UE; se crean solas en el primer uso)

`cta_empresas`, `cta_usuarios`, `cta_login` (enlaces, solo el hash), `cta_sesiones` (solo el hash), `cta_lotes`,
`cta_movimientos`, `cta_checkouts`, `cta_chat`, `cta_pql`, `cta_stripe_eventos`, `cta_hits`. El usuario se enlaza con
su registro de `ficha_leads` si ya había descargado fichas.

## Rutas

| Ruta | Para qué |
|---|---|
| `GET /` | Acceso, alta de empresa o panel (saldo, movimientos, compra, portal, cita) |
| `POST /entrar`, `GET/POST /entrar/confirmar` | Enlace por email de un solo uso (15 min). El GET solo muestra un botón, para que los filtros de correo no gasten el enlace |
| `POST /empresa` | Alta de la empresa (una cuenta por NIF) |
| `POST /comprar` | `producto=basico|pack10|pack25|pack50` → Stripe Checkout |
| `POST /portal` | Portal de cliente de Stripe |
| `POST /cita` | Señal PQL de 100 puntos y redirección a la página de contacto |
| `GET /ficha?id=` | Descarga una ficha gastando 1 crédito (si no hay sesión, pide acceso y vuelve aquí) |
| `GET /api/estado` | JSON `{sesion, empresa, plan, saldo}` para la web (CORS con credenciales solo para los dominios de Ullswater) |
| `POST /stripe/webhook` | Avisos de Stripe (firma comprobada) |
| `POST /admin/ajuste`, `/admin/plan`, `/admin/empresa` | Con cabecera `X-Admin-Key`: ajuste manual, plan Enterprise, consulta |
| `GET /salud` | Comprobación: qué está configurado y si Stripe está en modo prueba |

El chat (`ullswater-ai`) puede contar preguntas con el entrypoint `Cuentas.preguntaChat(empresa)` por service binding.
Todavía no está conectado: falta decidir cómo identifica el chat a la empresa (ver más abajo).

## Pasos para Emilio (modo prueba)

1. **Revisar y fusionar este PR.** Fusionar despliega `ullswater-fichas` (solo añade dos entradas internas, `FichaPdf` y
   `Correo`; lo que ya funciona no cambia). `ullswater-cuentas` **no** se despliega solo.
2. **Stripe, modo prueba:** Dashboard → activar «Test mode» → Developers → API keys → copiar la *Secret key* `sk_test_…`.
3. **Stripe Tax, modo prueba:** Settings → Tax → dirección de la empresa (Madrid) y registro de IVA de España.
   Para Italia y Portugal no hace falta registro: las ventas a empresas con NIF-IVA válido van con inversión del sujeto pasivo.
4. **Desplegar el Worker:** GitHub → Actions → «Deploy the ullswater-cuentas Worker» → Run workflow. Queda en
   `https://ullswater-cuentas.emilio-mulet-b52.workers.dev`.
5. **Preparar productos, portal y webhook** (desde el PC, con Python 3):
   ```
   STRIPE_SECRET_KEY=sk_test_… python3 tools/stripe_preparar.py --url https://ullswater-cuentas.emilio-mulet-b52.workers.dev
   ```
   Imprime el secreto del webhook `whsec_…`.
6. **Secretos del Worker** (Cloudflare → Workers → ullswater-cuentas → Settings → Variables and Secrets, tipo *Secret*):
   - `STRIPE_SECRET_KEY` = `sk_test_…`
   - `STRIPE_WEBHOOK_SECRET` = `whsec_…` del paso 5
   - `SESSION_KEY` = 32 bytes aleatorios (`openssl rand -base64 32`)
   - `ADMIN_KEY` = otra cadena aleatoria (opcional, para ajustes manuales)
7. **Comprobar:** abrir `/salud` (debe decir `"stripe":true,"webhook":true,"modo":"prueba"`), entrar con su email,
   dar de alta Ullswater con su CIF, descargar una ficha (`/ficha?id=<id de una convocatoria>`), contratar el Básico con
   la tarjeta de prueba `4242 4242 4242 4242` (cualquier fecha futura y CVC) y comprar un pack. Para probar el 3DS:
   `4000 0027 6000 3184`.

## Después de las pruebas (decisiones y pasos pendientes)

- **Dominio `cuenta.ullswaterinvestments.com`:** confirmarlo y descomentar `routes` en `wrangler.toml` (la CSP del PR
  www #43 ya lo incluye). Después, cambiar la URL del webhook en Stripe y volver a ejecutar el paso 5 con la nueva URL.
- **Condiciones de contratación publicadas** (PR www #41 tras revisión del abogado): poner `CONDICIONES_URL` y, cuando
  esté también en Stripe (Settings → Public details), `CHECKOUT_TERMS = "1"`.
- **Precios con o sin IVA:** el script crea precios **sin IVA** (`tax_behavior=exclusive`), lo normal en B2B. Si se
  decide publicar con IVA incluido, hay que crear precios nuevos.
- **Cambiar la web:** los botones de ficha de calls/tenders siguen con la descarga gratuita por email. Para cobrar, el
  botón debe llevar a `https://cuenta…/ficha?id=<id>`. Es un cambio de producto: decidir cuándo.
- **Chat:** conectar `Cuentas.preguntaChat` en `ullswater-ai` cuando el widget sepa qué empresa pregunta (por ejemplo,
  con un token corto que emita `/api/estado`).
- **Fichas de licitaciones (bloque pro):** el PDF de 1 crédito de tenders usa otro almacenamiento; falta enlazarlo igual
  que `FichaPdf`.
- **Producción:** usar una clave restringida `rk_live_…` (permisos: Customers, Checkout Sessions, Prices lectura,
  Subscriptions, Billing portal, Invoices lectura), repetir el paso 5 con `--produccion`, y desactivar el Payment Link
  antiguo cuando los clientes actuales hayan entrado en su cuenta.
- **Miembros de la cuenta:** hoy cada empresa tiene un titular. Las invitaciones a otros usuarios quedan para la fase 2.
- **CRM:** los avisos PQL van por email a `VENTAS_EMAIL`. Cuando CRM-7/8 estén cerrados se pueden mandar también a Lists.

## Prueba local

```
node worker-cuentas/prueba/prueba_local.mjs     # necesita `wrangler` en el PATH o WRANGLER=/ruta/a/wrangler
```
Simula Stripe, VIES y las fichas, y recorre 31 comprobaciones (acceso, NIF, créditos gratis, entrega fallida, Básico,
packs, tope, reembolso, disputa, orden de gasto, firma del webhook, baja, cliente antiguo, CSP). Se ejecuta también en
cada PR que toque `worker-cuentas/` o `worker-fichas/`.
