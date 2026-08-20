"""
Livre photo automatisé J+7 (Mur de Souvenirs Phase 2 / E5).

Cycle complet :
  1. Cron quotidien : à J+7 après l'événement, si la galerie compte assez de
     photos, sélectionner les meilleures (score qualité, rafales repliées),
     générer un PDF de mise en page (fpdf2), créer un `print_order` brouillon
     et prévenir l'organisateur par e-mail (6 langues).
  2. L'organisateur commande en un clic : POST /livre/checkout — montant fixé
     CÔTÉ SERVEUR (config.LIVRE_PRIX), flux paiement existant réutilisé.
  3. Webhook de paiement (source de vérité) : brouillon → paye → envoi au
     partenaire print (print_provider) → envoye_partenaire.

Garde-fous :
  - feature flag MUR_SOUVENIRS_ACTIF ;
  - devises non couvertes par LIVRE_PRIX (ex. XOF) : pas de proposition —
    l'expédition print n'est pas viable en V1 (cf. Analyse_marge_livre_photo) ;
  - fenêtre bornée J+7 → J+7+LIVRE_FENETRE_JOURS ; idempotent (1 print_order
    par événement) ; photos purgées ou galerie coupée = pas de livre.

Exécution : python -m livre_photo [--dry-run]
"""

import io
import json
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

import config
import mailer
import notif_i18n
import storage
from models import Compte, Evenement, Media, PrintOrder

log = logging.getLogger("livre_photo")


def _date_evenement(ev):
    try:
        a, m, j = (int(x) for x in (ev.date_ceremonie or "").split("-"))
        return date(a, m, j)
    except (ValueError, AttributeError):
        return None


def selectionner_medias(s, evenement_id, maximum=None):
    """Les meilleures photos (têtes de groupe, tri engagement + qualité)."""
    import mur_souvenirs
    medias = s.scalars(select(Media).where(
        Media.evenement_id == evenement_id, Media.statut == "publie")).all()
    visibles = [m for m in medias if m.meilleure or not m.groupe_rafale]
    visibles = mur_souvenirs.ordonner_heritage(
        visibles, mur_souvenirs.carte_engagement(s, evenement_id))
    return visibles[: (maximum or config.LIVRE_NB_PHOTOS)]


def generer_pdf(evenement, medias):
    """PDF carré 21×21 : couverture (titre + date) puis une photo par page.

    Retourne les octets du PDF. Mise en page volontairement sobre — le
    partenaire imprime en pleine page, les marges protègent la découpe.
    """
    from fpdf import FPDF

    cote = config.LIVRE_COTE_MM  # mm — doit matcher le format du produit Gelato
    marge = 12
    pdf = FPDF(unit="mm", format=(cote, cote))
    pdf.set_auto_page_break(False)

    # Couverture.
    pdf.add_page()
    titre = evenement.titre or " & ".join(
        x for x in (evenement.nom_marie, evenement.nom_mariee) if x) or "Souvenirs"
    pdf.set_font("helvetica", "B", 30)
    pdf.set_y(cote / 2 - 20)
    pdf.multi_cell(0, 14, titre, align="C")
    if evenement.date_ceremonie:
        pdf.set_font("helvetica", "", 16)
        pdf.cell(0, 10, evenement.date_ceremonie, align="C")

    # Une photo par page, centrée, proportions respectées.
    st = storage.get_storage()
    utile = cote - 2 * marge
    for m in medias:
        data = st.read(f"{evenement.id}/galerie/{m.nom_fichier}")
        if not data:
            continue
        pdf.add_page()
        l, h = (m.largeur or 1), (m.hauteur or 1)
        ratio = min(utile / l, utile / h)
        larg, haut = l * ratio, h * ratio
        pdf.image(io.BytesIO(data),
                  x=(cote - larg) / 2, y=(cote - haut) / 2, w=larg, h=haut)

    return bytes(pdf.output())


def _notifier_organisateur(s, ev, commande):
    proprietaire = s.get(Compte, ev.compte_id)
    if not proprietaire or not proprietaire.email:
        return False
    N = notif_i18n.strings(ev.langue)
    titre_ev = ev.titre or " & ".join(x for x in (ev.nom_marie, ev.nom_mariee) if x) or ev.id
    lien = f"{config.PUBLIC_BASE_URL}/evenements/{ev.id}"
    prix = f"{commande.montant:.0f} {commande.devise}"
    corps = N["livre_text"].format(titre=titre_ev, n=len(json.loads(commande.media_noms)),
                                   prix=prix)
    html = mailer.gabarit_html(
        N["livre_title"],
        [N["livre_p1"].format(titre=f"<b>{titre_ev}</b>",
                              n=len(json.loads(commande.media_noms))),
         N["livre_p2"].format(prix=f"<b>{prix}</b>")],
        bouton=(N["livre_btn"], lien),
        pied=N["livre_pied"])
    mailer.get_mailer().envoyer(proprietaire.email, N["livre_subject"], corps, html=html)
    return True


