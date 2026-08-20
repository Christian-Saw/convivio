"""
Modération d'images abstraite (Mur de Souvenirs Phase 3 — NSFW).

Même principe que payments/storage/print : l'application appelle
get_moderation_provider() et jamais un fournisseur directement.

- "" (défaut)  : modération désactivée — get_moderation_provider() rend None.
- "fake"       : factice (dev/test) — accepte tout, aucun appel réseau.
- Un adaptateur réel (API tierce payée à l'appel, cf. ADR-003 §4) se
  branchera ici quand le volume du pilote justifiera son coût.

Leçon PAY-02 : en production, un fournisseur inconnu = erreur explicite,
jamais de repli silencieux.
"""

import config


class ModerationProvider:
    def verifier(self, image_bytes: bytes) -> dict:
        """Retourne {"ok": bool, "raison": str}. ok=False => photo rejetée."""
        raise NotImplementedError


class FakeModerationProvider(ModerationProvider):
    """Factice (dev/test) : tout passe. Permet de tester le circuit de rejet
    en le sous-classant dans les tests."""

    def verifier(self, image_bytes):
        return {"ok": True, "raison": ""}


def get_moderation_provider():
    nom = (config.MODERATION_IMAGES or "").strip().lower()
    if not nom:
        return None  # modération désactivée (défaut)
    if nom == "fake":
        if config.ENV == "production":
            raise RuntimeError("MODERATION_IMAGES=fake est interdit en production.")
        return FakeModerationProvider()
    raise RuntimeError(f"Fournisseur de modération inconnu : {nom}")
