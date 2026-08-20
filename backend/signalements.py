"""
Le signalement par les invités — cent paires d'yeux présentes.

Le raisonnement
---------------
Le manque le plus sérieux de la modération n'était ni l'IA ni le filtre : c'est
que **l'organisateur est à son propre mariage**. Si une photo ignoble arrive à
21 h pendant la réception, personne ne regarde l'écran d'administration. Les
invités, eux, sont là, et ils la voient dans la seconde.

Un modèle de classification, aussi bon soit-il, n'est pas présent. Eux le sont.

L'asymétrie qui fixe le seuil
------------------------------
Deux erreurs possibles, de coûts très différents :

  - masquer à tort une vraie photo de mariage → **réversible**. L'organisateur
    est prévenu et la rétablit d'un geste. Quelques heures d'absence, pas une
    perte.
  - laisser en place une photo ignoble → le mal se produit pendant la fête,
    devant la famille, et ne se répare pas.

Le masquage étant réversible et l'alerte immédiate, un seuil BAS est le bon
choix. Trois signalements distincts.

Ce que ce dispositif n'est pas
-------------------------------
**Ce n'est pas une protection forte.** Vider son stockage local suffit à
émettre plusieurs signalements depuis le même navigateur. Le dire clairement
vaut mieux que de le laisser croire : c'est un ralentisseur, pas une serrure.
Ce qui borne l'abus, c'est que le masquage est réversible et que l'organisateur
voit tout.

Trois disciplines, non négociables
-----------------------------------
1. **On ne nomme jamais celui qui signale.** L'organisateur voit un nombre,
   pas des noms. Un mariage où l'on saurait qui a signalé la photo de qui
   deviendrait une brouille de famille pour dix ans.
2. **Le signalement est invisible publiquement.** Aucun compteur sur la photo :
   afficher « 2 signalements » serait déjà une accusation.
3. **L'auteur du dépôt n'est pas averti.** Il est présent, dans la salle. Lui
   dire pendant la fête, c'est provoquer la scène qu'on voulait éviter.
"""

import logging

import config
from sqlalchemy import func, select

from models import Media, Signalement

log = logging.getLogger(__name__)


def _compter(session, media_id):
    return int(session.scalar(select(func.count()).select_from(Signalement)
                              .where(Signalement.media_id == media_id)) or 0)


def signaler(session, evenement_id, nom_fichier, empreinte, motif=""):
    """Enregistre un signalement. Retourne (ok, erreur).

    Réponse volontairement IDENTIQUE que le signalement soit nouveau ou déjà
    émis : sinon l'auteur d'un abus apprendrait, en réessayant, combien de
    signalements il a réussi à placer.
    """
    empreinte = str(empreinte or "").strip()[:40]
    if not empreinte:
        return False, "Empreinte manquante"

    media = session.scalar(select(Media).where(
        Media.evenement_id == evenement_id,
        Media.nom_fichier == nom_fichier))
    if media is None:
        return False, "Photo introuvable"

    deja = session.scalar(select(Signalement).where(
        Signalement.media_id == media.id,
        Signalement.empreinte == empreinte))
    if deja is not None:
        return True, None      # idempotent, et silencieux

    session.add(Signalement(media_id=media.id, evenement_id=evenement_id,
                            empreinte=empreinte,
                            motif=str(motif or "").strip()[:40]))
    session.commit()

    # Le masquage ne s'applique qu'à une photo actuellement publiée : on ne
    # veut pas écraser un « rejete » (verdict du filtre) par un « signale ».
    if media.statut == "publie" and _compter(session, media.id) >= config.SIGNALEMENTS_MASQUAGE:
        media.statut = "signale"
        session.commit()
        _prevenir(session, evenement_id, media)
    return True, None


def _prevenir(session, evenement_id, media):
    """Un e-mail à l'organisateur, sans nommer personne.

    Envoyé UNE SEULE FOIS, au franchissement du seuil : les signalements
    suivants ne rajoutent rien, puisque la photo est déjà masquée.
    """
    try:
        import mailer
        from models import Evenement, Compte
        ev = session.get(Evenement, evenement_id)
        compte = session.get(Compte, ev.compte_id) if ev else None
        if not compte or not compte.email:
            log.warning("Photo masquee sur %s : aucun e-mail pour prevenir", evenement_id)
            return
        mailer.get_mailer().envoyer(
            compte.email,
            "Une photo de votre galerie a été masquée",
            "Plusieurs invités ont signalé une photo de votre galerie. Elle a "
            "été retirée de l'affichage par précaution — personne ne la voit "
            "plus.\n\n"
            "Rien n'est supprimé : vous seul pouvez la consulter depuis votre "
            "espace, et la rétablir si le signalement vous paraît infondé.\n\n"
            "Nous ne vous disons pas qui a signalé, et nous n'avons prévenu "
            "personne d'autre.\n")
    except Exception:
        log.exception("Alerte de signalement non delivree (evenement %s)", evenement_id)


def lister(session, evenement_id):
    """Ce que l'organisateur doit voir pour arbitrer. Des nombres, pas des noms."""
    medias = session.scalars(select(Media).where(
        Media.evenement_id == evenement_id,
        Media.statut.in_(("signale", "rejete")))
        .order_by(Media.cree_le.desc())).all()
    sortie = []
    for m in medias:
        sortie.append({
            "id": m.id,
            "nom": m.nom_fichier,
            "statut": m.statut,
            # « signale » = des invités ; « rejete » = le filtre automatique.
            # La distinction change l'arbitrage : un rejet machine est souvent
            # un faux positif (tenue traditionnelle, photo de plage), un
            # signalement humain beaucoup moins.
            "origine": "invites" if m.statut == "signale" else "filtre",
            "signalements": _compter(session, m.id),
            "cree_le": m.cree_le.isoformat() if m.cree_le else None,
        })
    return sortie


def retablir(session, evenement_id, media_id):
    """L'organisateur tranche : la photo revient. Retourne (ok, erreur).

    Les signalements sont EFFACÉS au rétablissement, sinon la photo serait
    re-masquée au signalement suivant et la décision de l'organisateur ne
    tiendrait pas. C'est lui qui arbitre, pas le compteur.
    """
    media = session.get(Media, media_id)
    if media is None or media.evenement_id != evenement_id:
        return False, "Photo introuvable"
    for s in session.scalars(select(Signalement).where(
            Signalement.media_id == media.id)).all():
        session.delete(s)
    media.statut = "publie"
    session.commit()
    return True, None
