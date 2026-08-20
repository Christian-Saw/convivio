"""
Fuseau horaire de l'événement — le pré-requis nommé par « Le battement » (2026-07-28).

Le problème
-----------
`date_ceremonie` et `heure_ceremonie` sont des chaînes nues ; `Arrivee.horodatage`
est en UTC. Tant que personne ne compare les deux, ça tient. Dès qu'on veut
savoir « l'événement a-t-il commencé ? » — pour une veille jour J, pour ouvrir
la phase du pass vivant, pour éteindre un jeton de porte — il faut savoir si
« 19h » est celui de Ouagadougou ou de Montréal. Quatre heures d'écart.

Ce module donne une réponse unique à cette question, pour que trois endroits
du code cessent chacun d'en bricoler une.

Ce qu'on refuse de faire
------------------------
1. **Déduire le fuseau de la devise.** Ça marcherait aujourd'hui et casserait
   le jour où un couple burkinabè paie en CAD — c'est-à-dire exactement notre
   clientèle de la diaspora.
2. **Deviner un fuseau pour les événements existants.** Une supposition
   invisible est pire qu'une marge assumée : `fuseau` vide garde le
   comportement historique (marges larges), et on le dit.

Dépendance : `zoneinfo` (bibliothèque standard depuis Python 3.9), avec repli
sur UTC si la base de données de fuseaux manque sur le système. Zéro nouveau
fournisseur, comme l'exige la charte.
"""

from datetime import datetime, timezone, timedelta

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # Python < 3.9 : très improbable ici, mais on ne casse pas
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception


# Marge utilisée quand le fuseau est INCONNU : assez large pour couvrir la
# nuit dans n'importe quel fuseau (UTC−12 à UTC+14). C'est le comportement
# historique, conservé tel quel pour les événements créés avant cette colonne.
MARGE_INCONNU_H = 14


def valide(nom):
    """Le nom IANA est-il reconnu par le système ? (« America/Toronto »)"""
    nom = str(nom or "").strip()
    if not nom or ZoneInfo is None:
        return False
    try:
        ZoneInfo(nom)
        return True
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False


def normaliser(nom):
    """Retourne le nom s'il est valide, sinon "" — jamais une supposition."""
    nom = str(nom or "").strip()[:64]
    return nom if valide(nom) else ""


def _zone(nom):
    return ZoneInfo(nom) if valide(nom) else timezone.utc


def instant(date_ceremonie, heure="00:00", fuseau=""):
    """L'instant UTC correspondant à une date/heure locale de l'événement.

    Retourne None si la date est absente ou illisible : tous les appelants
    doivent savoir retomber sur leur comportement de repli, jamais échouer.
    """
    try:
        annee, mois, jour = (int(x) for x in str(date_ceremonie).split("-"))
    except (ValueError, AttributeError, TypeError):
        return None
    try:
        h, m = (int(x) for x in str(heure or "00:00").split(":")[:2])
    except (ValueError, AttributeError, TypeError):
        h, m = 0, 0
    try:
        local = datetime(annee, mois, jour, h, m, tzinfo=_zone(fuseau))
    except ValueError:
        return None
    return local.astimezone(timezone.utc)


def fenetre_journee(date_ceremonie, fuseau="", marge_apres_h=12):
    """(début, fin) en UTC de la journée de l'événement.

    Avec un fuseau connu, la fenêtre est serrée : minuit local → minuit local
    + 24 h + `marge_apres_h` (la fête déborde sur la nuit). Sans fuseau, on
    élargit de MARGE_INCONNU_H de chaque côté — moins précis, jamais faux.

    Retourne (None, None) si la date est illisible.
    """
    debut = instant(date_ceremonie, "00:00", fuseau)
    if debut is None:
        return None, None
    if valide(fuseau):
        return debut, debut + timedelta(hours=24 + marge_apres_h)
    return (debut - timedelta(hours=MARGE_INCONNU_H),
            debut + timedelta(hours=24 + MARGE_INCONNU_H))


def phase(date_ceremonie, fuseau="", maintenant=None):
    """'avant' | 'jour_j' | 'apres'. Repli sur 'avant' si la date manque.

    Source unique de vérité pour le pass vivant (E8) : la phase ne doit pas
    être calculée deux fois avec deux marges différentes.
    """
    debut, fin = fenetre_journee(date_ceremonie, fuseau)
    if debut is None:
        return "avant"
    now = maintenant or datetime.now(timezone.utc)
    if now < debut:
        return "avant"
    if now > fin:
        return "apres"
    return "jour_j"
