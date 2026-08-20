"""
Aux couleurs des tiens (idée du 2026-07-24, angle Différenciation niche).

Le code culturel
----------------
Nos six types d'événements traitent l'invité comme un individu isolé : un nom,
un `cote`, une table. Mais dans un mariage de la diaspora ouest-africaine, on
ne vient pas *seul* — on vient **habillé comme les siens**. Le pagne assorti
(l'*aso-ebi*, « l'uniforme », « le pagne du jour ») est un rituel majeur : la
mariée choisit un tissu pour ses amies, une couleur pour la famille du marié,
une autre pour l'association.

Aujourd'hui cette coordination se fait dans le chaos de WhatsApp (« tu as pris
ton pagne ? », « c'est quelle couleur déjà ? », « la couturière ferme quand ? »).
Aucun outil occidental n'y touche — Zola et Joy ignorent jusqu'à l'existence du
rituel. Et pourtant nous avons *déjà* le champ qui le porte : `Invite.cote`,
en base depuis le début, exposé dans `to_dict()`, et quasi muet.

La touche : la délégation
--------------------------
Ce n'est PAS un champ « dress code » froid. C'est l'appartenance rendue
visible avant même d'avoir cousu un fil. L'invitation ne dit pas « portez du
turquoise » : elle *porte* déjà le turquoise, et souffle « vous porterez ces
couleurs avec 40 autres proches de la mariée ». On ne reçoit pas une consigne,
on découvre qu'on fait partie d'une délégation.

Monté en simple sélecteur de couleur, c'est un caillou. Le diamant tient à
deux facettes : **l'invitation qui se pare des couleurs du groupe** et
**l'ancrage niche** — personne d'autre ne fait l'aso-ebi.

Chantier explicitement écarté
-----------------------------
**Collecter l'argent du pagne** par groupe (mobile money) tombe dans les flux
financiers multi-tenant : c'est ADR-002 / Stripe Connect / CinetPay
marketplace, bloqué jusqu'à sa propre preuve. Le pagne visuel, lui, ne touche
pas un centime — et c'est pour ça qu'il est livrable aujourd'hui.
"""

import json
import re

from sqlalchemy import select

from models import Invite


# Un groupe : une couleur, un tissu, une échéance. Trois champs, pas trente.
CHAMPS = ("couleur", "pagne", "limite")

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def charger(evenement):
    """Le dictionnaire {cote: {couleur, pagne, limite}} d'un événement."""
    try:
        d = json.loads(evenement.cotes_config or "{}")
        return d if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


def normaliser(brut):
    """Valide et nettoie la configuration reçue du client.

    On refuse silencieusement ce qui ne tient pas (couleur mal formée, date
    illisible) plutôt que d'échouer : une couleur invalide ne doit jamais
    empêcher un organisateur d'enregistrer le reste de sa page.
    """
    if not isinstance(brut, dict):
        return {}
    sortie = {}
    for cote, cfg in brut.items():
        if not isinstance(cfg, dict):
            continue
        nom = str(cote).strip()[:20]
        if not nom:
            continue
        propre = {}
        couleur = str(cfg.get("couleur", "")).strip()
        if _HEX.match(couleur):
            propre["couleur"] = couleur.upper()
        pagne = str(cfg.get("pagne", "")).strip()[:80]
        if pagne:
            propre["pagne"] = pagne
        limite = str(cfg.get("limite", "")).strip()
        if _DATE.match(limite):
            propre["limite"] = limite
        if propre:
            sortie[nom] = propre
    return sortie


def enregistrer(evenement, brut):
    evenement.cotes_config = json.dumps(normaliser(brut), ensure_ascii=False)


def pour_invite(evenement, invite):
    """La parure du groupe auquel appartient cet invité (ou None).

    Le lien signé sait déjà à quel groupe l'invité appartient : c'est ce qui
    permet à sa carte de s'ouvrir *déjà habillée de SES couleurs*, sans qu'il
    ait rien à choisir ni à comprendre.
    """
    cote = (invite.cote or "").strip()
    if not cote:
        return None
    cfg = charger(evenement).get(cote)
    if not cfg:
        return None
    return {"cote": cote, **cfg}


def jauges(session, evenement):
    """Par groupe : (confirmés, attendus). Une jauge, pas un tableau de bord.

    Le seul chiffre qui soulage l'organisateur : « Côté mariée : 40 pagnes
    confirmés / 55 ». C'est la fin de la relance manuelle sur WhatsApp.

    Discipline : on compte, on ne nomme pas. Aucune liste de « ceux qui n'ont
    pas encore pris leur pagne » — ce serait transformer une famille en
    tableau de relance.
    """
    config = charger(evenement)
    if not config:
        return []
    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == evenement.id)).all()

    sortie = []
    for cote, cfg in config.items():
        membres = [i for i in invs if (i.cote or "").strip() == cote]
        if not membres:
            continue
        sortie.append({
            "cote": cote,
            "couleur": cfg.get("couleur", ""),
            "pagne": cfg.get("pagne", ""),
            "limite": cfg.get("limite", ""),
            "confirmes": sum(1 for i in membres if i.pagne_confirme),
            "attendus": len(membres),
        })
    sortie.sort(key=lambda g: g["cote"])
    return sortie
