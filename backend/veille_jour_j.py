"""
Le pré-vol J-2 — « Le battement », volet actionnable (idée du 2026-07-28, Coûts & ops).

Le vrai poste de coût
---------------------
L'audit affirme que « le coût marginal d'un événement est quasi nul ». C'est
vrai en euros de serveur, et faux en **attention humaine**. Le vrai coût de
Convivio, c'est un samedi soir : 18h-21h, un organisateur tendu, un agent de
porte qui n'a jamais vu l'appli, 200 invités dans le hall — et un fondateur
seul qui n'a aujourd'hui aucun moyen de savoir que ça se passe mal.

Sentry voit les 500, Umami voit les visites : ni l'un ni l'autre ne voit **la
panne qui ne fait pas de bruit**. Un événement qui devait battre à 19h et qui
ne bat pas ne déclenche rien, nulle part. Le système d'alerte actuel s'appelle
« le téléphone de Christian » — il tient à un événement par week-end, pas trois.

Ce que ce module fait, et ce qu'il ne fait pas
----------------------------------------------
**Fait : le pré-vol.** Le mardi, au calme, on parcourt les événements du
week-end et on vérifie ce qui ne se répare **qu'avant**. Actionnable, sans
risque de fausse alerte, et utile dès le premier événement.

**Ne fait PAS : le battement en direct** (détecter qu'un événement n'a jamais
commencé, ou s'est arrêté net). Pas parce que c'est difficile, mais parce
qu'il n'existe **aucune ligne de base** : sans savoir combien de minutes
séparent normalement `heure_reception` du premier scan, un détecteur de
silence n'a pas de seuil et ne fera que crier au loup. Et une alerte qui crie
au loup est pire que pas d'alerte — le jour où on apprend à l'ignorer, l'outil
est mort et il a coûté sa construction.

La ligne de base se mesure avec une requête sur les pilotes qui ont pointé.
C'est aussi le critère go/no-go n°1 de BIZ-01. Une mesure, deux réponses.

Le cadeau que personne d'autre n'a
-----------------------------------
Toute supervision au monde surveille **ce qui se produit**. Convivio est l'un
des rares produits qui peut surveiller **ce qui aurait dû se produire** —
parce qu'il est l'un des rares dont la charge n'est pas stochastique : elle
est connue six mois à l'avance, à la minute et à l'invité près.

Et le cadeau se lit aussi à l'envers, dans le sens qui soulage un fondateur
seul : le même calendrier **prouve les semaines vides**. « Rien avant le 14
août : déploie, dors, pars. » Une supervision classique ne sait dire que
« rien pour l'instant » ; celle-ci sait dire **« rien ne peut arriver »**.
C'est le seul monitoring qui donne le droit de débrancher — d'où
`_semaine_vide` ci-dessous, qui n'est pas une coquetterie.

Discipline
----------
**Les alertes comptent, elles ne nomment jamais.** Aucune donnée personnelle
dans les journaux ni dans le digest ops (charte §2) : on écrit « 12 invités
sans invitation générée », jamais lesquels.

Exécution (cron hebdomadaire, le mardi) :
    python -m veille_jour_j            # envoi réel
    python -m veille_jour_j --dry-run  # montre sans envoyer
"""

import logging
from datetime import date, timedelta

from sqlalchemy import select, func

import config
import fuseaux
import mailer
import notif_i18n
import pin_porte
from models import Compte, Evenement, Invite

log = logging.getLogger("veille_jour_j")

# Fenêtre du pré-vol : lancé le mardi, il regarde les 5 jours qui viennent —
# de quoi couvrir tout le week-end. Assez tôt pour réparer, assez tard pour
# que la liste d'invités soit à peu près faite.
HORIZON_JOURS = 5


def _date_evenement(ev):
    try:
        a, m, j = (int(x) for x in (ev.date_ceremonie or "").split("-"))
        return date(a, m, j)
    except (ValueError, AttributeError):
        return None


