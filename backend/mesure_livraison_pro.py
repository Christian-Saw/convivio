"""
La mesure d'avant : le comportement existe-t-il déjà ?

L'idée du 2026-07-31 propose une première étape en trois gestes, dont un seul
est du code. Le voici — et c'est le meilleur signal qui soit :

    « Si des photos en pleine résolution se sont DÉJÀ glissées dans la galerie
      des pilotes, c'est qu'un pro (ou les mariés avec ses fichiers) contourne
      déjà l'absence de chemin : le comportement existe avant la
      fonctionnalité. »

Les deux autres gestes ne se codent pas, et ce script les rappelle en sortie
pour qu'on ne les oublie pas — c'est arrivé assez souvent dans ce projet pour
qu'on prenne la précaution.

    python -m mesure_livraison_pro
"""

import logging

from sqlalchemy import select, func

log = logging.getLogger("mesure_livraison_pro")

# Au-delà de ce côté en pixels, l'image ne vient pas d'un envoi de galerie
# ordinaire : le dépôt invité redimensionne à 1600 px (voir galerie_upload).
# Une trace au-dessus est donc soit un import direct, soit un fichier pro.
SEUIL_PRO_PX = 2000


def mesurer(session):
    """Retourne le bilan. Aucune donnée personnelle : on compte, on ne nomme pas."""
    from models import Media

    total = session.scalar(select(func.count()).select_from(Media)) or 0
    grandes = session.scalar(
        select(func.count()).select_from(Media)
        .where(Media.largeur >= SEUIL_PRO_PX)) or 0

    # Par événement : c'est la concentration qui parle. Cinq cents grandes
    # images sur UN événement = un professionnel. Deux ici et là = du bruit.
    par_evenement = session.execute(
        select(Media.evenement_id, func.count())
        .where(Media.largeur >= SEUIL_PRO_PX)
        .group_by(Media.evenement_id)).all()

    concentres = sorted(((n, ev) for ev, n in par_evenement), reverse=True)
    return {
        "medias_total": total,
        "au_dessus_du_seuil": grandes,
        "seuil_px": SEUIL_PRO_PX,
        "evenements_concernes": len(par_evenement),
        "plus_forte_concentration": concentres[0][0] if concentres else 0,
    }


def _lecture(bilan):
    """L'interprétation, écrite d'avance pour éviter de la tordre après coup."""
    if bilan["medias_total"] == 0:
        return ("Aucune photo en base : la mesure ne dit rien. À relancer quand "
                "les pilotes auront rempli leurs galeries.")
    if bilan["plus_forte_concentration"] >= 50:
        return ("SIGNAL FORT : un événement porte déjà des dizaines d'images "
                "haute résolution. Quelqu'un contourne l'absence de chemin — "
                "le comportement existe avant la fonctionnalité.")
    if bilan["au_dessus_du_seuil"] > 0:
        return ("Signal faible : quelques images haute résolution, dispersées. "
                "Peut n'être qu'un invité au bon téléphone. Ne suffit pas.")
    return ("AUCUN SIGNAL : personne n'a essayé de faire passer des photos "
            "professionnelles par la galerie. L'idée retourne au vivier — et "
            "on a économisé un trimestre.")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from db import SessionLocal
    s = SessionLocal()
    try:
        bilan = mesurer(s)
        log.info("Mesure « livraison pro » : %s", bilan)
        log.info("\n%s", _lecture(bilan))
        log.info(
            "\nLes DEUX autres gestes, qui ne se codent pas :\n"
            "  1. Une question à UX-01 : « Qui a fait vos photos ? Combien de\n"
            "     temps avant de les recevoir ? Comment vous les a-t-il\n"
            "     livrées ? Est-ce que toute la famille les a vues ? »\n"
            "  2. Trois appels à des photographes de mariage de la diaspora,\n"
            "     avec RIEN à vendre : « Comment tu livres aujourd'hui, et\n"
            "     qu'est-ce qui te coûte le plus de temps après un mariage ? »\n"
            "     Si les trois répondent « Pixieset, ça marche très bien »,\n"
            "     l'idée retourne au vivier.\n"
            "\nC'est la seule idée du vivier qui exige le oui d'un tiers qui\n"
            "n'est pas notre client. Sans ce oui, il n'y a rien.")
    finally:
        SessionLocal.remove()


if __name__ == "__main__":
    main()
