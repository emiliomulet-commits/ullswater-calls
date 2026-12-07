#!/usr/bin/env python3
"""Prepara Stripe para ullswater-cuentas (por defecto, solo en MODO PRUEBA).

Crea, si no existen (se puede ejecutar varias veces):
  - productos y precios con lookup_key: plan Básico 90 €/mes y packs de 10/25/50 créditos (39/89/159 €), IVA aparte
    (tax_behavior=exclusive) y código fiscal de servicios electrónicos para Stripe Tax;
  - la configuración del portal de cliente (facturas, tarjeta, datos fiscales y baja al final del periodo);
  - el endpoint del webhook https://<URL>/stripe/webhook con los eventos que usa el Worker, e imprime su secreto whsec_….

Uso:
  STRIPE_SECRET_KEY=sk_test_… python3 tools/stripe_preparar.py --url https://ullswater-cuentas.<subdominio>.workers.dev
Con una clave de producción (sk_live_/rk_live_) se niega salvo que se añada --produccion.
Sin dependencias: solo la biblioteca estándar.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.stripe.com"
TAX_CODE = "txcd_10000000"  # General - Electronically Supplied Services
PRODUCTOS = [
    # lookup_key, nombre, importe en céntimos, recurrente
    ("ullswater_basico_mensual", "Plan Básico Ullswater (10 créditos al mes + 150 preguntas de chat)", 9000, True),
    ("ullswater_pack_10", "Pack de 10 créditos Ullswater", 3900, False),
    ("ullswater_pack_25", "Pack de 25 créditos Ullswater", 8900, False),
    ("ullswater_pack_50", "Pack de 50 créditos Ullswater", 15900, False),
]
EVENTOS = [
    "checkout.session.completed", "checkout.session.async_payment_succeeded", "checkout.session.expired",
    "invoice.paid", "customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
    "charge.refunded", "charge.dispute.created", "charge.dispute.closed",
]


def flat(obj, prefix=""):
    out = []
    for k, v in obj.items():
        key = f"{prefix}[{k}]" if prefix else k
        if isinstance(v, dict):
            out += flat(v, key)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                out += flat(x, f"{key}[{i}]") if isinstance(x, dict) else [(f"{key}[{i}]", str(x))]
        elif isinstance(v, bool):
            out.append((key, "true" if v else "false"))
        elif v is not None:
            out.append((key, str(v)))
    return out


def call(method, path, params=None):
    data = urllib.parse.urlencode(flat(params or {})).encode()
    url = API + path + ("?" + data.decode() if method == "GET" and params else "")
    req = urllib.request.Request(url, data=None if method == "GET" else data, method=method,
                                 headers={"Authorization": "Bearer " + os.environ["STRIPE_SECRET_KEY"]})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Stripe {path}: {e.code} {e.read().decode()[:400]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="URL pública del Worker ullswater-cuentas (sin barra final)")
    ap.add_argument("--produccion", action="store_true", help="permitir una clave de producción")
    ap.add_argument("--recrear-webhook", action="store_true", help="borra y vuelve a crear el webhook (para obtener de nuevo su secreto)")
    ap.add_argument("--secreto-webhook", help="escribe el secreto whsec_… en este fichero en lugar de mostrarlo")
    a = ap.parse_args()
    key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not key:
        sys.exit("Falta la variable STRIPE_SECRET_KEY")
    if "_live_" in key and not a.produccion:
        sys.exit("Es una clave de PRODUCCIÓN. Para usarla añada --produccion (primero conviene probar con sk_test_…).")
    print("Modo:", "PRODUCCIÓN" if "_live_" in key else "prueba")

    existentes = {p["lookup_key"]: p for p in call("GET", "/v1/prices", {"lookup_keys": [p[0] for p in PRODUCTOS], "limit": 10})["data"]}
    for lookup, nombre, importe, recurrente in PRODUCTOS:
        if lookup in existentes:
            print(f"  = {lookup}: ya existe ({existentes[lookup]['id']})")
            continue
        prod = call("POST", "/v1/products", {"name": nombre, "tax_code": TAX_CODE, "metadata": {"lookup_key": lookup}})
        precio = {"product": prod["id"], "currency": "eur", "unit_amount": importe, "lookup_key": lookup, "tax_behavior": "exclusive"}
        if recurrente:
            precio["recurring"] = {"interval": "month"}
        p = call("POST", "/v1/prices", precio)
        print(f"  + {lookup}: {p['id']}")

    basico = call("GET", "/v1/prices", {"lookup_keys": ["ullswater_basico_mensual"]})["data"][0]
    portal = {
        "business_profile": {"headline": "Ullswater Investments · su cuenta"},
        "features": {
            "invoice_history": {"enabled": True},
            "payment_method_update": {"enabled": True},
            "customer_update": {"enabled": True, "allowed_updates": ["address", "name", "tax_id"]},
            "subscription_cancel": {"enabled": True, "mode": "at_period_end"},
        },
        "default_return_url": a.url + "/",
    }
    confs = [c for c in call("GET", "/v1/billing_portal/configurations", {"limit": 20})["data"] if c.get("is_default")]
    if confs:
        call("POST", f"/v1/billing_portal/configurations/{confs[0]['id']}", portal)
        print("  = portal de cliente actualizado")
    else:
        call("POST", "/v1/billing_portal/configurations", portal)
        print("  + portal de cliente creado")

    destino = a.url + "/stripe/webhook"
    hooks = [w for w in call("GET", "/v1/webhook_endpoints", {"limit": 100})["data"] if w["url"] == destino]
    if hooks and a.recrear_webhook:
        for w in hooks:
            call("DELETE", f"/v1/webhook_endpoints/{w['id']}")
        print(f"  - webhook anterior borrado ({len(hooks)})")
        hooks = []
    if hooks:
        call("POST", f"/v1/webhook_endpoints/{hooks[0]['id']}", {"enabled_events": EVENTOS})
        print(f"  = webhook ya existía ({hooks[0]['id']}); su secreto whsec_… está en el panel de Stripe → Developers → Webhooks")
    else:
        w = call("POST", "/v1/webhook_endpoints", {"url": destino, "enabled_events": EVENTOS, "description": "ullswater-cuentas"})
        if a.secreto_webhook:
            with open(a.secreto_webhook, "w") as f:
                f.write(w["secret"])
            print(f"  + webhook {w['id']} (secreto guardado en {a.secreto_webhook})")
        else:
            print(f"  + webhook {w['id']}\n\nSecreto del webhook (guárdelo como STRIPE_WEBHOOK_SECRET del Worker):\n  {w['secret']}")
    tax = call("GET", "/v1/tax/settings")
    print("Stripe Tax:", tax.get("status"), "(el IVA se calculará en Checkout cuando esté 'active')")
    print(f"\nListo. Precio Básico: {basico['id']}. Siguiente paso: README de worker-cuentas, punto 5.")


if __name__ == "__main__":
    main()
