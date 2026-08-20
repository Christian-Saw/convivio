"""
La parole des absents (idée du 2026-07-25, angle Émotion).

Le constat
----------
Dans un mariage de la diaspora, la moitié de la famille n'est pas dans la
salle : la grand-mère restée à Ouaga, l'oncle bloqué par un visa, la cousine
qui n'a pas les moyens du billet. Le RSVP le sait déjà — il enregistre un
`non` — mais il en fait le pire écran du produit : un cul-de-sac froid,
« Merci, dommage », rideau.

Or dans notre culture l'absent n'est pas rien : sa **bénédiction** compte
autant que sa présence, parfois plus quand c'est un aîné. Aujourd'hui ces mots
se perdent dans des vocaux WhatsApp éparpillés que personne ne rassemble.
Aucun outil occidental ne regarde le « non » : pour Zola et Joy, c'est un
chiffre à soustraire.

L'idée : le mur qu'on ne construit pas devient un pont
------------------------------------------------------
Quand l'invité décline, sa page ne se ferme pas. Elle s'ouvre doucement :
« Vous ne serez pas parmi nous ce jour-là — mais vos mots, eux, peuvent y
être. » Il laisse un vœu. Ces paroles se rassemblent en un seul endroit que
les mariés gardent.

Ce n'est PAS un livre d'or (tiède, générique, pour ceux qui viennent). Le
diamant tient à une seule facette : **cueillir la parole à l'instant du
refus**, faire du plus mauvais écran du RSVP le plus beau.

Ce que ce module ne fait pas, volontairement
---------------------------------------------
1. **La voix.** L'aîné qui n'écrit pas mais qui parle est au plus près de
   notre oralité — et suppose de stocker de l'audio (autre pipeline que
   Pillow) et pose une question de donnée sensible (la voix est un
   identifiant biométrique potentiel). Chantier à part, jamais collé au
   premier incrément texte.
2. **Une conservation au-delà de la purge.** La bénédiction vit sur `Invite`
   et part donc avec les invités à 6 mois (`purge_rgpd.py`). Les mariés
   voudront la garder — mais garder un texte nominatif au-delà de l'échéance
   qui devait l'effacer est un changement de finalité, avec sa base légale
   propre. À traiter comme le carnet, pas en douce.
3. **Une modération automatique.** Seul un invité au lien signé peut écrire :
   le volume est faible et nominatif. Les mariés masquent à la main.
"""

import json

from sqlalchemy import select

from models import Invite


LONGUEUR_MAX = 1000


def nettoyer(texte):
    """Borne la longueur et retire les blancs superflus. Rien d'autre.

    On ne « corrige » pas la parole de quelqu'un : ni majuscules forcées, ni
    ponctuation ajoutée. Un aîné qui écrit en majuscules écrit en majuscules.
    """
    return (str(texte or "")).strip()[:LONGUEUR_MAX]


def enregistrer(session, invite, texte):
    """Attache une bénédiction à un invité. Retourne True si quelque chose a changé.

    Écrire une bénédiction ne modifie NI la réponse RSVP ni le statut : c'est
    un geste qui vient après le « non », pas un moyen détourné de le changer.
    """
    propre = nettoyer(texte)
    if propre == (invite.benediction or ""):
        return False
    invite.benediction = propre
    # Un invité qui réécrit son mot le démasque : il reprend la parole.
    if propre:
        invite.benediction_masquee = False
    session.commit()
    return True


def lister(session, evenement_id, publiques_seulement=False):
    """Les bénédictions d'un événement, de la plus récente à la plus ancienne.

    `publiques_seulement` retire celles que les mariés ont masquées — c'est la
    vue destinée à être montrée, projetée ou lue à voix haute.
    """
    invs = session.scalars(
        select(Invite).where(
            Invite.evenement_id == evenement_id,
            Invite.benediction != "",
        )).all()

    sortie = []
    for inv in invs:
        if publiques_seulement and inv.benediction_masquee:
            continue
        sortie.append({
            "invite_id": inv.id,
            # Le message arrive nominatif sans que personne n'ait eu à créer
            # de compte : c'est le lien signé qui dit qui écrit.
            "auteur": f"{inv.prenom} {inv.nom}".strip(),
            "texte": inv.benediction,
            "masquee": bool(inv.benediction_masquee),
            "le": inv.rsvp_le.isoformat() if inv.rsvp_le else None,
        })
    # Tri en Python : la colonne d'horodatage peut être nulle sur d'anciennes
    # réponses, et un ORDER BY SQL sur NULL diffère selon le moteur.
    sortie.sort(key=lambda b: b["le"] or "", reverse=True)
    return sortie


def compter(session, evenement_id):
    """(reçues, absents) — pour savoir si la fonction sert réellement.

    Le second nombre est le dénominateur honnête : si personne ne dit non,
    cette fonctionnalité est un poids mort, et il faut pouvoir le voir.
    """
    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == evenement_id)).all()
    absents = sum(1 for i in invs if i.rsvp_reponse == "absent")
    recues = sum(1 for i in invs if (i.benediction or "").strip())
    return recues, absents


def resume_export(invite):
    """Ligne d'export CSV — la bénédiction fait partie des données de l'invité.

    Conséquence directe de la purge : les mariés doivent pouvoir emporter ces
    mots avant l'échéance des 6 mois. C'est la réponse honnête au point 2
    du docstring — on n'étend pas la conservation, on facilite l'export.
    """
    return json.dumps({"auteur": f"{invite.prenom} {invite.nom}".strip(),
                       "texte": invite.benediction or ""}, ensure_ascii=False)
