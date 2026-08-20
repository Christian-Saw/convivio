"""
Signature et verification des QR codes (HMAC-SHA256), version multi-tenant.

Logique reprise du systeme d'origine (src/generation/qr_generator.py),
isolee de toute configuration : la cle est TOUJOURS passee en argument
(elle provient de evenement.cle_hmac). C'est ce qui garantit qu'un QR
d'un evenement ne peut etre valide sur un autre.
"""

import hashlib
import hmac
import json


def signer(donnees: dict, cle: str) -> str:
    donnees_str = json.dumps(donnees, sort_keys=True, ensure_ascii=False)
    return hmac.new(cle.encode("utf-8"), donnees_str.encode("utf-8"), hashlib.sha256).hexdigest()


def verifier_signature(donnees: dict, signature: str, cle: str) -> bool:
    attendue = signer(donnees, cle)
    return hmac.compare_digest(signature, attendue)


def encoder_qr(invite_donnees: dict, cle: str) -> str:
    """
    invite_donnees : {"c": code, "n": nom, "p": prenom, "acc": [...]}
    Retourne la chaine JSON compacte signee a encoder dans le QR.
    """
    signature = signer(invite_donnees, cle)
    payload = {"d": invite_donnees, "s": signature}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def decoder_qr(qr_string: str, cle: str) -> dict:
    """Decode et verifie. Retourne {valide, donnees, erreur}."""
    try:
        payload = json.loads(qr_string)
    except (json.JSONDecodeError, TypeError):
        return {"valide": False, "donnees": None, "erreur": "JSON invalide"}

    if not isinstance(payload, dict) or "d" not in payload or "s" not in payload:
        return {"valide": False, "donnees": None, "erreur": "Format QR invalide"}

    donnees, signature = payload["d"], payload["s"]
    # Les TYPES, pas seulement la présence des clés. Sans ce contrôle,
    # `{"d": 1, "s": 2}` traverse jusqu'à `hmac.compare_digest(2, "...")` qui
    # lève un TypeError — donc un 500 la ou un refus propre etait attendu.
    # Trouvé le 2026-08-06 par les tests de SCAN-01 : les deux endpoints de
    # pointage appellent cette fonction directement, sur une entrée publique.
    if not isinstance(donnees, dict) or not isinstance(signature, str):
        return {"valide": False, "donnees": None, "erreur": "Format QR invalide"}

    if verifier_signature(donnees, signature, cle):
        return {
            "valide": True,
            "erreur": None,
            "donnees": {
                "code": donnees.get("c", ""),
                "nom": donnees.get("n", ""),
                "prenom": donnees.get("p", ""),
                "accompagnants": donnees.get("acc", []),
            },
        }
    return {"valide": False, "donnees": None, "erreur": "Signature invalide"}
