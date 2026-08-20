"""
« À ton tour » — la boucle virale (idée du 2026-07-23, angle Effet viral).

Le risque n°1 du dossier
------------------------
L'audit le dit sans détour : le risque n°1 n'est pas la technique, c'est
**l'acquisition** — le poste marketing est le plus incertain, et tout le ROI
en dépend. Or chaque événement expose 100 à 300 invités au produit
(l'invitation signée, le scan fluide à la porte, la galerie), et aucun de ces
regards ne devient une graine. On paiera pour acquérir des organisateurs
pendant qu'une foule d'organisateurs potentiels traverse déjà nos événements,
gratuitement, sans qu'on capte rien.

Ce n'est pas un code promo
---------------------------
Un système de parrainage est froid, transactionnel, et neuf sur dix sont des
cailloux. Ce module digitalise un rituel qui existe déjà dans nos mariages : à
chaque célébration, les mariés et les aînés bénissent les célibataires —
« toi aussi bientôt, à ton tour, inch'Allah ». Convivio ne fait que *donner un
geste* à cette parole :

    « Awa & Ibrahim vous souhaitent d'être les prochains.
      Votre premier Convivio est offert. »

**Rareté volontaire.** `DONS_MAX` par événement, et pas un de plus. Un honneur
qu'on distribue à deux personnes est un honneur ; le même distribué à deux
cents est du spam. Ce plafond n'est pas une limite technique, c'est le produit.

Ce sont les MARIÉS qui donnent, pas la plateforme qui offre : la page du
filleul porte leurs noms, jamais les nôtres.

L'attribution, enfin honnête
-----------------------------
Chaque don relie l'événement SOURCE au compte et à l'événement FILLEUL. On sait
donc quel mariage a semé quel nouvel organisateur — on *mesure* la viralité au
lieu de l'espérer. C'est la moitié la plus importante du travail : une boucle
virale non mesurée est une croyance.

Garde-fous
----------
1. **Jamais d'export de carnet d'adresses.** L'invité choisit en cliquant SON
   lien. C'était une exigence de conception (chantier RGPD écarté par
   construction), pas un raffinement.
2. **Ne jamais toucher au scan de porte.** La viralité vit sur les surfaces
   émotionnelles ; le registre A n'est pas un espace publicitaire.
3. **Une boucle virale multiplie le sentiment existant, y compris zéro.** Si
   personne n'aime le produit, ceci n'amplifie rien. D'où le compteur de
   `viral_cta_clic` déjà en production : il dit combien d'organisateurs
   potentiels chaque événement contient *déjà*.
"""

from datetime import datetime, timezone

from itsdangerous import URLSafeSerializer, BadSignature
from sqlalchemy import select

import config
from models import Don, Evenement


# Rareté volontaire : c'est un honneur, pas une campagne.
DONS_MAX = 2

# Ce que le filleul reçoit. Aligné sur le plan « essentiel » : de quoi tenir
# une vraie fête (150 invités), pas un échantillon.
PLAN_OFFERT = "essentiel"

# Pas d'expiration sur le jeton : entre deux fêtes il peut s'écouler des mois,
# et une bénédiction qui périme n'en est pas une. La rareté vient du plafond,
# pas d'un compte à rebours. D'où URLSafeSerializer (signé, non horodaté).
_serializer = URLSafeSerializer(config.SECRET_KEY, salt="don-a-ton-tour")


def restants(session, evenement_id):
    """Combien de dons ce couple peut encore offrir."""
    deja = len(session.scalars(
        select(Don).where(Don.evenement_source_id == evenement_id)).all())
    return max(0, DONS_MAX - deja)


def creer(session, evenement_id, pour=""):
    """Crée un don. Retourne (don, erreur)."""
    if restants(session, evenement_id) <= 0:
        return None, (f"Vous avez déjà offert vos {DONS_MAX} cadeaux. "
                      "C'est ce qui en fait un honneur.")
    don = Don(evenement_source_id=evenement_id,
              pour=str(pour or "").strip()[:80])
    session.add(don)
    session.commit()
    return don, None