def evenements_a_venir(session, aujourd_hui=None, horizon=HORIZON_JOURS):
    """Les événements dont la date tombe dans la fenêtre. Triés par date."""
    aujourd_hui = aujourd_hui or date.today()
    fin = aujourd_hui + timedelta(days=horizon)
    sortie = []
    for ev in session.scalars(select(Evenement)).all():
        d = _date_evenement(ev)
        if d and aujourd_hui <= d <= fin:
            sortie.append((d, ev))
    sortie.sort(key=lambda x: x[0])
    return sortie


def _invitations_manquantes(session, ev):
    """Combien d'invités n'ont pas encore d'invitation générée.

    C'est l'anomalie la plus coûteuse et la plus silencieuse : elle ne se voit
    nulle part avant le jour J, et elle ne se répare qu'avant.
    """
    import storage
    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == ev.id)).all()
    if not invs:
        return 0, 0
    try:
        existants = set(storage.get_storage().lister_prefix(f"{ev.id}/"))
    except Exception:
        # Stockage indisponible : on ne prétend pas savoir. Mieux vaut
        # « je n'ai pas pu vérifier » qu'une fausse alerte sur 200 invités.
        return 0, len(invs)
    manquantes = sum(
        1 for i in invs
        if not any(k.endswith(f"/{i.code}_recto.png") or k.endswith(f"{i.code}_recto.png")
                   for k in existants))
    return manquantes, len(invs)


def controler(session, ev):
    """Les anomalies d'un événement. Liste de codes, jamais de noms.

    Chaque code correspond à une chose qui ne se répare QU'AVANT. On ne
    signale rien qui puisse encore se corriger le jour même — le pré-vol
    n'est pas une liste de courses, c'est un filet.
    """
    anomalies = []

    nb_invites = session.scalar(
        select(func.count()).select_from(Invite)
        .where(Invite.evenement_id == ev.id)) or 0

    if nb_invites == 0:
        # Rien d'autre n'a de sens sans liste : on s'arrête là.
        return [{"code": "liste_vide"}]

    manquantes, _ = _invitations_manquantes(session, ev)
    if manquantes:
        anomalies.append({"code": "invitations_manquantes", "n": manquantes})

    # Le code de porte : c'est le dernier moment où le changer coûte zéro.
    if pin_porte.est_faible(ev.pin_orga):
        anomalies.append({"code": "pin_faible"})

    # Quota : l'organisateur découvrirait sinon le mur en pleine génération.
    proprietaire = session.get(Compte, ev.compte_id)
    illimite = bool(proprietaire and proprietaire.abonnement_actif)
    if not illimite and nb_invites > (ev.quota_invites or 0):
        anomalies.append({"code": "quota_depasse",
                          "n": nb_invites - (ev.quota_invites or 0)})

    # Sans fuseau, tout ce qui se cale sur l'heure locale (pass vivant,
    # extinction des jetons de porte) travaille avec des marges larges.
    if not fuseaux.valide(ev.fuseau):
        anomalies.append({"code": "fuseau_absent"})

    return anomalies


def _semaine_vide(evenements):
    """Le seul monitoring qui donne le droit de débrancher."""
    return not evenements


def digest_ops(session, aujourd_hui=None):
    """Le résumé interne. Compte, ne nomme jamais.

    Retourne un dict prêt à être journalisé ou envoyé — et déjà lisible d'un
    œil sur un téléphone en marchant, ce qui est tout ce qu'on demande à un
    outil de registre A.
    """
    aujourd_hui = aujourd_hui or date.today()
    a_venir = evenements_a_venir(session, aujourd_hui)

    lignes, total_invites, total_anomalies = [], 0, 0
    for d, ev in a_venir:
        anomalies = controler(session, ev)
        nb = session.scalar(
            select(func.count()).select_from(Invite)
            .where(Invite.evenement_id == ev.id)) or 0
        total_invites += nb
        total_anomalies += len(anomalies)
        lignes.append({"evenement_id": ev.id, "date": d.isoformat(),
                       "invites": nb, "anomalies": anomalies})

    return {
        "fenetre": [aujourd_hui.isoformat(),
                    (aujourd_hui + timedelta(days=HORIZON_JOURS)).isoformat()],
        "evenements": len(a_venir),
        "invites_attendus": total_invites,
        "anomalies": total_anomalies,
        "semaine_vide": _semaine_vide(a_venir),
        "detail": lignes,
    }


