"""
Le carton d'honneur — « le carton est une clé » (idée du 2026-07-27, angle Revenu).

Pourquoi maintenant
-------------------
Notre chaîne d'impression est construite et chiffrée : PDF maison (`fpdf2`),
UID Gelato réel, script de devis, checkout Stripe durci, consentement « droit à
l'image » bloquant, DPA Gelato archivé. Cette usine ne sert **qu'un seul
produit, vendu une seule fois, à J+7** — c'est-à-dire au moment où l'événement
est fini et le portefeuille refermé.

Or le moment où un organisateur dépense pour du papier, c'est **avant** : le
carton d'invitation reste, dans nos familles, un objet qu'on remet en main
propre, un honneur qu'on ne donne pas par WhatsApp. Convivio ignore ce rituel
et laisse l'organisateur aller chez l'imprimeur du coin ressaisir à la main une
liste que nous avons déjà, propre, en base.

La seule facette qui compte : le carton est une clé
----------------------------------------------------
Zola, Minted, Paperless Post vendent du papier depuis dix ans ; sur ce
terrain-là on n'a rien à dire, et l'imprimeur du coin imprime moins cher. Mais
aucun d'eux n'a de **porte**. Leur carton est un joli papier ; le nôtre est un
**titre d'accès** — le seul carton imprimé qui *ouvre* quelque chose, parce que
nous sommes les seuls à avoir un scanner à l'entrée et un QR signé par
événement.

Conséquence qui touche : le grand-oncle sans smartphone, aujourd'hui invité de
seconde classe dans un produit tout-numérique, redevient l'égal des autres à la
porte — il tend son carton, ça bipe, il entre.

Vendu comme « on imprime aussi de jolies cartes », c'est un caillou, et même un
mauvais caillou : commodité à faible marge où l'imprimeur local gagne toujours.

Les trois verrous, dont deux tiennent encore
---------------------------------------------
1. **DPA Gelato archivé** — ✅ levé (commit du 2026-07-21).
2. **La marge, chiffrée avant tout code** — ❌ EN ATTENTE. Aucun prix n'est
   écrit en dur dans ce module : `config.CARTON_PRIX` est vide par défaut, et
   sans lui le bouton ne s'allume pas. On ne vend pas à un prix inventé.
   Commande à lancer : voir `devis_gelato.py` (20 exemplaires TOUS DIFFÉRENTS,
   livraison Montréal — ce n'est pas « 20 fois une carte »).
3. **Verdict BIZ-01 (fin août)** — ❌ EN ATTENTE. Sans intention de payer le
   plan de base, pas d'upsell qui tienne.

D'où `disponible()` : tant que 2 et 3 ne sont pas levés, la fonction est
inerte. C'est délibéré, et c'est ce qui distingue « livré » de « lancé ».

La date pivot — le garde-fou qui vaut tout le reste
----------------------------------------------------
Le bouton ne s'allume que si `date_evenement − aujourd'hui` couvre impression +
livraison + une marge franche. Passé cette date, il s'éteint et le DIT en clair.
C'est l'esprit du bouton grisé du livre photo (`EXCELLENCE.md` §4) : mieux vaut
ne pas vendre que vendre sans pouvoir honorer.

Et il faut le dire franchement : ceci ferait de Convivio, pour la première
fois, **un expéditeur d'objets physiques AVANT l'événement**. Colis perdus,
adresses fausses, retards, SAV. Ce n'est pas une fonctionnalité, c'est une
mutation d'exploitation.

Chantiers explicitement écartés
--------------------------------
(a) **L'Afrique de l'Ouest** : Gelato n'imprime ni à Ouaga ni à Abidjan. Servir
    le marché XOF suppose un imprimeur local — nouveau fournisseur, contrat,
    contrôle qualité. Autre sujet, autre trimestre.
(b) **Le tirage complet de 200 cartons** : volume, prix et délais changent de
    nature, et on y perd l'argument de rareté qui fait tout le sel de l'objet.
    On vend les cartons des aînés et des invités d'honneur — quinze, vingt.
"""

import json
from datetime import datetime, timezone, timedelta

from sqlalchemy import select

import config
from models import Invite


# Bornes de tirage. Le plancher évite les commandes absurdes ; le plafond
# protège l'argument de rareté (chantier (b) ci-dessus).
MIN_CARTONS = 5
MAX_CARTONS = 40

# Délai incompressible : impression + acheminement + marge franche. Tant que la
# marge réelle n'est pas chiffrée auprès de Gelato, cette valeur est une
# HYPOTHÈSE PRUDENTE, à réviser avec le devis — pas une promesse.
DELAI_JOURS = 21


def disponible():
    """La vente est-elle ouverte ? Faux tant que les verrous tiennent.

    Deux conditions, toutes deux hors du code : un prix validé par un devis
    réel, et un partenaire d'impression configuré. Aucune n'a de valeur par
    défaut — on ne vend pas à un prix inventé.
    """
    if not config.CARTON_ACTIF:
        return False
    if not config.carton_prix(config.DEVISE):
        return False
    try:
        import print_provider
        print_provider.get_print_provider()
    except Exception:
        return False
    return True


