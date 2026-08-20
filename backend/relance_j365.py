"""
Relance anniversaire J+365 (ADR-003 Phase 1 — boucle de rétention).

Un an après l'événement, l'organisateur reçoit « Joyeux anniversaire
d'événement » avec un lien vers sa galerie — juste avant la purge photos
à 13 mois (N4) : la fenêtre est volontairement synchronisée.

Garde-fous :
  - feature flag MUR_SOUVENIRS_ACTIF (défaut éteint) ;
  - fenêtre bornée J+365 → J+365+RELANCE_ANNIV_FENETRE_JOURS (7 j) : au
    premier lancement du cron, aucun mail sur des événements trop anciens ;
  - idempotente (evenements.relance_anniversaire_le) ;
  - ne part pas si photos purgées, galerie coupée, ou galerie vide.

Exécution (cron quotidien, voir GUIDE_DEPLOIEMENT.md) :
    python -m relance_j365            # envoi réel
    python -m relance_j365 --dry-run  # montre sans envoyer
"""

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

import config
import mailer
import notif_i18n
import storage
from models import Compte, Evenement

log = logging.getLogger("relance_j365")


def _date_evenement(ev):
    try:
        a, m, j = (int(x) for x in (ev.date_ceremonie or "").split("-"))
        return date(a, m, j)
    except (ValueError, AttributeError):
        return None


def _nb_photos(evenement_id):
    try:
        return len([k for k in storage.get_storage().lister_prefix(f"{evenement_id}/galerie/")
                    if k.lower().endswith(".jpg")])
    except Exception:
        return 0


def _envoyer(s, ev):
    proprietaire = s.get(Compte, ev.compte_id)
    if not proprietaire or not proprietaire.email:
        return False
    N = notif_i18n.strings(ev.langue)
    titre_ev = ev.titre or " & ".join(x for x in (ev.nom_marie, ev.nom_mariee) if x) or ev.id
    lien = f"{config.PUBLIC_BASE_URL}/galerie/{ev.id}"
    corps = N["anniv_text"].format(titre=titre_ev)
    html = mailer.gabarit_html(
        N["anniv_title"],
        [N["anniv_p1"].format(titre=f"<b>{titre_ev}</b>"), N["anniv_p2"]],
        bouton=(N["anniv_btn"], lien),
        pied=N["anniv_pied"])
    mailer.get_mailer().envoyer(proprietaire.email, N["anniv_subject"], corps, html=html)
    return True


def executer(s, aujourd_hui=None, dry_run=False):
    """Passe quotidienne. Retourne un bilan {envoyees, erreurs}."""
    if not config.MUR_SOUVENIRS_ACTIF:
        return {"envoyees": 0, "erreurs": 0, "flag": "inactif"}
    aujourd_hui = aujourd_hui or date.today()
    bilan = {"envoyees": 0, "erreurs": 0}
    for ev in s.scalars(select(Evenement)).all():
        try:
            d = _date_evenement(ev)
            if not d or ev.relance_anniversaire_le or ev.purge_photos_le:
                continue
            anniversaire = d + timedelta(days=365)
            if not (anniversaire <= aujourd_hui
                    <= anniversaire + timedelta(days=config.RELANCE_ANNIV_FENETRE_JOURS)):
                continue
            if ev.galerie_active is not None and not ev.galerie_active:
                continue
            if _nb_photos(ev.id) == 0:
                continue  # rien à revivre : pas de mail creux
            log.info("Relance J+365 -> evenement %s%s", ev.id, " [dry-run]" if dry_run else "")
            if not dry_run and _envoyer(s, ev):
                ev.relance_anniversaire_le = datetime.now(timezone.utc)
                s.commit()
            bilan["envoyees"] += 1
        except Exception:
            s.rollback()
            log.exception("Relance en echec pour l'evenement %s", ev.id)
            bilan["erreurs"] += 1
    return bilan


def main():
    import argparse
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Relance anniversaire J+365 (ADR-003)")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    from db import SessionLocal
    s = SessionLocal()
    try:
        log.info("Bilan relance : %s", executer(s, dry_run=args.dry_run))
    finally:
        SessionLocal.remove()


if __name__ == "__main__":
    main()