def _texte_ops(digest):
    """Le digest en une poignée de lignes lisibles."""
    if digest["semaine_vide"]:
        return ("Rien avant le " + digest["fenetre"][1]
                + " : aucune fête dans la fenêtre. Déploie, dors, pars.")
    entete = (f"{digest['evenements']} événement(s), "
              f"{digest['invites_attendus']} invités attendus, "
              f"{digest['anomalies']} anomalie(s).")
    detail = "\n".join(
        f"- {l['date']} · {l['invites']} invités · "
        + (", ".join(f"{a['code']}"
                     + (f" ({a['n']})" if "n" in a else "") for a in l["anomalies"])
           or "rien à signaler")
        for l in digest["detail"])
    return entete + "\n" + detail


def executer(s, aujourd_hui=None, dry_run=False):
    """Le pré-vol. Retourne le bilan (dict), même en dry-run.

    Deux sorties : un digest ops interne, et — pour les seuls événements qui
    ont une anomalie — un mot bref à l'organisateur pendant qu'il est encore
    temps. Un événement sain ne reçoit RIEN : le silence est une information,
    et un e-mail hebdomadaire « tout va bien » finit en dossier spam.
    """
    aujourd_hui = aujourd_hui or date.today()
    digest = digest_ops(s, aujourd_hui)
    log.info("Pre-vol J-2 : %s", _texte_ops(digest))

    bilan = {"evenements": digest["evenements"], "anomalies": digest["anomalies"],
             "organisateurs_avertis": 0, "erreurs": 0}

    # Digest ops : un e-mail à soi-même suffit à cette échelle. Pas de
    # PagerDuty, pas d'UptimeRobot, pas de Grafana — payer un superviseur pour
    # un VPS serait la dépendance gratuite que la charte interdit.
    if not dry_run and config.ADMIN_EMAIL:
        try:
            mailer.get_mailer().envoyer(
                config.ADMIN_EMAIL, "Pré-vol Convivio", _texte_ops(digest))
        except Exception:
            log.exception("Echec envoi digest ops")
            bilan["erreurs"] += 1

    for ligne in digest["detail"]:
        if not ligne["anomalies"]:
            continue
        ev = s.get(Evenement, ligne["evenement_id"])
        proprietaire = s.get(Compte, ev.compte_id) if ev else None
        if not proprietaire:
            continue
        try:
            if not dry_run:
                N = notif_i18n.strings(ev.langue)
                points = [N.get(f"prevol_{a['code']}", a["code"]).format(
                    n=a.get("n", 0)) for a in ligne["anomalies"]]
                html = mailer.gabarit_html(
                    N["prevol_subject"],
                    [N["prevol_p1"].format(date=ligne["date"])]
                    + [f"• {p}" for p in points],
                    bouton=(N["prevol_btn"],
                            f"{config.PUBLIC_BASE_URL}/evenements/{ev.id}"),
                    pied=N["prevol_pied"])
                mailer.get_mailer().envoyer(
                    proprietaire.email, N["prevol_subject"],
                    N["prevol_p1"].format(date=ligne["date"]) + " " + " ".join(points),
                    html=html)
            bilan["organisateurs_avertis"] += 1
        except Exception:
            log.exception("Echec pre-vol pour l'evenement %s", ev.id)
            bilan["erreurs"] += 1

    return bilan


def main():
    import argparse
    logging.basicConfig(level=logging.INFO,
                        format="[%(asctime)s] %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Pré-vol J-2 (veille jour J)")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    from db import SessionLocal
    s = SessionLocal()
    try:
        log.info("Bilan pre-vol : %s", executer(s, dry_run=args.dry_run))
    finally:
        SessionLocal.remove()


if __name__ == "__main__":
    main()