def date_pivot(date_ceremonie, fuseau=""):
    """Dernier instant où l'on peut encore commander. None si date illisible."""
    import fuseaux
    debut, _ = fuseaux.fenetre_journee(date_ceremonie, fuseau)
    return debut - timedelta(days=DELAI_JOURS) if debut else None


def etat(session, evenement, maintenant=None):
    """Ce que l'interface doit savoir pour allumer — ou éteindre — le bouton.

    Renvoie toujours une `raison` lisible : un bouton grisé sans explication
    est une insulte polie.
    """
    now = maintenant or datetime.now(timezone.utc)
    prix = config.carton_prix(evenement.devise)

    if not disponible():
        return {"ouvert": False, "raison": "indisponible", "prix_unitaire": 0,
                "devise": evenement.devise, "delai_jours": DELAI_JOURS,
                "date_pivot": None}

    pivot = date_pivot(evenement.date_ceremonie, evenement.fuseau)
    if pivot is None:
        return {"ouvert": False, "raison": "date_manquante", "prix_unitaire": prix,
                "devise": evenement.devise, "delai_jours": DELAI_JOURS,
                "date_pivot": None}

    infos = {"prix_unitaire": prix, "devise": evenement.devise,
             "delai_jours": DELAI_JOURS, "date_pivot": pivot.date().isoformat(),
             "min": MIN_CARTONS, "max": MAX_CARTONS}

    if now > pivot:
        # Le cas qui compte : on refuse une vente qu'on ne pourrait pas
        # honorer à temps. Un carton en retard abîme une noce.
        return {"ouvert": False, "raison": "trop_tard", **infos}
    return {"ouvert": True, "raison": "", **infos}


def invites_eligibles(session, evenement_id):
    """Les invités qu'on peut mettre sur un carton : ceux qui ont un nom.

    Volontairement PAS de tri par « importance ». Décider qui est un aîné ou un
    invité d'honneur est un travail social qui n'appartient qu'à la famille —
    le logiciel propose la liste, l'humain coche.
    """
    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == evenement_id)
        .order_by(Invite.nom, Invite.prenom)).all()
    return [{"code": i.code, "nom": i.nom, "prenom": i.prenom, "cote": i.cote}
            for i in invs if (i.nom or i.prenom)]


def valider_selection(session, evenement_id, codes):
    """Retourne (codes_propres, erreur). Le nominatif est tout le produit."""
    codes = [str(c).strip() for c in (codes or []) if str(c).strip()]
    codes = list(dict.fromkeys(codes))          # dédoublonne, garde l'ordre
    if len(codes) < MIN_CARTONS:
        return None, f"Commande minimale : {MIN_CARTONS} cartons."
    if len(codes) > MAX_CARTONS:
        return None, (f"Maximum {MAX_CARTONS} cartons. Au-delà, le tirage change "
                      "de nature — parlons-en directement.")
    connus = {i["code"] for i in invites_eligibles(session, evenement_id)}
    inconnus = [c for c in codes if c not in connus]
    if inconnus:
        return None, "Certains invités ne font plus partie de cet événement."
    return codes, None


def montant(codes, devise):
    """Prix total. Renvoie 0 si le prix n'est pas configuré — donc pas de vente."""
    unitaire = config.carton_prix(devise)
    return round(unitaire * len(codes), 2) if unitaire else 0


def adresse_depuis(data):
    """Extrait et borne l'adresse postale. Retourne (champs, erreur).

    Minimisation : on ne demande QUE ce qu'un transporteur exige. Pas de
    téléphone du destinataire, pas de « complément d'information », pas de date
    de naissance — chaque champ en plus est une donnée à protéger et à purger.
    """
    champs = {
        "dest_nom": str(data.get("nom") or "").strip()[:120],
        "dest_ligne1": str(data.get("ligne1") or "").strip()[:200],
        "dest_ligne2": str(data.get("ligne2") or "").strip()[:200],
        "dest_ville": str(data.get("ville") or "").strip()[:120],
        "dest_code_postal": str(data.get("code_postal") or "").strip()[:20],
        "dest_pays": str(data.get("pays") or "").strip().upper()[:2],
    }
    obligatoires = ("dest_nom", "dest_ligne1", "dest_ville", "dest_pays")
    if any(not champs[c] for c in obligatoires):
        return None, "Nom, adresse, ville et pays sont nécessaires pour expédier."
    return champs, None


def charge_impression(commande, evenement):
    """Payload normalisé pour `print_provider`. Un fichier par invité.

    Ce n'est pas « 20 fois une carte » : chaque exemplaire porte un nom et un
    QR différents. C'est précisément ce qui coûte plus cher chez l'imprimeur —
    et ce que le devis doit chiffrer avant toute vente.
    """
    codes = json.loads(commande.codes or "[]")
    return {
        "ref": commande.ref_paiement,
        "produit": config.CARTON_GELATO_UID,
        "devise": commande.devise,
        "exemplaires": len(codes),
        "nominatif": True,
        "destinataire": {
            "nom": commande.dest_nom,
            "ligne1": commande.dest_ligne1,
            "ligne2": commande.dest_ligne2,
            "ville": commande.dest_ville,
            "code_postal": commande.dest_code_postal,
            "pays": commande.dest_pays,
        },
        "evenement_id": evenement.id,
    }