def preparer_livre(s, ev):
    """Prépare le brouillon d'un événement : sélection + PDF + print_order."""
    medias = selectionner_medias(s, ev.id)
    if len(medias) < config.LIVRE_MIN_PHOTOS:
        return None
    pdf = generer_pdf(ev, medias)
    cle = f"{ev.id}/livre/livre.pdf"
    storage.get_storage().save(cle, pdf, "application/pdf")
    commande = PrintOrder(
        evenement_id=ev.id, statut="brouillon",
        media_noms=json.dumps([m.nom_fichier for m in medias]),
        pdf_cle=cle,
        montant=config.LIVRE_PRIX[(ev.devise or "").upper()],
        devise=(ev.devise or "").upper(),
    )
    s.add(commande)
    s.commit()
    return commande


def commandable(devise=""):
    """Peut-on RÉELLEMENT vendre un livre aujourd'hui ? (même patron que
    carton_honneur.disponible et livraison_pro.disponible)

    Pourquoi cette fonction existe
    -------------------------------
    Le chemin de PAIEMENT était déjà bien verrouillé : sans partenaire
    d'impression, `get_print_provider()` lève, la route de statut renvoie
    `commandable: false` et le checkout refuse en 503 avant d'encaisser. Rien
    ne pouvait être débité sans pouvoir être livré.

    Le chemin de PROPOSITION, lui, ne vérifiait rien. La passe quotidienne
    fabriquait le PDF et envoyait « votre livre souvenir est prêt » même sans
    imprimeur branché. L'organisateur cliquait, ne trouvait aucun bouton, et
    restait avec une promesse en l'air. Aucune perte d'argent — une perte de
    confiance, ce qui pour ce produit coûte plus cher.

    Règle : **on ne propose que ce qu'on peut honorer.** Le verrou doit être
    sur l'annonce autant que sur la caisse.
    """
    if not config.MUR_SOUVENIRS_ACTIF:
        return False
    if (devise or "").upper() not in config.LIVRE_PRIX:
        return False
    try:
        import print_provider
        print_provider.get_print_provider()
    except Exception:
        return False
    return True


def executer(s, aujourd_hui=None, dry_run=False):
    """Passe quotidienne : propose le livre aux événements éligibles à J+7."""
    if not config.MUR_SOUVENIRS_ACTIF:
        return {"proposes": 0, "erreurs": 0, "flag": "inactif"}
    # Un imprimeur non configuré n'est pas une erreur : c'est un état normal
    # tant que le devis n'est pas validé. On se tait et on ne promet rien.
    try:
        import print_provider
        print_provider.get_print_provider()
    except Exception:
        log.info("Livre photo : aucun partenaire d'impression configure — "
                 "aucune proposition envoyee (on ne promet pas ce qu'on ne "
                 "peut pas livrer).")
        return {"proposes": 0, "erreurs": 0, "flag": "sans_imprimeur"}
    aujourd_hui = aujourd_hui or date.today()
    bilan = {"proposes": 0, "erreurs": 0}
    for ev in s.scalars(select(Evenement)).all():
        try:
            d = _date_evenement(ev)
            if not d or ev.purge_photos_le:
                continue
            if (ev.devise or "").upper() not in config.LIVRE_PRIX:
                continue  # devise non couverte (ex. XOF) : pas de livre en V1
            if ev.galerie_active is not None and not ev.galerie_active:
                continue
            debut = d + timedelta(days=config.LIVRE_JOURS_APRES)
            if not (debut <= aujourd_hui <= debut + timedelta(days=config.LIVRE_FENETRE_JOURS)):
                continue
            if s.scalar(select(PrintOrder).where(PrintOrder.evenement_id == ev.id)):
                continue  # idempotent : une seule proposition par événement
            log.info("Livre photo -> evenement %s%s", ev.id, " [dry-run]" if dry_run else "")
            if not dry_run:
                commande = preparer_livre(s, ev)
                if commande:
                    _notifier_organisateur(s, ev, commande)
                    bilan["proposes"] += 1
            else:
                bilan["proposes"] += 1
        except Exception:
            s.rollback()
            log.exception("Livre photo en echec pour l'evenement %s", ev.id)
            bilan["erreurs"] += 1
    return bilan