def lien(don):
    """L'URL à transmettre. Signée : on ne peut pas en fabriquer une."""
    return f"{config.PUBLIC_BASE_URL}/a-ton-tour/{_serializer.dumps(don.id)}"


def lire_jeton(jeton):
    try:
        return _serializer.loads(str(jeton or ""))
    except (BadSignature, TypeError):
        return None


def presenter(session, jeton):
    """Ce que voit le filleul avant de créer son compte. Retourne (infos, erreur).

    On ne montre QUE les noms des mariés et le prénom auquel le don est
    destiné. Pas la date de leur fête, pas leur nombre d'invités, rien de leur
    liste : un don n'ouvre pas une fenêtre sur la vie des autres.
    """
    don_id = lire_jeton(jeton)
    don = session.get(Don, don_id) if don_id else None
    if not don:
        return None, "Ce cadeau n'existe pas ou n'est plus valide."
    if don.reclame_par:
        return None, "Ce cadeau a déjà été accepté."

    ev = session.get(Evenement, don.evenement_source_id)
    if not ev:
        return None, "Ce cadeau n'est plus valide."

    import types_evenement
    return {"don_id": don.id,
            "pour": don.pour,
            "de": types_evenement.titre_evenement(ev.to_dict()),
            "plan": PLAN_OFFERT}, None


def reclamer(session, jeton, compte):
    """Le filleul accepte le don en créant son compte. Retourne (don, erreur).

    Idempotent par construction : un don déjà réclamé est refusé, et un compte
    ne peut porter qu'un `don_recu_id`.
    """
    don_id = lire_jeton(jeton)
    don = session.get(Don, don_id) if don_id else None
    if not don or don.reclame_par:
        return None, "Ce cadeau n'est plus disponible."
    don.reclame_par = compte.id
    don.reclame_le = datetime.now(timezone.utc)
    compte.don_recu_id = don.id
    session.commit()
    return don, None


def appliquer(session, compte, evenement):
    """Pose le cadeau sur le premier événement du filleul. Retourne True si appliqué.

    Appelé à la création d'événement. Le don est consommé ici, pas à
    l'inscription : quelqu'un qui s'inscrit sans jamais organiser n'a rien
    coûté, et le chiffre d'attribution ne doit compter que les vraies fêtes.
    """
    if not compte.don_recu_id:
        return False
    don = session.get(Don, compte.don_recu_id)
    if not don or don.evenement_filleul_id:
        return False

    evenement.plan = PLAN_OFFERT
    evenement.quota_invites = config.TARIFS[PLAN_OFFERT]["quota_invites"]
    # Statut distinct de « paye » : personne n'a payé, et le tableau de bord
    # ne doit pas prétendre le contraire. C'est aussi ce qui rend le chiffre
    # d'affaires lisible — un événement offert n'est pas une vente.
    evenement.statut_paiement = "offert"
    don.evenement_filleul_id = evenement.id
    compte.don_recu_id = ""          # consommé : le cadeau ne vaut qu'une fois
    session.commit()
    return True


def lister(session, evenement_id):
    """Le tableau des dons d'un couple — et ce qu'ils ont semé.

    Discipline : on dit qu'un cadeau a été accepté, jamais par qui. Les mariés
    n'ont pas à savoir quelle adresse e-mail a créé un compte — ils ont offert,
    pas acheté un carnet.
    """
    dons = session.scalars(
        select(Don).where(Don.evenement_source_id == evenement_id)
        .order_by(Don.cree_le)).all()
    return [{"id": d.id,
             "pour": d.pour,
             "lien": lien(d) if not d.reclame_par else "",
             "accepte": bool(d.reclame_par),
             "a_organise": bool(d.evenement_filleul_id),
             "cree_le": d.cree_le.isoformat() if d.cree_le else None}
            for d in dons]
