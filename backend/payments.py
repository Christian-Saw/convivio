"""
Couche paiement abstraite + adaptateur CinetPay.

Le reste de l'application n'appelle JAMAIS CinetPay directement : il
utilise l'interface PaymentProvider. On peut donc changer d'agregateur
(PayDunya, Paystack, Stripe...) sans toucher aux routes.
"""

import uuid

import requests

import config


class PaymentProvider:
    """Interface commune a tous les agregateurs."""

    def creer_paiement(self, montant: int, devise: str, ref: str,
                       description: str, return_url: str, notify_url: str) -> dict:
        """Initie un paiement. Retourne {'url': ..., 'ref': ...}."""
        raise NotImplementedError

    def verifier_paiement(self, ref: str) -> dict:
        """Verifie le statut cote agregateur. Retourne {'statut': 'reussi'|'echoue'|'en_attente'}."""
        raise NotImplementedError


class CinetPayProvider(PaymentProvider):
    """
    Adaptateur CinetPay (Orange Money, Wave, Moov, carte...).
    Doc : https://docs.cinetpay.com
    """

    def __init__(self, api_key=None, site_id=None, base_url=None):
        self.api_key = api_key or config.CINETPAY_API_KEY
        self.site_id = site_id or config.CINETPAY_SITE_ID
        self.base_url = base_url or config.CINETPAY_BASE_URL

    def creer_paiement(self, montant, devise, ref, description, return_url, notify_url):
        payload = {
            "apikey": self.api_key,
            "site_id": self.site_id,
            "transaction_id": ref,
            "amount": montant,
            "currency": devise,
            "description": description,
            "return_url": return_url,
            "notify_url": notify_url,
            "channels": "ALL",
        }
        resp = requests.post(f"{self.base_url}/payment", json=payload, timeout=20)
        data = resp.json()
        if str(data.get("code")) == "201":
            return {"url": data["data"]["payment_url"], "ref": ref}
        raise RuntimeError(f"CinetPay a refuse l'initialisation : {data.get('message', data)}")

    def verifier_paiement(self, ref):
        payload = {"apikey": self.api_key, "site_id": self.site_id, "transaction_id": ref}
        resp = requests.post(f"{self.base_url}/payment/check", json=payload, timeout=20)
        data = resp.json()
        statut_cinetpay = (data.get("data") or {}).get("status", "")
        mapping = {"ACCEPTED": "reussi", "REFUSED": "echoue", "PENDING": "en_attente"}
        return {"statut": mapping.get(statut_cinetpay, "en_attente"), "brut": data}