def appliquer_paiement_livre(s, commande):
    """Paiement confirmé (webhook) : commande payée puis envoyée au partenaire."""
    import print_provider
    import expedition
    commande.statut = "paye"
    commande.maj_le = datetime.now(timezone.utc)
    s.commit()
    try:
        provider = print_provider.get_print_provider()
        adr = {c: getattr(commande, c, "") for c in (
            "dest_nom", "dest_ligne1", "dest_ligne2", "dest_ville",
            "dest_region", "dest_code_postal", "dest_pays",
            "dest_email", "dest_telephone")}
        commande.ref_partenaire = provider.creer_commande({
            "ref": commande.ref_paiement or commande.id,
            "devise": commande.devise,
            "pdf_url": f"{config.PUBLIC_BASE_URL}/api/evenements/{commande.evenement_id}/livre/pdf",
            "nb_pages": len(json.loads(commande.media_noms)) + 1,
            "produit": config.LIVRE_GELATO_UID,
            "expedition_uid": commande.expedition_uid,
            "destinataire": expedition._destinataire_gelato(adr),
        })
        commande.partenaire = "gelato" if config.GELATO_API_KEY else "fake"
        commande.statut = "envoye_partenaire"
        commande.echec_partenaire = ""
        commande.maj_le = datetime.now(timezone.utc)
        s.commit()
    except Exception as e:
        _echec_apres_encaissement(s, commande, e)


def _echec_apres_encaissement(s, commande, erreur):
    """Le client a payé et l'imprimeur n'a pas pris. Faire du bruit.

    L'ancienne version se contentait d'un `log.exception` et d'un commentaire
    « sera rejoué à la main ». Personne ne relit un fichier de log, et rien ne
    disait à quiconque qu'un rejeu était nécessaire : la commande dormait au
    statut « payé » indéfiniment, argent encaissé, client sans livre.

    Trois traces, parce qu'une seule finit toujours par être manquée :
      1. un statut DISTINCT (`paye_bloque`) — repérable par une requête SQL ;
      2. la raison en base, à côté de la commande concernée ;
      3. un e-mail à l'exploitant, le seul canal qui interrompt quelqu'un.

    On ne rembourse pas automatiquement : un remboursement décidé par une
    machine sur une erreur transitoire (l'imprimeur indisponible dix minutes)
    annulerait une commande parfaitement valide. C'est un geste humain, pris
    en connaissance de cause — mais il faut que l'humain soit prévenu.
    """
    commande.statut = "paye_bloque"
    commande.echec_partenaire = f"{type(erreur).__name__}: {erreur}"[:2000]
    commande.maj_le = datetime.now(timezone.utc)
    s.commit()
    log.error("COMMANDE PAYEE NON HONOREE %s (%s %s) : %s", commande.id,
              commande.montant, commande.devise, commande.echec_partenaire)
    if not config.ADMIN_EMAIL:
        log.error("ADMIN_EMAIL non configure : personne ne sera prevenu.")
        return
    try:
        import mailer
        mailer.get_mailer().envoyer(
            config.ADMIN_EMAIL,
            "Convivio — livre payé mais NON envoyé à l'imprimeur",
            "Un client a été débité et sa commande n'est pas partie.\n\n"
            f"Commande   : {commande.id}\n"
            f"Événement  : {commande.evenement_id}\n"
            f"Montant    : {commande.montant} {commande.devise}\n"
            f"Paiement   : {commande.ref_paiement}\n"
            f"Destination: {commande.dest_ville}, {commande.dest_pays}\n"
            f"Cause      : {commande.echec_partenaire}\n\n"
            "À faire : corriger la cause, puis rejouer l'envoi. Si ce n'est "
            "pas possible, rembourser le client — il a payé pour un livre "
            "qu'il n'aura pas.\n")
    except Exception:
        log.exception("Alerte d'echec non delivree pour la commande %s", commande.id)


def main():
    import argparse
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Livre photo J+7 (E5 / ADR-003)")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    from db import SessionLocal
    s = SessionLocal()
    try:
        log.info("Bilan livre photo : %s", executer(s, dry_run=args.dry_run))
    finally:
        SessionLocal.remove()


if __name__ == "__main__":
    main()