class StripeProvider(PaymentProvider):
    """
    Adaptateur Stripe Checkout (cartes, Apple/Google Pay) — Canada / international.
    Utilise l'API REST via requests (pas de SDK à installer).
    La confirmation se fait par webhook signé (voir l'endpoint /api/paiement/stripe-webhook).
    """

    def __init__(self, secret_key=None, base_url=None):
        self.secret_key = secret_key or config.STRIPE_SECRET_KEY
        self.base_url = base_url or config.STRIPE_BASE_URL

    def _unite_minimale(self, montant, devise):
        # Stripe attend la plus petite unité (cents). XOF/JPY... sont sans décimale.
        if devise.upper() in config.DEVISES_ZERO_DECIMALE:
            return int(montant)
        return int(round(float(montant) * 100))

    def creer_paiement(self, montant, devise, ref, description, return_url, notify_url):
        montant_min = self._unite_minimale(montant, devise)
        data = {
            "mode": "payment",
            "success_url": f"{return_url}?ref={ref}",
            "cancel_url": f"{return_url}?ref={ref}&annule=1",
            "client_reference_id": ref,
            "metadata[ref]": ref,
            "line_items[0][quantity]": 1,
            "line_items[0][price_data][currency]": devise.lower(),
            "line_items[0][price_data][unit_amount]": montant_min,
            "line_items[0][price_data][product_data][name]": description[:250] or "Paiement",
        }
        resp = requests.post(
            f"{self.base_url}/checkout/sessions", data=data,
            auth=(self.secret_key, ""), timeout=20,
        )
        out = resp.json()
        if resp.status_code == 200 and out.get("url"):
            return {"url": out["url"], "ref": ref}
        raise RuntimeError(f"Stripe a refusé l'initialisation : {out.get('error', out)}")

    def verifier_paiement(self, ref):
        # La source de vérité Stripe est le webhook signé ; cette méthode n'est
        # pas utilisée dans le flux nominal mais reste disponible pour diagnostic.
        return {"statut": "en_attente", "brut": {}}

    def creer_abonnement(self, price_id, ref, return_url):
        """Crée une session Checkout en mode abonnement (récurrent)."""
        data = {
            "mode": "subscription",
            "success_url": f"{return_url}?abonnement=ok",
            "cancel_url": f"{return_url}?abonnement=annule",
            "client_reference_id": ref,
            "metadata[type]": "abonnement",
            "subscription_data[metadata][type]": "abonnement",
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": 1,
        }
        resp = requests.post(
            f"{self.base_url}/checkout/sessions", data=data,
            auth=(self.secret_key, ""), timeout=20,
        )
        out = resp.json()
        if resp.status_code == 200 and out.get("url"):
            return {"url": out["url"]}
        raise RuntimeError(f"Stripe a refusé l'abonnement : {out.get('error', out)}")


class FakeProvider(PaymentProvider):
    """Fournisseur factice pour le developpement et les tests (aucun appel reseau)."""

    def creer_paiement(self, montant, devise, ref, description, return_url, notify_url):
        return {"url": f"{return_url}?ref={ref}&fake=1", "ref": ref}

    def verifier_paiement(self, ref):
        return {"statut": "reussi", "brut": {"fake": True}}


def get_provider(devise: str = None) -> PaymentProvider:
    """
    Sélectionne le fournisseur selon la devise (et la config).

    - CAD/USD/EUR -> Stripe (si clé configurée)
    - XOF (et autres) -> CinetPay (si clé configurée)
    - dev/test ou aucune clé -> FakeProvider (aucun appel réseau)
    """
    devise = (devise or config.DEVISE).upper()
    if config.ENV in ("development", "test"):
        return FakeProvider()
    # PAY-02 : en production, JAMAIS de repli silencieux sur FakeProvider
    # (il repond toujours "reussi" : un attaquant pourrait s'auto-valider un
    # paiement via le webhook public). Cle manquante = erreur explicite.
    if devise in config.DEVISES_STRIPE:
        if not config.STRIPE_SECRET_KEY:
            raise RuntimeError(f"Paiement indisponible : Stripe non configure ({devise})")
        return StripeProvider()
    if not config.CINETPAY_API_KEY:
        raise RuntimeError(f"Paiement indisponible : CinetPay non configure ({devise})")
    return CinetPayProvider()


def nouvelle_reference() -> str:
    return "TX-" + uuid.uuid4().hex[:16]


def verifier_signature_stripe(payload: bytes, sig_header: str, secret: str = None,
                              tolerance: int = 300) -> bool:
    """
    Vérifie la signature d'un webhook Stripe (en-tête 'Stripe-Signature').
    Format : 't=timestamp,v1=signature' ; signature = HMAC-SHA256(secret, "t.payload").
    """
    import hmac, hashlib, time
    secret = secret or config.STRIPE_WEBHOOK_SECRET
    if not secret or not sig_header:
        return False
    parts = dict(
        p.split("=", 1) for p in sig_header.split(",") if "=" in p
    )
    horodatage = parts.get("t")
    signature = parts.get("v1")
    if not horodatage or not signature:
        return False
    # Anti-rejeu : on refuse les horodatages trop anciens.
    try:
        if abs(time.time() - int(horodatage)) > tolerance:
            return False
    except ValueError:
        return False
    message = f"{horodatage}.".encode() + payload
    attendu = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, signature)
