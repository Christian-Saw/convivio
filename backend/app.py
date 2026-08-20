"""
Application Flask multi-tenant (API REST consommee par le front React).

Lancement dev :   python app.py
Production :      gunicorn "app:create_app()" -b 0.0.0.0:$PORT

Toutes les routes de donnees sont protegees par tenant_required, qui
garantit l'isolation entre comptes.
"""

import io as _io
import json
import logging

from PIL import Image

from flask import Flask, request, jsonify, g, send_file
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

import config
from db import engine, get_session, init_db
from models import (Compte, Evenement, Invite, Arrivee, Paiement, Table,
                    Contribution, PrintOrder, ClePorte, Don, CommandeCarton,
                    LivraisonPro)
import security as sec
import payments
import qr_signing
import storage
import types_evenement
import mailer
import notif_i18n
import pin_porte
import fuseaux
# Studio de cartes (ADR-004). `carte_document` n'est importe que pour ses
# BORNES (format minimal et maximal) : les routes valident les parametres
# d'URL contre la meme source que le validateur, et non contre des nombres
# recopies -- deux copies d'une borne finissent toujours par diverger.
import carte_document as cd
import carte_rendu
import studio


def create_app():
    # Observabilité : Sentry (alertes d'erreurs) — activé seulement si un DSN est fourni.
    if config.SENTRY_DSN:
        try:
            import sentry_sdk
            from sentry_sdk.integrations.flask import FlaskIntegration
            sentry_sdk.init(
                dsn=config.SENTRY_DSN,
                integrations=[FlaskIntegration()],
                environment=config.ENV,
                traces_sample_rate=0.0,   # pas de tracing de perf (gratuit, léger)
                send_default_pii=False,   # ne pas envoyer d'infos personnelles
            )
        except Exception:
            logging.getLogger(__name__).exception("Echec initialisation Sentry")

    app = Flask(__name__)
    # Derriere nginx : recuperer la vraie IP client (X-Forwarded-For) pour
    # que le rate limiting et les logs ne voient pas tous la meme IP proxy.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    # CORS restreint : "*" en dev, domaine(s) du front en prod.
    origins = [o.strip() for o in config.CORS_ORIGINS.split(",")] if config.CORS_ORIGINS != "*" else "*"
    CORS(app, origins=origins)
    # Taille maximale des televersements (photo / import).
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD

    # SECU : un plafond global de 12 Mo protège tous les endpoints publics,
    # mais il rejetterait les fichiers d'un photographe professionnel (un
    # export JPEG de reflex pèse couramment 8 à 20 Mo). Plutôt que de relever
    # le plafond POUR TOUT LE MONDE — ce qui rouvrirait l'abus sur la galerie
    # invités et l'import de fichiers — on l'élargit uniquement sur le chemin
    # de livraison professionnelle, qui est par ailleurs borné en nombre de
    # photos et fermable d'un clic par l'organisateur.
    @app.before_request
    def _plafond_par_chemin():
        if request.path.startswith("/api/livraison/") and request.path.endswith("/photo"):
            request.max_content_length = config.LIVRAISON_MAX_UPLOAD
    # Rate limiting (anti-bruteforce / anti-abus).
    # Si RATE_LIMIT_STORAGE_URI (ex. redis://redis:6379) est défini, les limites
    # sont partagées entre tous les workers ; sinon repli mémoire (par worker).
    limiter = Limiter(
        key_func=get_remote_address, app=app,
        default_limits=[config.RATE_LIMIT_DEFAUT],
        storage_uri=config.RATE_LIMIT_STORAGE_URI or "memory://",
    )
    if config.ENV == "test":
        limiter.enabled = False  # ne pas gêner la suite de tests
    # En production, le schéma est piloté UNIQUEMENT par Alembic (migrations).
    # En dev/test, on crée les tables automatiquement pour simplifier.
    if config.ENV != "production":
        init_db()

    # SEC-05 : en-têtes de sécurité au niveau de l'application elle-même.
    # Caddy les pose déjà en production, mais si l'API est un jour exposée
    # sans lui (autre reverse proxy, debug...), la défense reste en place.
    @app.after_request
    def _entetes_securite(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if config.ENV == "production":
            resp.headers.setdefault("Strict-Transport-Security",
                                    "max-age=31536000; includeSubDomains")
        return resp

    @app.teardown_appcontext
    def _cleanup(exc=None):
        get_session().remove()

    def db():
        return get_session()

    def _charger_json_sur(brut, defaut=None):
        """Une colonne JSON stockée en texte, en tolérant vide et corrompu."""
        try:
            return json.loads(brut) if brut else (defaut if defaut is not None else {})
        except (ValueError, TypeError):
            return defaut if defaut is not None else {}

    # ---------------------------------------------------------------
    # Sante
    # ---------------------------------------------------------------
    @app.get("/api/sante")
    def sante():
        # Sonde de santé pour la surveillance (UptimeRobot, etc.) : vérifie aussi
        # que la base répond. Renvoie 503 si la base est inaccessible, pour
        # déclencher une alerte même quand le serveur web, lui, répond encore.
        from sqlalchemy import text
        try:
            db().execute(text("SELECT 1"))
        except Exception:
            return jsonify({"statut": "degrade", "base": "ko", "env": config.ENV}), 503
        return {"statut": "ok", "base": "ok", "env": config.ENV}

    # ---------------------------------------------------------------
    # Authentification
    # ---------------------------------------------------------------
    @app.post("/api/auth/inscription")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def inscription():
        data = request.get_json(force=True, silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        mdp = data.get("mot_de_passe") or ""
        if not email or len(mdp) < 8:
            return jsonify({"erreur": "Une adresse e-mail valide et un mot de passe d'au moins 8 caractères sont requis"}), 400
        s = db()
        if s.scalar(select(Compte).where(Compte.email == email)):
            return jsonify({"erreur": "Un compte existe déjà avec cette adresse e-mail"}), 409
        compte = Compte(
            email=email,
            mot_de_passe_hash=sec.hacher_mot_de_passe(mdp),
            nom=data.get("nom", ""),
            type=data.get("type", "particulier"),
        )
        s.add(compte)
        s.commit()
        # « À ton tour » : si le filleul arrive avec un cadeau, on le rattache
        # ici mais on ne le CONSOMME pas — il se pose sur son premier
        # événement (dons.appliquer). Quelqu'un qui s'inscrit sans jamais
        # organiser n'a rien coûté, et le chiffre d'attribution ne doit
        # compter que les vraies fêtes.
        if data.get("don"):
            import dons
            dons.reclamer(s, data["don"], compte)
        return jsonify({"jeton": sec.generer_jeton(compte.id, compte.jeton_version),
                        "compte": compte.to_dict()}), 201

    @app.post("/api/auth/connexion")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def connexion():
        data = request.get_json(force=True, silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        mdp = data.get("mot_de_passe") or ""
        s = db()
        compte = s.scalar(select(Compte).where(Compte.email == email))
        if not compte or not sec.verifier_mot_de_passe(mdp, compte.mot_de_passe_hash):
            return jsonify({"erreur": "Identifiants invalides"}), 401
        return jsonify({"jeton": sec.generer_jeton(compte.id, compte.jeton_version),
                        "compte": compte.to_dict()})

    @app.post("/api/auth/mot-de-passe-oublie")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def mot_de_passe_oublie():
        data = request.get_json(force=True, silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        s = db()
        compte = s.scalar(select(Compte).where(Compte.email == email)) if email else None
        # On répond toujours pareil pour ne pas révéler si le compte existe.
        if compte:
            jeton = sec.generer_jeton_reset(compte.id)
            lien = f"{config.PUBLIC_BASE_URL}/reinitialiser?token={jeton}"
            corps = ("Bonjour,\n\nVous avez demandé à réinitialiser votre mot de passe.\n"
                     f"Ouvrez ce lien (valable 1 h) :\n{lien}\n\n"
                     "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail.")
            html = mailer.gabarit_html(
                "Réinitialisation de votre mot de passe",
                ["Bonjour,",
                 "Vous avez demandé à réinitialiser votre mot de passe Convivio. "
                 "Cliquez sur le bouton ci-dessous pour en choisir un nouveau."],
                bouton=("Réinitialiser mon mot de passe", lien),
                pied="Ce lien est valable 1 heure. Si vous n'êtes pas à l'origine de cette "
                     "demande, ignorez simplement cet e-mail — votre mot de passe reste inchangé.")
            try:
                mailer.get_mailer().envoyer(
                    compte.email, "Réinitialisation de votre mot de passe", corps, html=html)
            except Exception:
                app.logger.exception("Echec envoi e-mail de réinitialisation")
        return jsonify({"ok": True})

    @app.post("/api/auth/reinitialiser")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def reinitialiser():
        data = request.get_json(force=True, silent=True) or {}
        jeton = data.get("token") or ""
        mdp = data.get("mot_de_passe") or ""
        if len(mdp) < 8:
            return jsonify({"erreur": "Mot de passe trop court (8+ caractères)"}), 400
        compte_id = sec.lire_jeton_reset(jeton)
        if not compte_id:
            return jsonify({"erreur": "Lien invalide ou expiré"}), 400
        s = db()
        compte = s.get(Compte, compte_id)
        if not compte:
            return jsonify({"erreur": "Compte introuvable"}), 404
        compte.mot_de_passe_hash = sec.hacher_mot_de_passe(mdp)
        # SEC-01 : un reset de mot de passe révoque toutes les sessions
        # existantes (si le mot de passe a fuité, le voleur est déconnecté).
        compte.jeton_version = (compte.jeton_version or 0) + 1
        s.commit()
        return jsonify({"ok": True})

    @app.post("/api/auth/deconnexion-globale")
    @sec.auth_required
    def deconnexion_globale():
        """Révoque tous les jetons du compte (tous appareils) — SEC-01.

        Renvoie un jeton neuf pour que l'appareil courant reste connecté.
        """
        s = db()
        g.compte.jeton_version = (g.compte.jeton_version or 0) + 1
        s.commit()
        return jsonify({"ok": True,
                        "jeton": sec.generer_jeton(g.compte.id, g.compte.jeton_version)})

    # ---------------------------------------------------------------
    # Compte : droits RGPD / loi 25 (export et suppression des données)
    # ---------------------------------------------------------------
    @app.get("/api/compte/export")
    @sec.auth_required
    def exporter_compte():
        """Export complet des données personnelles du compte (portabilité)."""
        s = db()
        compte = g.compte
        evs = s.scalars(select(Evenement).where(Evenement.compte_id == compte.id)).all()
        donnees = {"compte": compte.to_dict(), "evenements": []}
        for ev in evs:
            invs = s.scalars(select(Invite).where(Invite.evenement_id == ev.id)).all()
            tables = s.scalars(select(Table).where(Table.evenement_id == ev.id)).all()
            paiements = s.scalars(select(Paiement).where(Paiement.evenement_id == ev.id)).all()
            contribs = s.scalars(select(Contribution).where(Contribution.evenement_id == ev.id)).all()
            donnees["evenements"].append({
                **ev.to_dict(),
                "invites": [i.to_dict() for i in invs],
                "tables": [t.to_dict() for t in tables],
                "paiements": [p.to_dict() for p in paiements],
                "contributions": [c.to_dict(public=False) for c in contribs],
            })
        resp = jsonify(donnees)
        resp.headers["Content-Disposition"] = "attachment; filename=convivio-mes-donnees.json"
        return resp

    @app.patch("/api/compte/email")
    @sec.auth_required
    def changer_email():
        """Change l'adresse e-mail du compte (confirmée par le mot de passe)."""
        data = request.get_json(force=True, silent=True) or {}
        nouvel = (data.get("email") or "").strip().lower()
        mdp = data.get("mot_de_passe") or ""
        if "@" not in nouvel or "." not in nouvel:
            return jsonify({"erreur": "Adresse e-mail invalide"}), 400
        if not sec.verifier_mot_de_passe(mdp, g.compte.mot_de_passe_hash):
            return jsonify({"erreur": "Mot de passe incorrect"}), 403
        s = db()
        if s.scalar(select(Compte).where(Compte.email == nouvel, Compte.id != g.compte.id)):
            return jsonify({"erreur": "Cette adresse est déjà utilisée"}), 409
        g.compte.email = nouvel
        s.commit()
        return jsonify(g.compte.to_dict())

    @app.get("/api/compte")
    @sec.auth_required
    def voir_compte():
        return jsonify(g.compte.to_dict())

    @app.post("/api/abonnement/souscrire")
    @sec.auth_required
    def souscrire():
        """Démarre un abonnement Agence (Stripe Checkout récurrent)."""
        data = request.get_json(force=True, silent=True) or {}
        periode = data.get("periode", "mois")
        if not config.STRIPE_SECRET_KEY:
            return jsonify({"erreur": "Abonnement indisponible (paiement non configuré)"}), 503
        price = config.STRIPE_PRICE_AN if periode == "an" else config.STRIPE_PRICE_MOIS
        if not price:
            return jsonify({"erreur": "Tarif d'abonnement non configuré"}), 503
        try:
            init = payments.StripeProvider().creer_abonnement(
                price, g.compte.id, f"{config.PUBLIC_BASE_URL}/compte")
        except Exception as e:
            app.logger.exception("Echec création abonnement")
            return jsonify({"erreur": f"Abonnement impossible : {e}"}), 502
        return jsonify({"url_paiement": init["url"]})

    @app.delete("/api/compte")
    @sec.auth_required
    def supprimer_compte():
        """Supprime définitivement le compte et toutes ses données (droit à l'effacement)."""
        data = request.get_json(force=True, silent=True) or {}
        mdp = data.get("mot_de_passe") or ""
        if not sec.verifier_mot_de_passe(mdp, g.compte.mot_de_passe_hash):
            return jsonify({"erreur": "Mot de passe incorrect"}), 403
        s = db()
        evs = s.scalars(select(Evenement).where(Evenement.compte_id == g.compte.id)).all()
        # Nettoie les fichiers stockés (invitations, photos, galerie) de chaque événement.
        for ev in evs:
            try:
                storage.get_storage().delete_prefix(f"{ev.id}/")
            except Exception:
                app.logger.exception("Echec nettoyage stockage à la suppression du compte")
        s.delete(g.compte)  # cascade ORM -> événements -> invités/tables/paiements/contributions
        s.commit()
        return jsonify({"ok": True})

    # ---------------------------------------------------------------
    # Evenements (rattaches au compte connecte)
    # ---------------------------------------------------------------
    @app.get("/api/evenements")
    @sec.auth_required
    def lister_evenements():
        s = db()
        evs = s.scalars(select(Evenement).where(Evenement.compte_id == g.compte.id)).all()
        return jsonify([e.to_dict() for e in evs])

    @app.post("/api/evenements")
    @sec.auth_required
    def creer_evenement():
        data = request.get_json(force=True, silent=True) or {}
        type_ev = data.get("type", "mariage")
        dsg = types_evenement.design(type_ev)
        ev = Evenement(
            compte_id=g.compte.id,
            type=type_ev,
            titre=data.get("titre", ""),
            sous_titre=data.get("sous_titre", ""),
            nom_marie=data.get("nom_marie", ""),
            nom_mariee=data.get("nom_mariee", ""),
            date_ceremonie=data.get("date_ceremonie", ""),
            heure_ceremonie=data.get("heure_ceremonie", ""),
            lieu_ceremonie=data.get("lieu_ceremonie", ""),
            heure_reception=data.get("heure_reception", ""),
            lieu_reception=data.get("lieu_reception", ""),
            theme_id=data.get("theme_id") or dsg["theme"],
            langue=(data.get("langue") or "fr"),
            # Le navigateur connaît le fuseau de l'organisateur : on le prend
            # plutôt que de le deviner. Refusé s'il n'est pas un nom IANA
            # valide — mieux vaut vide qu'approximatif (fuseaux.py).
            fuseau=fuseaux.normaliser(data.get("fuseau")),
            couleur_primaire=data.get("couleur_primaire") or dsg["primaire"],
            couleur_secondaire=data.get("couleur_secondaire") or dsg["secondaire"],
            # Le vrai correctif de l'hygiène de porte : on ne donne JAMAIS la
            # valeur d'usine. Plutôt que d'espérer que l'organisateur remplace
            # `0000`, il reçoit d'emblée un code tiré au sort (pin_porte.py).
            pin_orga=(data.get("pin_orga") or pin_porte.generer()),
            devise=(data.get("devise") or config.DEVISE).upper(),
            cle_hmac=config.cle_hmac_nouvelle(),  # cle UNIQUE par evenement
            plan="gratuit",
            quota_invites=config.TARIFS["gratuit"]["quota_invites"],
        )
        s = db()
        s.add(ev)
        s.commit()
        # Le cadeau des mariés se pose sur le PREMIER événement du filleul.
        import dons
        dons.appliquer(s, g.compte, ev)
        return jsonify(ev.to_dict(avec_secrets=True)), 201

    @app.get("/api/evenements/<evenement_id>")
    @sec.tenant_required
    def voir_evenement(evenement_id):
        return jsonify(g.evenement.to_dict(avec_secrets=True))

    @app.patch("/api/evenements/<evenement_id>")
    @sec.tenant_required
    def modifier_evenement(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        # Code de porte : on refuse les codes triviaux AVANT l'événement, avec
        # un message qui explique pourquoi (un refus incompris se contourne).
        # Jamais de blocage le jour J — voir pin_porte.py.
        if "fuseau" in data:
            data["fuseau"] = fuseaux.normaliser(data["fuseau"])
        if "pin_orga" in data:
            ok, message = pin_porte.valider(data["pin_orga"])
            if not ok:
                return jsonify({"erreur": message}), 400
        for champ in ("type", "titre", "sous_titre",
                     "nom_marie", "nom_mariee", "date_ceremonie", "heure_ceremonie",
                     "lieu_ceremonie", "heure_reception", "lieu_reception", "theme_id", "police",
                     "langue", "fuseau",
                     "couleur_primaire", "couleur_secondaire", "devise",
                     "texte_intro", "texte_familles", "message_verso",
                     "photo_offset", "photo_zoom", "pin_orga",
                     "cagnotte_active", "cagnotte_titre", "cagnotte_message",
                     "cagnotte_objectif", "cagnotte_frais_donateur",
                     "galerie_active", "conservation_etendue"):
            if champ in data:
                setattr(g.evenement, champ, data[champ])
        # Gabarit personnel (placement QR/nom) : stocké en JSON.
        #
        # L'ENTRÉE EST FERMÉE (2026-08-11, ADR-004 §11.1 étape 2). Le mode
        # « mon visuel » est supprimé par décision produit : il court-circuite
        # la bibliothèque, il laisse sortir des cartes dont nous ne répondons
        # pas, et il dédouble la surface de test du QR — deux moteurs, deux
        # jeux d'invariants pour ce qui ouvre la porte.
        #
        # Fermer l'entrée et supprimer le code sont DEUX GESTES DISTINCTS.
        # Celui-ci est réversible et ne touche aucune donnée : on ne peut plus
        # ACTIVER le mode, et quiconque l'a déjà activé continue exactement
        # comme avant — il peut même régler le placement de son QR. Retirer le
        # code avant que le studio ne le remplace laisserait un organisateur
        # sans carte du tout.
        if "gabarit_config" in data:
            avant = _charger_json_sur(g.evenement.gabarit_config)
            voulu = data["gabarit_config"] or {}
            if voulu.get("actif") and not avant.get("actif"):
                return jsonify({"erreur": (
                    "Le mode « mon visuel » n'est plus proposé. Composez votre "
                    "carte dans le studio — il donne un fichier qu'un imprimeur "
                    "accepte sans en redemander un autre.")}), 409
            g.evenement.gabarit_config = json.dumps(voulu, ensure_ascii=False)
        # Questions RSVP personnalisées : on normalise et on stocke en JSON.
        if "questions_rsvp" in data:
            g.evenement.questions_rsvp = json.dumps(
                _normaliser_questions(data["questions_rsvp"]), ensure_ascii=False)
        db().commit()
        return jsonify(g.evenement.to_dict(avec_secrets=True))

    @app.delete("/api/evenements/<evenement_id>")
    @sec.tenant_required
    def supprimer_evenement(evenement_id):
        s = db()
        s.delete(g.evenement)
        s.commit()
        # Nettoie aussi les fichiers stockés (invitations, photo).
        try:
            storage.get_storage().delete_prefix(f"{evenement_id}/")
        except Exception:
            app.logger.warning("Nettoyage stockage incomplet pour %s", evenement_id)
        return jsonify({"supprime": True})

    # ---------------------------------------------------------------
    # Invites
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/invites")
    @sec.tenant_required
    def lister_invites(evenement_id):
        s = db()
        invs = s.scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        return jsonify([i.to_dict() for i in invs])

    @app.post("/api/evenements/<evenement_id>/invites")
    @sec.tenant_required
    def ajouter_invite(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        nb = s.scalar(select(func.count()).select_from(Invite)
                      .where(Invite.evenement_id == evenement_id)) or 0
        # L'abonnement Agence débloque les invités illimités sur tous les événements.
        if not g.compte.abonnement_actif and nb >= g.evenement.quota_invites:
            return jsonify({"erreur": "Quota d'invites atteint pour ce plan"}), 402
        code = (data.get("code") or "").strip() or _code_auto(s, evenement_id)
        try:
            acc_max = max(0, int(data.get("accompagnants_max", 0) or 0))
        except (TypeError, ValueError):
            acc_max = 0
        inv = Invite(
            evenement_id=evenement_id,
            code=code,
            nom=data.get("nom", ""),
            prenom=data.get("prenom", ""),
            cote=data.get("cote", ""),
            telephone=data.get("telephone", ""),
            accompagnants=json.dumps(data.get("accompagnants", []), ensure_ascii=False),
            accompagnants_max=acc_max,
        )
        s.add(inv)
        s.commit()
        return jsonify(inv.to_dict()), 201

    @app.delete("/api/evenements/<evenement_id>/invites/<invite_id>")
    @sec.tenant_required
    def supprimer_invite(evenement_id, invite_id):
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.id == invite_id, Invite.evenement_id == evenement_id))
        if not inv:
            return jsonify({"erreur": "Invité introuvable"}), 404
        code = inv.code
        s.delete(inv)
        s.commit()
        # Supprime aussi les images générées de cet invité.
        try:
            storage.get_storage().delete_prefix(f"{evenement_id}/{code}/")
        except Exception:
            pass
        return jsonify({"supprime": True})

    # ---------------------------------------------------------------
    # Photo de l'evenement
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/photo")
    @sec.tenant_required
    def televerser_photo(evenement_id):
        import os
        fichier = request.files.get("photo")
        if not fichier:
            return jsonify({"erreur": "Aucune photo reçue"}), 400
        try:
            img = Image.open(fichier.stream).convert("RGB")
        except Exception:
            return jsonify({"erreur": "Cette image n'a pas pu être lue. Formats acceptés : JPG ou PNG."}), 400
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        storage.get_storage().save(f"{evenement_id}/photo.jpg", buf.getvalue(), "image/jpeg")
        return jsonify({"televersee": True})

    @app.get("/api/evenements/<evenement_id>/photo")
    @sec.tenant_required
    def voir_photo(evenement_id):
        data = storage.get_storage().read(f"{evenement_id}/photo.jpg")
        if data is None:
            return jsonify({"erreur": "Aucune photo"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/jpeg")

    # ---------------------------------------------------------------
    # Gabarit personnel : l'organisateur importe son propre visuel
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/gabarit/<face>")
    @sec.tenant_required
    def televerser_gabarit(evenement_id, face):
        if face not in ("recto", "verso"):
            return jsonify({"erreur": "Face invalide"}), 400
        # Entrée fermée (§11.1 étape 2). Déposer un visuel est le premier pas
        # vers l'activation : le fermer aussi, sinon la porte reste entrouverte.
        # Ceux qui ont DÉJÀ le mode actif continuent de remplacer leur visuel —
        # on ne casse pas une carte en cours de préparation.
        if not _charger_json_sur(g.evenement.gabarit_config).get("actif"):
            return jsonify({"erreur": (
                "Le mode « mon visuel » n'est plus proposé. Composez votre "
                "carte dans le studio.")}), 409
        fichier = request.files.get("image")
        if not fichier:
            return jsonify({"erreur": "Aucune image reçue"}), 400
        try:
            img = Image.open(fichier.stream).convert("RGB")
        except Exception:
            return jsonify({"erreur": "Fichier image invalide (formats acceptés : JPG, PNG)"}), 400
        # Borne la taille pour rester raisonnable.
        img.thumbnail((2000, 2000))
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        storage.get_storage().save(f"{evenement_id}/gabarit/{face}.png", buf.getvalue(), "image/png")
        return jsonify({"ok": True, "largeur": img.width, "hauteur": img.height})

    @app.get("/api/evenements/<evenement_id>/gabarit/<face>")
    @sec.tenant_required
    def voir_gabarit(evenement_id, face):
        if face not in ("recto", "verso"):
            return jsonify({"erreur": "Face invalide"}), 400
        data = storage.get_storage().read(f"{evenement_id}/gabarit/{face}.png")
        if data is None:
            return jsonify({"erreur": "Aucun gabarit"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/png")

    # ---------------------------------------------------------------
    # Studio de cartes (ADR-004)
    #
    # La frontiere du studio. Tout ce qui suit obeit a trois regles :
    #
    #   1. RIEN n'est enregistre qui ne soit passe par carte_document.valider.
    #      Le document arrive d'un navigateur. Le bloc d'acces porte le QR qui
    #      ouvre la porte : la garantie vit ici, pas dans l'interface.
    #   2. Un AVERTISSEMENT n'est pas un refus. Ce qui casse la porte est
    #      refuse (registre A) ; ce qui abime l'impression est signale et
    #      l'organisateur tranche (registre B). C'est sa carte.
    #   3. AUCUNE generation de masse. Un appel = un rendu. Trois cents rendus
    #      Node ne tiennent pas dans une requete HTTP -- ADR-004 §12, la file
    #      d'attente et le worker sont un prealable, pas une optimisation.
    #
    # L'interrupteur STUDIO_ACTIF ferme l'ensemble tant que le service de
    # rendu n'a pas fait ses preuves en production.
    # ---------------------------------------------------------------
    def _studio_ouvert():
        """503 tant que le studio est eteint. Les routes le disent en clair :
        un 404 laisserait croire a un bug de l'interface."""
        if not studio.actif():
            return jsonify({
                "erreur": "Le studio de cartes n'est pas encore ouvert.",
                "studio_actif": False,
            }), 503
        return None

    @app.get("/api/studio/palette")
    @sec.auth_required
    def studio_palette():
        """Polices, ornements, marqueurs, planchers, formats et limites.

        Sous authentification bien qu'aucune donnee ne soit personnelle : la
        reponse est calculee (mesure de polices) et sert d'outil d'edition, pas
        de vitrine.
        """
        ferme = _studio_ouvert()
        return ferme or jsonify(studio.palette())

    @app.get("/api/studio/modeles")
    @sec.auth_required
    def studio_modeles():
        """Le catalogue. `type` ordonne, il n'interdit pas ; le format retire.

        Le format est un filtre REEL et non cosmetique : le plancher du QR ne
        retrecit pas avec la carte, si bien qu'un habillage a cadre etroit
        cesse d'etre disponible en petit format. Mieux vaut ne pas le proposer
        que le retirer apres coup.
        """
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        format_mm = None
        largeur, hauteur = request.args.get("largeur_mm"), request.args.get("hauteur_mm")
        if largeur or hauteur:
            try:
                format_mm = (float(largeur), float(hauteur))
            except (TypeError, ValueError):
                return jsonify({"erreur": "largeur_mm et hauteur_mm doivent etre des nombres"}), 400
            if not all(cd.FORMAT_MM_MIN <= v <= cd.FORMAT_MM_MAX for v in format_mm):
                return jsonify({"erreur": (
                    f"Format hors bornes ({cd.FORMAT_MM_MIN:g} a "
                    f"{cd.FORMAT_MM_MAX:g} mm de cote).")}), 400
        modeles_ = studio.catalogue(request.args.get("type") or None, format_mm)
        return jsonify({"modeles": modeles_, "total": len(modeles_)})

    @app.get("/api/evenements/<evenement_id>/carte")
    @sec.tenant_required
    def studio_lire_carte(evenement_id):
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        etat = studio.etat(g.evenement)
        if etat is None:
            return jsonify({"erreur": "Aucune carte composee"}), 404
        return jsonify(etat)

    @app.put("/api/evenements/<evenement_id>/carte")
    @sec.tenant_required
    def studio_enregistrer_carte(evenement_id):
        """Enregistre le document. `maj_le` est la garde de concurrence.

        Le client renvoie le `maj_le` qu'il a recu en chargeant. Perime -> 409,
        et il recharge. Sans cette garde, deux onglets ouverts sur le meme
        studio se marchent dessus en silence : le second enregistrement gagne,
        le premier disparait, et personne ne l'apprend.
        """
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        corps = request.get_json(silent=True) or {}
        document = corps.get("document")
        if document is None:
            return jsonify({"erreur": "Champ « document » manquant"}), 400
        try:
            etat = studio.enregistrer(db(), g.evenement, document,
                                      maj_le_attendu=corps.get("maj_le"))
        except studio.Conflit as e:
            return jsonify({"erreur": str(e), "conflit": True}), 409
        except studio.Refus as e:
            return jsonify({"erreur": str(e)}), 400
        return jsonify(etat)

    @app.post("/api/evenements/<evenement_id>/carte/depuis-modele")
    @sec.tenant_required
    def studio_depuis_modele(evenement_id):
        """Part d'un modele du catalogue. REMPLACE la carte en cours.

        Geste destructeur : il exige `remplacer: true` quand une carte existe
        deja. La charte veut qu'une action destructrice previenne avant ou se
        defasse apres ; celle-ci ne se defait pas, elle previent donc.
        """
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        corps = request.get_json(silent=True) or {}
        if g.evenement.carte_doc and not corps.get("remplacer"):
            return jsonify({
                "erreur": ("Une carte existe deja pour cet evenement. Partir "
                           "d'un modele l'effacera : renvoyez « remplacer: true » "
                           "pour confirmer."),
                "confirmation_requise": True,
            }), 409
        format_mm = None
        if corps.get("largeur_mm") or corps.get("hauteur_mm"):
            try:
                format_mm = (float(corps["largeur_mm"]), float(corps["hauteur_mm"]))
            except (KeyError, TypeError, ValueError):
                return jsonify({"erreur": "largeur_mm et hauteur_mm doivent etre fournis ensemble"}), 400
        try:
            etat = studio.depuis_modele(db(), g.evenement, corps.get("modele"),
                                        format_mm=format_mm)
        except studio.Refus as e:
            return jsonify({"erreur": str(e)}), 400
        return jsonify(etat)

    @app.post("/api/evenements/<evenement_id>/carte/format")
    @sec.tenant_required
    def studio_changer_format(evenement_id):
        """Transpose la carte vers un autre format, ou refuse en l'expliquant.

        `adapter_format` revalide : une carte paysage ne devient pas une carte
        portrait en changeant deux nombres, elle devient une autre carte.
        """
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        corps = request.get_json(silent=True) or {}
        try:
            largeur, hauteur = float(corps["largeur_mm"]), float(corps["hauteur_mm"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"erreur": "largeur_mm et hauteur_mm sont obligatoires"}), 400
        try:
            etat = studio.changer_format(db(), g.evenement, largeur, hauteur)
        except studio.Refus as e:
            return jsonify({"erreur": str(e)}), 400
        return jsonify(etat)

    @app.delete("/api/evenements/<evenement_id>/carte")
    @sec.tenant_required
    def studio_supprimer_carte(evenement_id):
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        if request.args.get("confirmer") != "1":
            return jsonify({
                "erreur": "Suppression definitive : rappelez avec ?confirmer=1.",
                "confirmation_requise": True,
            }), 409
        return jsonify({"supprimee": studio.supprimer(db(), g.evenement)})

    @app.post("/api/evenements/<evenement_id>/carte/apercu")
    @limiter.limit(config.RATE_LIMIT_APERCU)
    @sec.tenant_required
    def studio_apercu(evenement_id):
        """Rend UNE carte et la renvoie en PNG.

        Sans `code`, on rend le SPECIMEN -- un nom compose long, pas « Jean
        Dupont ». L'organisateur doit voir le cas difficile pendant qu'il
        compose, pas le decouvrir sur trois cents cartes imprimees.

        L'en-tete `X-Ajustements` porte ce que l'ajustement du texte a du
        faire : retrecir, replier, ou COUPER. Le troisieme perd de
        l'information et ne se voit dans aucun code de retour 200 -- « Awa
        Ouedraogo » sorti « Awa… », patronyme disparu, tous les controles au
        vert. Un apercu qui se tait sur ce point est un apercu qui ment.
        """
        ferme = _studio_ouvert()
        if ferme:
            return ferme
        corps = request.get_json(silent=True) or {}
        face = corps.get("face")
        if face is not None and face not in ("recto", "verso"):
            return jsonify({"erreur": "Face invalide"}), 400

        invite = None
        code = (corps.get("code") or "").strip()
        if code:
            inv = db().scalar(select(Invite).where(
                Invite.evenement_id == evenement_id, Invite.code == code))
            if not inv:
                return jsonify({"erreur": "Invite introuvable"}), 404
            invite = inv.to_dict()

        rapport = []
        try:
            faces = studio.apercu(g.evenement, invite=invite, face=face,
                                  ppp=corps.get("ppp", studio.PPP_APERCU),
                                  rapport=rapport)
        except studio.Refus as e:
            return jsonify({"erreur": str(e)}), 400
        except carte_rendu.RenduImpossible as e:
            # Le detail part aux journaux, pas a l'organisateur : il contient
            # des chemins de stockage et l'adresse interne du service.
            logging.getLogger(__name__).warning("apercu studio impossible : %s", e)
            return jsonify({"erreur": (
                "L'apercu n'a pas pu etre produit. Le service de rendu ne "
                "repond pas ou la carte contient une image illisible.")}), 503

        nom = face or ("recto" if "recto" in faces else next(iter(faces)))
        reponse = send_file(_io.BytesIO(faces[nom]), mimetype="image/png")
        entete = studio.entete_rapport(rapport)
        if entete:
            reponse.headers["X-Ajustements"] = entete
            reponse.headers["Access-Control-Expose-Headers"] = "X-Ajustements"
        return reponse

    # ---------------------------------------------------------------
    # Import de liste d'invites (Excel / CSV / PDF) avec confirmation
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/invites/importer")
    @sec.tenant_required
    def importer_apercu(evenement_id):
        """Etape 1 : analyse le fichier et renvoie un APERCU. N'enregistre rien."""
        import imports
        fichier = request.files.get("fichier")
        if not fichier:
            return jsonify({"erreur": "Aucun fichier reçu"}), 400
        try:
            invites = imports.parser_fichier(fichier.filename, fichier.read())
        except ValueError as e:
            return jsonify({"erreur": str(e)}), 400
        except Exception:
            return jsonify({"erreur": "Impossible de lire ce fichier"}), 400
        return jsonify(imports.valider(invites))

    @app.post("/api/evenements/<evenement_id>/invites/importer/confirmer")
    @sec.tenant_required
    def importer_confirmer(evenement_id):
        """Etape 2 : enregistre les invites valides confirmes par l'organisateur."""
        data = request.get_json(force=True, silent=True) or {}
        liste = data.get("invites") or []
        s = db()
        deja = s.scalar(select(func.count()).select_from(Invite)
                        .where(Invite.evenement_id == evenement_id)) or 0
        quota = float("inf") if g.compte.abonnement_actif else g.evenement.quota_invites
        ajoutes, ignores_quota = 0, 0
        for inv in liste:
            if deja + ajoutes >= quota:
                ignores_quota += 1
                continue
            if not (inv.get("nom") or inv.get("prenom")):
                continue
            s.add(Invite(
                evenement_id=evenement_id,
                code=(inv.get("code") or "").strip() or _code_auto(s, evenement_id),
                nom=inv.get("nom", ""), prenom=inv.get("prenom", ""),
                cote=inv.get("cote", ""), telephone=inv.get("telephone", ""),
                accompagnants=json.dumps(inv.get("accompagnants", []), ensure_ascii=False),
            ))
            ajoutes += 1
        s.commit()
        return jsonify({"ajoutes": ajoutes, "ignores_quota": ignores_quota})

    # ---------------------------------------------------------------
    # Carnet de reprise : repartir d'un événement précédent du même compte
    # (« Ceux qui sont venus »). Troisième source d'import, à côté d'Excel
    # et du PDF — même écran de confirmation, même geste. Voir carnet.py.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/carnet/sources")
    @sec.tenant_required
    def carnet_sources(evenement_id):
        """Les autres événements du compte dans lesquels il reste des invités.

        Lecture pure, intra-purge : on ne voit que ce qui est déjà en base,
        sous le même responsable de traitement. Rien de nouveau n'est stocké.
        """
        import carnet
        return jsonify(carnet.sources_reprise(db(), g.compte.id, exclure_id=evenement_id))

    @app.post("/api/evenements/<evenement_id>/carnet/<source_id>/apercu")
    @sec.tenant_required
    def carnet_apercu(evenement_id, source_id):
        """Aperçu d'une reprise. N'enregistre rien (comme l'import fichier).

        La sortie a exactement la forme de `imports.valider()` : l'écran
        d'aperçu-avant-confirmation existant l'affiche sans modification, et
        c'est `/invites/importer/confirmer` qui enregistre ensuite.
        """
        import carnet
        import imports
        s = db()
        source = s.get(Evenement, source_id)
        # Isolation multi-tenant : on ne reprend que dans SES propres
        # événements. Même réponse pour « inexistant » et « pas à moi ».
        if not source or source.compte_id != g.compte.id or source.id == evenement_id:
            return jsonify({"erreur": "Événement introuvable"}), 404
        data = request.get_json(force=True, silent=True) or {}
        filtre = data.get("filtre") or "venus"
        rapport = imports.valider(carnet.invites_reprises(s, source_id, filtre))
        # Le compliment qu'on fait à quelqu'un sur sa propre vie : « 142 sont
        # venues ». Ce n'est pas une statistique, c'est ce qui donne son sens
        # à l'écran — donc il voyage avec l'aperçu.
        rapport["source"] = {"id": source.id, "titre": carnet._titre(source),
                             "date": source.date_ceremonie or "",
                             **carnet._stats_source(s, source_id)}
        rapport["filtre"] = filtre
        return jsonify(rapport)
    # Aux couleurs des tiens (aso-ebi) : identité visuelle par groupe.
    # Voir cotes.py. Aucune donnée personnelle nouvelle.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/cotes")
    @sec.tenant_required
    def lister_cotes(evenement_id):
        """Les groupes existants + leur parure + la jauge de chacun.

        `groupes_detectes` vient de la base : on ne demande pas à
        l'organisateur de ressaisir des côtés qu'il a déjà tapés à l'import.
        """
        import cotes
        s = db()
        existants = sorted({(i.cote or "").strip()
                            for i in s.scalars(select(Invite).where(
                                Invite.evenement_id == evenement_id)).all()
                            if (i.cote or "").strip()})
        return jsonify({"groupes_detectes": existants,
                        "config": cotes.charger(g.evenement),
                        "jauges": cotes.jauges(s, g.evenement)})

    @app.put("/api/evenements/<evenement_id>/cotes")
    @sec.tenant_required
    def enregistrer_cotes(evenement_id):
        import cotes
        data = request.get_json(force=True, silent=True) or {}
        cotes.enregistrer(g.evenement, data.get("config"))
        s = db()
        s.commit()
        return jsonify({"config": cotes.charger(g.evenement),
                        "jauges": cotes.jauges(s, g.evenement)})

    @app.post("/api/evenements/<evenement_id>/cotes/<cote>/pagne")
    @sec.tenant_required
    def televerser_pagne(evenement_id, cote):
        """Photo du tissu d'un groupe. Même pipeline Pillow que le gabarit.

        Ré-encodage systématique : on ne stocke jamais le fichier tel quel
        (métadonnées EXIF, formats exotiques, charges utiles déguisées).
        """
        import cotes
        fichier = request.files.get("image")
        if not fichier:
            return jsonify({"erreur": "Aucune image reçue"}), 400
        try:
            img = Image.open(fichier.stream)
            img = img.convert("RGB")
            img.thumbnail((900, 900))
        except Exception:
            return jsonify({"erreur": "Image illisible"}), 400
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        nom = f"pagne_{abs(hash(cote)) % 10**8}.jpg"
        storage.get_storage().write(f"{evenement_id}/pagnes/{nom}", buf.getvalue())

        # NB : surtout pas `config` comme nom local — c'est le module importé
        # en haut du fichier, et l'ombrer ici serait un piège pour la suite.
        parures = cotes.charger(g.evenement)
        parures.setdefault(cote, {})["pagne"] = nom
        cotes.enregistrer(g.evenement, parures)
        db().commit()
        return jsonify({"pagne": nom})

    @app.get("/api/evenements/<evenement_id>/pagne/<nom>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def voir_pagne(evenement_id, nom):
        """Image du tissu — publique : l'invité doit la voir sur sa carte."""
        donnees = storage.get_storage().read(f"{evenement_id}/pagnes/{nom}")
        if not donnees:
            return jsonify({"erreur": "Introuvable"}), 404
        return send_file(_io.BytesIO(donnees), mimetype="image/jpeg")

    # ---------------------------------------------------------------
    # « À ton tour » : le cadeau des mariés. Voir dons.py.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/dons")
    @sec.tenant_required
    def lister_dons(evenement_id):
        """Les cadeaux offerts et ce qu'ils ont semé.

        On dit qu'un cadeau a été accepté, jamais PAR QUI : les mariés ont
        offert, ils n'ont pas acheté un carnet d'adresses.
        """
        import dons
        s = db()
        return jsonify({"dons": dons.lister(s, evenement_id),
                        "restants": dons.restants(s, evenement_id),
                        "max": dons.DONS_MAX})

    @app.post("/api/evenements/<evenement_id>/dons")
    @sec.tenant_required
    def creer_don(evenement_id):
        import dons
        data = request.get_json(force=True, silent=True) or {}
        don, erreur = dons.creer(db(), evenement_id, data.get("pour"))
        if erreur:
            return jsonify({"erreur": erreur}), 409
        return jsonify({"id": don.id, "pour": don.pour,
                        "lien": dons.lien(don)}), 201

    @app.get("/api/don/<jeton>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def voir_don(jeton):
        """Ce que voit le filleul avant même d'avoir un compte.

        Public par nécessité. On ne montre que les noms des mariés et le
        prénom visé : un don n'ouvre pas une fenêtre sur la vie des autres.
        """
        import dons
        infos, erreur = dons.presenter(db(), jeton)
        if erreur:
            return jsonify({"erreur": erreur}), 404
        return jsonify(infos)
    # ---------------------------------------------------------------
    # Le carton d'honneur : le seul carton imprimé qui OUVRE une porte.
    # Voir carton_honneur.py. Inerte tant que la marge n'est pas chiffrée.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/cartons")
    @sec.tenant_required
    def carton_etat(evenement_id):
        """État de la vente + invités éligibles + commandes passées.

        `raison` accompagne toujours un bouton éteint : « indisponible »,
        « date_manquante », « trop_tard ». Un bouton grisé sans explication
        est une insulte polie.
        """
        import carton_honneur
        s = db()
        etat = carton_honneur.etat(s, g.evenement)
        commandes = s.scalars(select(CommandeCarton).where(
            CommandeCarton.evenement_id == evenement_id)
            .order_by(CommandeCarton.cree_le)).all()
        return jsonify({**etat,
                        "invites": carton_honneur.invites_eligibles(s, evenement_id),
                        "commandes": [c.to_dict() for c in commandes]})

    @app.post("/api/evenements/<evenement_id>/cartons")
    @sec.tenant_required
    def carton_commander(evenement_id):
        """Prépare la commande. N'encaisse rien : le paiement est une étape à part.

        Trois refus possibles, tous explicites — on ne prend jamais l'argent
        de quelqu'un qu'on ne pourra pas servir (esprit PAY-02 / EXCELLENCE §4).
        """
        import carton_honneur
        s = db()
        etat = carton_honneur.etat(s, g.evenement)
        if not etat["ouvert"]:
            return jsonify({"erreur": "commande_fermee", "raison": etat["raison"],
                            "date_pivot": etat.get("date_pivot")}), 409

        data = request.get_json(force=True, silent=True) or {}
        codes, erreur = carton_honneur.valider_selection(
            s, evenement_id, data.get("codes"))
        if erreur:
            return jsonify({"erreur": erreur}), 400
        adresse, erreur = carton_honneur.adresse_depuis(data.get("adresse") or {})
        if erreur:
            return jsonify({"erreur": erreur}), 400

        total = carton_honneur.montant(codes, g.evenement.devise)
        if total <= 0:
            # Ceinture et bretelles : jamais de commande à zéro, même si un
            # réglage a été mal renseigné.
            return jsonify({"erreur": "commande_fermee", "raison": "prix_absent"}), 409

        commande = CommandeCarton(
            evenement_id=evenement_id,
            codes=json.dumps(codes, ensure_ascii=False),
            montant=total, devise=g.evenement.devise, **adresse)
        s.add(commande)
        s.commit()
        return jsonify(commande.to_dict()), 201

    # ---------------------------------------------------------------
    # Livraison professionnelle : « on ne livre pas à une personne, on livre
    # à une salle ». Voir livraison_pro.py. Éteinte par défaut.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/livraisons")
    @sec.tenant_required
    def lister_livraisons(evenement_id):
        import livraison_pro
        s = db()
        return jsonify({
            "ouvert": livraison_pro.disponible(),
            "livraisons": livraison_pro.lister(s, evenement_id),
            "plafond": livraison_pro.MAX_PHOTOS,
            # Le nombre d'invités VENUS : c'est le chiffre qui donne son sens
            # au geste (« vous livrez à 142 personnes »), et la seule chose
            # qu'aucun Pixieset ne peut afficher.
            "venus": len(livraison_pro.diffusion(s, evenement_id)),
        })

    @app.post("/api/evenements/<evenement_id>/livraisons")
    @sec.tenant_required
    def creer_livraison(evenement_id):
        import livraison_pro
        if not livraison_pro.disponible():
            return jsonify({"erreur": "Fonction non disponible"}), 404
        data = request.get_json(force=True, silent=True) or {}
        nom = str(data.get("nom") or "").strip()
        if not nom:
            return jsonify({"erreur": "Indiquez le nom du professionnel : "
                                      "c'est lui qui sera crédité."}), 400
        livraison = livraison_pro.creer(db(), evenement_id, nom)
        return jsonify({"id": livraison.id, "nom": livraison.nom,
                        "lien": livraison_pro.lien(livraison)}), 201

    @app.post("/api/evenements/<evenement_id>/livraisons/<livraison_id>/fermer")
    @sec.tenant_required
    def fermer_livraison(evenement_id, livraison_id):
        """Ferme le lien. Les photos déjà déposées RESTENT, avec leur crédit."""
        import livraison_pro
        s = db()
        livraison = s.get(LivraisonPro, livraison_id)
        if not livraison or livraison.evenement_id != evenement_id:
            return jsonify({"erreur": "Livraison introuvable"}), 404
        livraison_pro.reprendre(s, livraison)
        return jsonify({"ok": True})

    @app.get("/api/evenements/<evenement_id>/diffusion")
    @sec.tenant_required
    def livraison_diffusion(evenement_id):
        """La liste prête à partir : les invités VENUS et leur lien signé.

        Pas d'envoi automatique — `Invite` n'a pas d'e-mail, et on n'en
        collecte pas des centaines pour un confort d'expédition. C'est le même
        geste que l'envoi groupé des invitations, que l'organisateur connaît.
        """
        import livraison_pro
        return jsonify(livraison_pro.diffusion(db(), evenement_id))

    @app.get("/api/livraison/<jeton>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def voir_livraison(jeton):
        """Ce que voit le professionnel. Public : il n'a pas de compte.

        On ne lui montre ni la liste d'invités, ni les réponses, ni quoi que
        ce soit de la vie des gens — seulement de quoi savoir qu'il est au bon
        endroit, et combien de personnes verront son travail.
        """
        import livraison_pro
        s = db()
        livraison, erreur = livraison_pro.lire(s, jeton)
        if erreur:
            return jsonify({"erreur": erreur}), 404
        ev = s.get(Evenement, livraison.evenement_id)
        if not ev:
            return jsonify({"erreur": "Événement introuvable"}), 404
        return jsonify({
            "nom": livraison.nom,
            "evenement": types_evenement.titre_evenement(ev.to_dict()),
            "date": ev.date_ceremonie,
            "deposees": int(livraison.photos_deposees or 0),
            "restantes": livraison_pro.place_restante(livraison),
            "venus": len(livraison_pro.diffusion(s, livraison.evenement_id)),
        })

    @app.post("/api/livraison/<jeton>/photo")
    @limiter.limit(config.RATE_LIMIT_UPLOAD)
    def deposer_livraison(jeton):
        """Le dépôt professionnel — couloir SÉPARÉ de celui des invités.

        On ne relève pas `GALERIE_MAX_PHOTOS` : ce plafond protège tous les
        endpoints publics (SEC-04). Le pro a son propre couloir, borné par
        `LIVRAISON_MAX_PHOTOS` et compté sur sa propre ligne — pour que le
        coût marginal reste lisible.

        On ne stocke pas non plus le fichier brut : `COTE_MAX_PX` borne la
        taille. Assez bon pour un livre 21×21, sans faire de nous un service
        d'archivage dont l'egress R2 se paierait en silence.
        """
        import uuid as _uuid
        import livraison_pro
        from models import Media
        s = db()
        livraison, erreur = livraison_pro.lire(s, jeton)
        if erreur:
            return jsonify({"erreur": erreur}), 403
        if livraison_pro.place_restante(livraison) <= 0:
            return jsonify({"erreur": "Vous avez atteint le nombre maximum de "
                                      "photos pour cette livraison."}), 429

        evt = s.get(Evenement, livraison.evenement_id)
        if not evt or (evt.galerie_active is not None and not evt.galerie_active):
            return jsonify({"erreur": "La galerie de cet événement est fermée."}), 403

        fichier = request.files.get("photo")
        if not fichier:
            return jsonify({"erreur": "Aucune photo reçue"}), 400
        try:
            img = Image.open(fichier.stream).convert("RGB")
        except Exception:
            return jsonify({"erreur": "Cette image n'a pas pu être lue. "
                                      "Formats acceptés : JPG ou PNG."}), 400
        img.thumbnail((livraison_pro.COTE_MAX_PX, livraison_pro.COTE_MAX_PX))
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=livraison_pro.QUALITE_JPEG)
        nom_fichier = f"{_uuid.uuid4().hex}.jpg"
        storage.get_storage().save(
            f"{livraison.evenement_id}/galerie/{nom_fichier}",
            buf.getvalue(), "image/jpeg")

        # Le champ du crédit attendait son occupant depuis la Phase 1.
        media = Media(evenement_id=livraison.evenement_id, nom_fichier=nom_fichier,
                      auteur_nom=livraison.nom,
                      largeur=img.width, hauteur=img.height)
        s.add(media)
        livraison_pro.enregistrer_depot(s, livraison)
        return jsonify({"ok": True,
                        "restantes": livraison_pro.place_restante(livraison)}), 201

    # ---------------------------------------------------------------
    # Design : themes, palette auto, apercu live
    # ---------------------------------------------------------------
    @app.get("/api/themes")
    @sec.auth_required
    def lister_themes():
        import invitations
        return jsonify(invitations.liste_themes())

    @app.get("/api/types")
    @sec.auth_required
    def lister_types():
        return jsonify(types_evenement.liste())

    # ---------------------------------------------------------------
    # Scanner délégué : accès par PIN, limité au pointage d'UN événement
    # (la personne à l'entrée n'a pas accès au compte organisateur).
    # ---------------------------------------------------------------
    def _jeton_scanner_recu():
        """Le jeton de scanner présenté par la requête courante.

        SEC-03 : il se transmet par en-tête X-Scanner-Token (ou corps JSON).
        Le paramètre d'URL ?token= reste accepté par rétrocompatibilité mais
        est déprécié : une URL finit dans les logs serveur/proxy et
        l'historique du navigateur.
        """
        data = request.get_json(force=True, silent=True) or {}
        return (request.headers.get("X-Scanner-Token", "")
                or data.get("token") or request.args.get("token", ""))

    def _ev_via_scanner(evenement_id):
        """Valide le jeton de scanner et renvoie l'événement, sinon None.

        Trousseau : si le jeton porte une clé, celle-ci doit être encore
        valable — c'est ce qui rend la révocation immédiate (en ligne). Un
        jeton SANS clé reste accepté : c'est le chemin du PIN historique, et
        il ne doit jamais cesser de fonctionner. Une clé qui tombe ne ferme
        pas la porte.
        """
        token = _jeton_scanner_recu()
        ev_id = sec.lire_jeton_scanner(token) if token else None
        if ev_id != evenement_id:
            return None
        cle_id, cle_version = sec.lire_cle_scanner(token)
        if cle_id:
            import trousseau
            if not trousseau.valider_porteur(db(), cle_id, cle_version):
                return None
        return db().get(Evenement, evenement_id)

    def _cle_du_scanner():
        """Identifiant de la clé qui pointe, ou "" si c'est le PIN historique."""
        cle_id, _ = sec.lire_cle_scanner(_jeton_scanner_recu())
        return cle_id or ""

    # ---------------------------------------------------------------
    # Le trousseau : confier la porte sans donner un code partagé.
    # Voir trousseau.py.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/cles")
    @sec.tenant_required
    def lister_cles(evenement_id):
        """Qui tient quelle clé, laquelle scanne en ce moment."""
        import trousseau
        return jsonify(trousseau.lister(db(), evenement_id))

    @app.post("/api/evenements/<evenement_id>/cles")
    @sec.tenant_required
    def creer_cle(evenement_id):
        """Crée une clé et renvoie le QR à tendre — affiché sur l'écran de l'organisateur."""
        import trousseau
        data = request.get_json(force=True, silent=True) or {}
        cle = trousseau.creer(db(), evenement_id, data.get("nom"))
        return jsonify({**cle.to_dict(),
                        "invitation": trousseau.invitation(
                            cle, g.evenement.date_ceremonie,
                            g.evenement.fuseau)}), 201

    @app.get("/api/evenements/<evenement_id>/cles/<cle_id>/qr.png")
    @sec.tenant_required
    def cle_qr(evenement_id, cle_id):
        """Le QR à tendre, affiché sur l'écran de l'organisateur.

        Rendu côté serveur : `qrcode` est déjà là (c'est la brique du produit),
        et le front n'a pas de générateur — zéro dépendance de plus, comme
        l'exige la charte. La route est protégée par `tenant_required` : seul
        l'organisateur peut afficher la clé qu'il s'apprête à confier.
        """
        import qrcode
        import trousseau
        s = db()
        cle = s.get(ClePorte, cle_id)
        if not cle or cle.evenement_id != evenement_id:
            return jsonify({"erreur": "Clé introuvable"}), 404
        # Le QR encode une URL, pas un jeton nu : l'agent le scanne avec
        # l'appareil photo de son téléphone, la page s'ouvre, le scanner
        # démarre — déjà nommé. Aucune application à installer, aucune
        # explication à donner à 19h15 dans un hall bondé.
        jeton = trousseau.invitation(cle, g.evenement.date_ceremonie,
                                     g.evenement.fuseau)
        url = f"{config.PUBLIC_BASE_URL}/cle/{evenement_id}?i={jeton}"
        img = qrcode.make(url, box_size=8, border=2)
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        reponse = send_file(buf, mimetype="image/png")
        # Jamais en cache : l'invitation ne vit que quelques minutes.
        reponse.headers["Cache-Control"] = "no-store"
        return reponse

    @app.post("/api/evenements/<evenement_id>/cles/<cle_id>/reprendre")
    @sec.tenant_required
    def reprendre_cle(evenement_id, cle_id):
        """« Reprendre la clé » — silencieux, personnel, sans vexer personne."""
        import trousseau
        s = db()
        cle = s.get(ClePorte, cle_id)
        if not cle or cle.evenement_id != evenement_id:
            return jsonify({"erreur": "Clé introuvable"}), 404
        trousseau.reprendre(s, cle)
        return jsonify(cle.to_dict())

    @app.post("/api/cle/<evenement_id>/reclamer")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def reclamer_cle(evenement_id):
        """L'agent scanne le QR de l'organisateur : la clé adopte son téléphone.

        Public par nécessité — l'agent n'a pas de compte, c'est tout l'intérêt.
        Ce qui protège, c'est la signature du QR, sa durée de cinq minutes, et
        la liaison à l'appareil au premier usage.
        """
        import trousseau
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        cle, erreur = trousseau.reclamer(s, data.get("invitation"),
                                         data.get("empreinte"))
        if erreur:
            return jsonify({"erreur": erreur}), 403
        if cle.evenement_id != evenement_id:
            return jsonify({"erreur": "Clé introuvable"}), 403
        ev = s.get(Evenement, evenement_id)
        total = s.scalar(select(func.count()).select_from(Invite)
                         .where(Invite.evenement_id == evenement_id)) or 0
        return jsonify({"token": trousseau.jeton_scanner(cle, ev.date_ceremonie,
                                                          ev.fuseau),
                        "nom": cle.nom,
                        "titre": types_evenement.titre_evenement(ev.to_dict()),
                        "total": total})

    @app.post("/api/scan/<evenement_id>/ouvrir")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def scan_ouvrir(evenement_id):
        """Échange le code PIN de l'événement contre un jeton de scanner."""
        data = request.get_json(force=True, silent=True) or {}
        pin = str(data.get("pin", "")).strip()
        s = db()
        ev = s.get(Evenement, evenement_id)
        if not ev:
            return jsonify({"erreur": "Événement introuvable"}), 404
        if not ev.pin_orga or pin != str(ev.pin_orga):
            return jsonify({"erreur": "Code PIN incorrect"}), 403
        total = s.scalar(select(func.count()).select_from(Invite)
                         .where(Invite.evenement_id == evenement_id)) or 0
        # Le jeton meurt à la fin de la nuit de l'événement, et au plus tard
        # TOKEN_SCANNER_TTL après son émission : un code de porte qui fuite
        # trois mois avant n'ouvre plus une session pleine et entière.
        return jsonify({"token": sec.generer_jeton_scanner(evenement_id,
                                                           ev.date_ceremonie,
                                                           fuseau=ev.fuseau),
                        "titre": types_evenement.titre_evenement(ev.to_dict()),
                        "total": total})

    @app.get("/api/scan/<evenement_id>/codes")
    @limiter.limit(config.RATE_LIMIT_CODES)
    def scan_codes(evenement_id):
        ev = _ev_via_scanner(evenement_id)
        if not ev:
            return jsonify({"erreur": "Accès scanner invalide"}), 403
        invs = db().scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        return jsonify([{"code": i.code} for i in invs])

    @app.post("/api/scan/<evenement_id>/verifier")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def scan_verifier(evenement_id):
        ev = _ev_via_scanner(evenement_id)
        if not ev:
            return jsonify({"erreur": "Accès scanner invalide"}), 403
        data = request.get_json(force=True, silent=True) or {}
        # SCAN-01 : accepte un QR signé OU un code tapé à la main. La saisie
        # manuelle est le repli quand le QR est illisible — écran fissuré,
        # impression abîmée, mauvaise lumière. Elle ne fonctionnait
        # qu'hors-ligne. Voir scan_admission.py pour le raisonnement complet.
        import scan_admission
        try:
            code_invite, mode = scan_admission.resoudre(data.get("qr", ""), ev.cle_hmac)
        except scan_admission.AdmissionRefusee as refus:
            return jsonify({"autorise": False, "raison": refus.raison})
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code_invite))
        if not inv:
            return jsonify({"autorise": False, "raison": "Invite inconnu"})
        deja = s.scalar(select(Arrivee).where(Arrivee.invite_id == inv.id))
        table = s.get(Table, inv.table_id) if inv.table_id else None
        return jsonify({
            "autorise": deja is None,
            "raison": "deja_scanne" if deja else "ok",
            # Vue « porte » : ni téléphone, ni message RSVP, ni réponses aux
            # questions personnalisées. L'agent voit ce qu'il lui faut pour
            # faire entrer et placer — rien de plus. L'organisateur connecté,
            # lui, garde la fiche complète (route /verifier-qr).
            "invite": inv.to_dict_porte(),
            "table": table.nom if table else None,
            "accompagnants": inv.rsvp_nb or 0,
            # L'agent voit d'où vient l'autorisation. Un code tapé n'est pas
            # un QR vérifié, et l'interface ne doit pas les confondre.
            "mode": mode,
        })

    @app.post("/api/scan/<evenement_id>/confirmer")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def scan_confirmer(evenement_id):
        ev = _ev_via_scanner(evenement_id)
        if not ev:
            return jsonify({"erreur": "Accès scanner invalide"}), 403
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == data.get("code", "")))
        if not inv:
            return jsonify({"erreur": "Invite inconnu"}), 404
        if s.scalar(select(Arrivee).where(Arrivee.invite_id == inv.id)):
            return jsonify({"deja": True})
        try:
            presents = max(1, int(data.get("presents") or 1))
        except (TypeError, ValueError):
            presents = 1
        # Chaque arrivée porte la clé qui l'a laissée entrer. Le lendemain,
        # « qui a fait entrer les 14 personnes hors liste ? » a une réponse.
        # Finalité écrite : attribution, JAMAIS surveillance — aucun écran de
        # « productivité par agent » ne doit naître de cette colonne.
        #
        # SCAN-01 : elle porte aussi COMMENT. Le mode est DÉDUIT de ce que le
        # client sait produire — seul un payload correctement signé pour CET
        # invité vaut « scanné ». Un champ déclaratif aurait suffi à n'importe
        # quel appelant pour s'attribuer la preuve forte.
        import scan_admission
        s.add(Arrivee(evenement_id=evenement_id, invite_id=inv.id,
                      cle_id=_cle_du_scanner(),
                      mode_admission=scan_admission.mode_de_confirmation(
                          data.get("qr"), inv.code, ev.cle_hmac),
                      heure_arrivee=data.get("heure", ""), nb_presents=presents))
        try:
            s.commit()
        except IntegrityError:
            # Course entre deux scans quasi simultanés du même QR : déjà pointé.
            s.rollback()
            return jsonify({"deja": True})
        return jsonify({"confirme": True})

    @app.post("/api/evenements/<evenement_id>/palette")
    @sec.tenant_required
    def palette_auto(evenement_id):
        """Suggere des couleurs a partir de la photo de l'evenement (ne sauve rien)."""
        import invitations
        photo = storage.get_storage().read(f"{evenement_id}/photo.jpg")
        if not photo:
            return jsonify({"erreur": "Aucune photo : televersez d'abord une photo"}), 400
        return jsonify(invitations.extraire_palette(photo))

    @app.get("/api/evenements/<evenement_id>/apercu-design")
    @sec.tenant_required
    def apercu_design(evenement_id):
        """Genere une invitation d'exemple selon le theme/les couleurs (apercu live)."""
        import invitations
        ev = g.evenement.to_dict()
        ev["id"] = g.evenement.id
        # Surcharges eventuelles via query (avant enregistrement)
        if request.args.get("theme"):
            ev["theme_id"] = request.args["theme"]
        if request.args.get("police"):
            ev["police"] = request.args["police"]
        if request.args.get("c1"):
            ev["couleur_primaire"] = request.args["c1"]
        if request.args.get("c2"):
            ev["couleur_secondaire"] = request.args["c2"]
        if request.args.get("off") is not None:
            ev["photo_offset"] = request.args.get("off")
        if request.args.get("zoom") is not None:
            ev["photo_zoom"] = request.args.get("zoom")
        if request.args.get("langue"):
            ev["langue"] = request.args["langue"]
        for q, champ in (("intro", "texte_intro"), ("familles", "texte_familles"),
                         ("verso", "message_verso")):
            if request.args.get(q) is not None:
                ev[champ] = request.args.get(q)
        photo = storage.get_storage().read(f"{evenement_id}/photo.jpg")
        data = invitations.generer_apercu_demo_bytes(ev, g.evenement.cle_hmac, photo_bytes=photo)
        return send_file(_io.BytesIO(data), mimetype="image/png", max_age=0)

    # ---------------------------------------------------------------
    # QR : verification (le jour J, par le scanner)
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/verifier-qr")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    @sec.tenant_required
    def verifier_qr(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        qr = data.get("qr", "")
        # La cle HMAC est celle de CET evenement : un QR d'un autre evenement
        # est rejete. SCAN-01 : un code tape a la main est accepte aussi — mais
        # une signature FAUSSE ne degrade jamais vers ce chemin.
        import scan_admission
        try:
            code_invite, mode = scan_admission.resoudre(qr, g.evenement.cle_hmac)
        except scan_admission.AdmissionRefusee as refus:
            return jsonify({"autorise": False, "raison": refus.raison}), 200
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id,
            Invite.code == code_invite,
        ))
        if not inv:
            return jsonify({"autorise": False, "raison": "Invite inconnu"}), 200
        deja = s.scalar(select(Arrivee).where(Arrivee.invite_id == inv.id))
        table = s.get(Table, inv.table_id) if inv.table_id else None
        return jsonify({
            "mode": mode,
            "autorise": deja is None,
            "raison": "deja_scanne" if deja else "ok",
            "invite": inv.to_dict(),
            "table": table.nom if table else None,
            "accompagnants": inv.rsvp_nb or 0,
        })

    @app.post("/api/evenements/<evenement_id>/confirmer-arrivee")
    @sec.tenant_required
    def confirmer_arrivee(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == data.get("code", "")))
        if not inv:
            return jsonify({"erreur": "Invite inconnu"}), 404
        if s.scalar(select(Arrivee).where(Arrivee.invite_id == inv.id)):
            return jsonify({"deja": True})
        try:
            presents = max(1, int(data.get("presents") or 1))
        except (TypeError, ValueError):
            presents = 1
        # SCAN-01 : le mode est déduit, jamais déclaré. Voir scan_admission.py.
        import scan_admission
        s.add(Arrivee(evenement_id=evenement_id, invite_id=inv.id,
                      mode_admission=scan_admission.mode_de_confirmation(
                          data.get("qr"), inv.code, g.evenement.cle_hmac),
                      heure_arrivee=data.get("heure", ""), nb_presents=presents))
        inv.statut = "arrive"
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            return jsonify({"deja": True})
        return jsonify({"confirme": True})

    @app.get("/api/evenements/<evenement_id>/statistiques")
    @sec.tenant_required
    def statistiques(evenement_id):
        s = db()
        # N4 : après la purge RGPD, les lignes nominatives n'existent plus —
        # on sert les statistiques agrégées figées juste avant la purge.
        if g.evenement.purge_invites_le and g.evenement.stats_archive:
            archive = json.loads(g.evenement.stats_archive)
            archive["donnees_purgees"] = True
            return jsonify(archive)
        invs = s.scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        total = len(invs)
        arrives = s.scalar(select(func.count()).select_from(Arrivee)
                           .where(Arrivee.evenement_id == evenement_id)) or 0
        confirmes = sum(1 for i in invs if i.rsvp_reponse == "present")
        absents = sum(1 for i in invs if i.rsvp_reponse == "absent")
        sans_reponse = total - confirmes - absents
        # Personnes attendues = invités confirmés + leurs accompagnants confirmés
        personnes_attendues = sum(1 + (i.rsvp_nb or 0) for i in invs if i.rsvp_reponse == "present")
        return jsonify({
            "total_invites": total,
            "confirmes": confirmes,
            "absents": absents,
            "sans_reponse": sans_reponse,
            "personnes_attendues": personnes_attendues,
            "arrives": arrives,
            "taux_presence": (arrives / total) if total else 0,
            "taux_reponse": ((confirmes + absents) / total) if total else 0,
        })

    @app.get("/api/evenements/<evenement_id>/export-invites.csv")
    @sec.tenant_required
    def export_invites_csv(evenement_id):
        import csv as _csv
        from flask import Response
        s = db()
        invs = s.scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        arrivees = {a.invite_id for a in s.scalars(
            select(Arrivee).where(Arrivee.evenement_id == evenement_id)).all()}
        buf = _io.StringIO()
        w = _csv.writer(buf)
        # La bénédiction fait partie de l'export : elle vit sur l'invité et
        # part donc avec la purge des 6 mois. Plutôt que d'étendre la
        # conservation (changement de finalité), on donne aux mariés le moyen
        # d'emporter ces mots avant l'échéance. Voir benedictions.py.
        w.writerow(["Nom", "Prénom", "Côté", "Téléphone", "Code", "Réponse RSVP",
                    "Accompagnants confirmés", "Arrivé", "Message", "Vœu de l'absent"])
        for i in invs:
            w.writerow([i.nom, i.prenom, i.cote, i.telephone, i.code,
                        {"present": "Présent", "absent": "Absent"}.get(i.rsvp_reponse, "En attente"),
                        i.rsvp_nb or 0, "Oui" if i.id in arrivees else "Non",
                        (i.rsvp_message or "").replace("\n", " "),
                        (i.benediction or "").replace("\n", " ")])
        sortie = buf.getvalue()
        return Response(sortie, mimetype="text/csv", headers={
            "Content-Disposition": f'attachment; filename="invites_{evenement_id}.csv"'})

    @app.get("/api/evenements/<evenement_id>/rapport.pdf")
    @sec.tenant_required
    def rapport_pdf(evenement_id):
        from fpdf import FPDF
        from fpdf.enums import XPos, YPos
        from flask import Response
        SAUT = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}  # remplace l'ancien ln=1

        def lat(t):  # core fonts = latin-1 ; on remplace les caractères hors plage
            return str(t or "").encode("latin-1", "replace").decode("latin-1")

        s = db()
        ev = g.evenement
        invs = s.scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        arrivees = {a.invite_id for a in s.scalars(
            select(Arrivee).where(Arrivee.evenement_id == evenement_id)).all()}
        titre = types_evenement.titre_evenement(ev.to_dict())
        nb_arrives = len(arrivees)

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 18)
        pdf.cell(0, 12, lat(titre), **SAUT)
        pdf.set_font("Helvetica", "", 11)
        pdf.cell(0, 7, lat(f"Rapport de présence — {ev.date_ceremonie or ''}  {ev.heure_ceremonie or ''}"), **SAUT)
        pdf.cell(0, 7, lat(f"Invités : {len(invs)}   |   Arrivés : {nb_arrives}   |   "
                           f"Taux de présence : {round(100*nb_arrives/len(invs)) if invs else 0}%"), **SAUT)
        pdf.ln(3)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(70, 8, "Invité", border=1)
        pdf.cell(45, 8, "RSVP", border=1)
        pdf.cell(30, 8, "Arrivé", border=1, **SAUT)
        pdf.set_font("Helvetica", "", 10)
        for i in invs:
            rsvp = {"present": "Présent", "absent": "Absent"}.get(i.rsvp_reponse, "En attente")
            pdf.cell(70, 7, lat(f"{i.prenom} {i.nom}".strip()), border=1)
            pdf.cell(45, 7, lat(rsvp), border=1)
            pdf.cell(30, 7, "Oui" if i.id in arrivees else "Non", border=1, **SAUT)

        sortie = bytes(pdf.output())
        return Response(sortie, mimetype="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="rapport_{evenement_id}.pdf"'})

    # ---------------------------------------------------------------
    # Generation des invitations (recto/verso + QR signe par evenement)
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/generer")
    @sec.tenant_required
    def generer_invitations(evenement_id):
        import invitations
        s = db()

        # QUEL MOTEUR — et il se déduit, il ne se choisit pas.
        #
        # L'événement a une carte de studio → c'est CELLE-LÀ qui part, parce
        # que c'est celle que l'organisateur a validée. Sinon, le moteur
        # historique, exactement comme avant.
        #
        # Il n'y a pas de repli silencieux d'un moteur sur l'autre : rendre
        # autre chose que ce qui a été validé est la faute que tout l'ADR-004
        # existe pour empêcher. Quand le studio ne peut pas rendre, on le dit
        # et on s'arrête.
        par_studio = bool(g.evenement.carte_doc)
        if par_studio and not studio.actif():
            return jsonify({"erreur": (
                "Cet événement a une carte composée dans le studio, et le "
                "studio est fermé. On préfère ne rien générer plutôt que "
                "d'envoyer une carte différente de celle que vous avez "
                "validée."), "studio_actif": False}), 503

        # Génération PAR LOTS : on traite une tranche d'invités par requête pour
        # éviter qu'un gros événement dépasse le délai d'un proxy (erreur 504).
        # Le front rappelle l'endpoint avec un offset croissant jusqu'à `fini`.
        try:
            offset = max(0, int(request.args.get("offset", 0)))
        except (TypeError, ValueError):
            offset = 0
        total = s.scalar(select(func.count()).select_from(Invite)
                         .where(Invite.evenement_id == evenement_id)) or 0
        if total == 0:
            return jsonify({"erreur": "Aucun invite a generer"}), 400
        q = (select(Invite).where(Invite.evenement_id == evenement_id)
             .order_by(Invite.id))
        # Si `limite` est fourni → génération PAR LOTS (le front boucle). Sinon
        # (ancien front, ou appel simple) → on génère TOUT en une fois, pour ne
        # jamais s'arrêter à un lot partiel.
        #
        # ⚠ SAUF PAR LE STUDIO. Là, « tout en une fois » n'est pas une
        # commodité, c'est un 504 : une carte de studio coûte deux rendus Node
        # plus un tampon, un ordre de grandeur au-dessus d'une carte Pillow.
        # Le lot est donc imposé, et l'appelant boucle — c'est ce qui rend la
        # bascule tenable sans attendre la file d'attente d'ADR-001.
        limite_param = request.args.get("limite")
        if limite_param is not None or par_studio:
            try:
                limite = max(1, int(limite_param))
            except (TypeError, ValueError):
                limite = 12
            limite = min(studio.LOT_MAX if par_studio else 40, limite)
            q = q.offset(offset).limit(limite)
        invs = s.scalars(q).all()
        # Le plan gratuit (≤25 invités) est pleinement utilisable : aucune
        # invitation n'est filigranée. La monétisation se fait sur le quota
        # d'invités (au-delà de 25, il faut un plan payant).
        paye = True
        ev_dict = g.evenement.to_dict()
        ev_dict["id"] = g.evenement.id
        store = storage.get_storage()
        photo = store.read(f"{evenement_id}/photo.jpg")  # octets ou None

        # Mode « gabarit personnel » : si activé et qu'un recto est importé,
        # on incruste le QR (et le nom) sur le visuel de l'organisateur.
        # ⚠ Mode SUPPRIMÉ (ADR-004 §11) : l'entrée est fermée, le code reste
        # tant que des événements existants s'en servent (§11.1 étape 4).
        gab = ev_dict.get("gabarit") or {}
        gab_recto = store.read(f"{evenement_id}/gabarit/recto.png") if gab.get("actif") else None
        gab_verso = store.read(f"{evenement_id}/gabarit/verso.png") if gab.get("actif") else None
        if gab.get("actif") and not gab_recto:
            return jsonify({"erreur": "Mode « mon visuel » activé mais aucun recto importé."}), 400

        genere = 0
        rapport = []
        for inv in invs:
            if par_studio:
                try:
                    imgs = studio.generer_pour(g.evenement, inv.to_dict(),
                                               rapport=rapport)
                except carte_rendu.RenduImpossible as e:
                    # On s'arrête sur ce qui est déjà fait plutôt que de tout
                    # perdre : le front reprendra au même offset. Le détail
                    # part aux journaux — il porte des chemins de stockage.
                    logging.getLogger(__name__).warning(
                        "generation studio impossible (%s) : %s", evenement_id, e)
                    s.commit()
                    return jsonify({
                        "erreur": ("Le service de rendu n'a pas répondu. Les "
                                   "invitations déjà produites sont conservées ; "
                                   "relancez pour reprendre où ça s'est arrêté."),
                        "genere": genere, "offset": offset + genere,
                        "total": total, "fini": False, "moteur": "studio",
                    }), 503
            elif gab.get("actif"):
                imgs = invitations.generer_depuis_gabarit(
                    gab_recto, gab_verso, gab, inv.to_dict(), g.evenement.cle_hmac,
                    langue=ev_dict.get("langue"))
            else:
                imgs = invitations.generer_images(
                    ev_dict, inv.to_dict(), g.evenement.cle_hmac, photo_bytes=photo, paye=paye)
            for nom, data in imgs.items():
                store.save(f"{evenement_id}/{inv.code}/{nom}.png", data, "image/png")
            if inv.statut == "en_attente":
                inv.statut = "genere"
            genere += 1
        s.commit()
        offset_suivant = offset + len(invs)
        reponse = {
            "genere": genere,
            "offset": offset_suivant,
            "total": total,
            "fini": offset_suivant >= total,
            "filigrane": False,
            # Quel moteur a réellement tourné. Deux moteurs coexistent pendant
            # la transition ; sans cette ligne, un défaut de rendu se
            # diagnostique en devinant.
            "moteur": "studio" if par_studio else (
                "gabarit" if gab.get("actif") else "historique"),
        }
        # LES COUPES. Rétrécir et replier ne coûtent rien ; COUPER perd un
        # morceau de nom, et c'est le seul défaut qui parte chez un invité sans
        # que rien ne le signale. En aperçu, l'organisateur regarde. Ici, trois
        # cents cartes s'écrivent d'un coup et personne ne les ouvre une par une.
        coupes = studio.coupes(rapport)
        if coupes:
            reponse["coupes"] = len(coupes)
            reponse["coupes_exemples"] = coupes[:3]
        return jsonify(reponse)

    def _servir_image(evenement_id, code, fichier):
        data = storage.get_storage().read(f"{evenement_id}/{code}/{fichier}")
        if data is None:
            return jsonify({"erreur": "Image non generee"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/png")

    @app.get("/api/evenements/<evenement_id>/invites/<code>/apercu")
    @sec.tenant_required
    def img_apercu(evenement_id, code):
        return _servir_image(evenement_id, code, "apercu.png")

    @app.get("/api/evenements/<evenement_id>/invites/<code>/recto")
    @sec.tenant_required
    def img_recto(evenement_id, code):
        return _servir_image(evenement_id, code, "recto.png")

    @app.get("/api/evenements/<evenement_id>/invites/<code>/verso")
    @sec.tenant_required
    def img_verso(evenement_id, code):
        return _servir_image(evenement_id, code, "verso.png")

    # ---------------------------------------------------------------
    # Paiement
    # ---------------------------------------------------------------
    @app.post("/api/evenements/<evenement_id>/payer")
    @sec.tenant_required
    def payer(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        plan = data.get("plan", "essentiel")
        if plan not in config.QUOTAS or plan == "gratuit":
            return jsonify({"erreur": "Plan invalide"}), 400
        devise = (g.evenement.devise or config.DEVISE).upper()
        montant = config.tarif(plan, devise)
        ref = payments.nouvelle_reference()
        s = db()
        p = Paiement(evenement_id=evenement_id, montant=montant, devise=devise,
                     moyen="carte_ou_mobile", plan=plan, ref_externe=ref, statut="en_attente")
        s.add(p)
        s.commit()
        try:
            provider = payments.get_provider(devise)
            init = provider.creer_paiement(
                montant=montant, devise=devise, ref=ref,
                description=f"Plan {plan} - evenement {evenement_id}",
                return_url=f"{config.PUBLIC_BASE_URL}/paiement/retour",
                notify_url=f"{config.PUBLIC_BASE_URL}/api/paiement/webhook",
            )
        except Exception as e:
            p.statut = "echoue"
            s.commit()
            app.logger.exception("Echec initialisation paiement")
            return jsonify({"erreur": f"Initialisation du paiement impossible : {e}"}), 502
        s.commit()
        return jsonify({"url_paiement": init["url"], "ref": ref})

    @app.post("/api/paiement/webhook")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def webhook_paiement():
        """
        Callback de l'agregateur. SOURCE DE VERITE du paiement :
        on ne fait jamais confiance au retour cote navigateur.
        """
        data = request.get_json(force=True, silent=True) or request.form.to_dict() or {}
        ref = data.get("cpm_trans_id") or data.get("transaction_id") or data.get("ref")
        if not ref:
            return jsonify({"erreur": "Reference manquante"}), 400
        s = db()
        p = s.scalar(select(Paiement).where(Paiement.ref_externe == ref))
        if not p:
            # Peut-être une contribution à la cagnotte plutôt qu'un paiement de plan.
            c = s.scalar(select(Contribution).where(Contribution.ref_externe == ref))
            if c:
                return _webhook_contribution(s, c, ref)
            # …ou un livre photo (Mur de Souvenirs Phase 2).
            commande = s.scalar(select(PrintOrder).where(PrintOrder.ref_paiement == ref))
            if commande:
                if commande.statut != "brouillon":
                    return jsonify({"recu": True, "statut": commande.statut, "deja_traite": True})
                verif = payments.get_provider(commande.devise).verifier_paiement(ref)
                if verif["statut"] == "reussi":
                    import livre_photo
                    livre_photo.appliquer_paiement_livre(s, commande)
                return jsonify({"recu": True, "statut": commande.statut})
            return jsonify({"erreur": "Paiement inconnu"}), 404
        # Idempotence : si déjà traité comme réussi, ne pas rejouer.
        if p.statut == "reussi":
            return jsonify({"recu": True, "statut": "reussi", "deja_traite": True})
        provider = payments.get_provider(p.devise)
        verif = provider.verifier_paiement(ref)
        if verif["statut"] == "reussi":
            _appliquer_paiement_reussi(s, p)
        else:
            p.statut = verif["statut"]
            s.commit()
        return jsonify({"recu": True, "statut": p.statut})

    @app.get("/api/paiement/statut/<ref>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def paiement_statut(ref):
        """Statut réel d'une transaction (plan ou cagnotte), interrogé par la
        page de retour. La vérité reste le webhook ; ici on lit seulement l'état
        en base — la page n'annonce donc jamais un succès non confirmé.
        Renvoie statut ∈ {en_attente, reussi, echoue, inconnu}."""
        s = db()
        p = s.scalar(select(Paiement).where(Paiement.ref_externe == ref))
        if p:
            return jsonify({"statut": p.statut, "type": "plan"})
        c = s.scalar(select(Contribution).where(Contribution.ref_externe == ref))
        if c:
            return jsonify({"statut": c.statut, "type": "cagnotte"})
        return jsonify({"statut": "inconnu", "type": None})

    @app.post("/api/paiement/stripe-webhook")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def webhook_stripe():
        """
        Callback Stripe (événement signé). On vérifie la signature puis on
        confirme le paiement/contribution à partir de client_reference_id.
        """
        payload = request.get_data()
        sig = request.headers.get("Stripe-Signature", "")
        # En production, la signature DOIT être valide. En dev/test (pas de
        # secret configuré), on accepte pour pouvoir simuler localement.
        if config.STRIPE_WEBHOOK_SECRET:
            if not payments.verifier_signature_stripe(payload, sig):
                return jsonify({"erreur": "Signature invalide"}), 400
        evt = request.get_json(force=True, silent=True) or {}
        type_evt = evt.get("type")
        objet = (evt.get("data") or {}).get("object") or {}
        s = db()

        # Résiliation/échec d'abonnement -> on désactive le compte concerné.
        if type_evt in ("customer.subscription.deleted", "customer.subscription.paused"):
            compte = s.scalar(select(Compte).where(
                Compte.stripe_subscription_id == objet.get("id", "—")))
            if compte:
                compte.abonnement_actif = False
                s.commit()
            return jsonify({"recu": True, "abonnement": "désactivé"})

        if type_evt != "checkout.session.completed":
            return jsonify({"recu": True, "ignore": type_evt})
        session = objet

        # Abonnement « Agence » : client_reference_id = id du compte.
        meta = session.get("metadata") or {}
        if session.get("mode") == "subscription" or meta.get("type") == "abonnement":
            compte = s.get(Compte, session.get("client_reference_id") or "")
            if compte:
                compte.abonnement_actif = True
                compte.stripe_customer_id = session.get("customer", "") or compte.stripe_customer_id
                compte.stripe_subscription_id = session.get("subscription", "") or compte.stripe_subscription_id
                s.commit()
            return jsonify({"recu": True, "abonnement": "actif"})

        ref = session.get("client_reference_id") or meta.get("ref")
        paye = session.get("payment_status") == "paid"
        if not ref:
            return jsonify({"erreur": "Référence manquante"}), 400
        p = s.scalar(select(Paiement).where(Paiement.ref_externe == ref))
        if p:
            if p.statut == "reussi":
                return jsonify({"recu": True, "deja_traite": True})
            if paye:
                _appliquer_paiement_reussi(s, p)
            else:
                p.statut = "echoue"; s.commit()
            return jsonify({"recu": True, "statut": p.statut})
        c = s.scalar(select(Contribution).where(Contribution.ref_externe == ref))
        if c:
            if c.statut == "reussi":
                return jsonify({"recu": True, "deja_traite": True})
            c.statut = "reussi" if paye else "echoue"
            s.commit()
            return jsonify({"recu": True, "statut": c.statut})
        # Livre photo (Mur de Souvenirs Phase 2) : la session Checkout signée
        # confirme le paiement -> commande payée puis envoyée au partenaire.
        commande = s.scalar(select(PrintOrder).where(PrintOrder.ref_paiement == ref))
        if commande:
            if commande.statut != "brouillon":
                return jsonify({"recu": True, "statut": commande.statut, "deja_traite": True})
            if paye:
                import livre_photo
                livre_photo.appliquer_paiement_livre(s, commande)
            return jsonify({"recu": True, "statut": commande.statut})
        return jsonify({"erreur": "Paiement inconnu"}), 404

    # ---------------------------------------------------------------
    # Galerie photo live (public : les invités déposent leurs photos)
    # ---------------------------------------------------------------
    @app.post("/api/galerie/<evenement_id>")
    @limiter.limit(config.RATE_LIMIT_UPLOAD)
    def galerie_upload(evenement_id):
        import uuid as _uuid
        s = db()
        evt = s.get(Evenement, evenement_id)
        if not evt:
            return jsonify({"erreur": "Événement introuvable"}), 404
        # N5 : l'organisateur peut couper la galerie (dépôt refusé).
        if evt.galerie_active is not None and not evt.galerie_active:
            return jsonify({"erreur": "La galerie de cet événement est désactivée"}), 403
        fichier = request.files.get("photo")
        if not fichier:
            return jsonify({"erreur": "Aucune photo reçue"}), 400
        # SEC-04 : plafond de photos par événement — l'endpoint étant public,
        # on borne l'espace de stockage qu'un tiers peut consommer.
        existantes = storage.get_storage().lister_prefix(f"{evenement_id}/galerie/")
        if len(existantes) >= config.GALERIE_MAX_PHOTOS:
            return jsonify({"erreur": "La galerie de cet événement est pleine"}), 429
        try:
            img = Image.open(fichier.stream).convert("RGB")
        except Exception:
            return jsonify({"erreur": "Cette image n'a pas pu être lue. Formats acceptés : JPG ou PNG."}), 400
        img.thumbnail((1600, 1600))  # limite la taille stockée
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        nom = f"{_uuid.uuid4().hex}.jpg"
        storage.get_storage().save(f"{evenement_id}/galerie/{nom}", buf.getvalue(), "image/jpeg")
        # Mur de Souvenirs (feature flag) : indexation + dédoublonnage (P1),
        # filtre qualité — flou + modération NSFW optionnelle (P3).
        publie = True
        if config.MUR_SOUVENIRS_ACTIF:
            try:
                import mur_souvenirs
                media = mur_souvenirs.enregistrer_media(s, evenement_id, nom, img)
                if config.NETTETE_MIN and float(media.nettete or 0) < config.NETTETE_MIN:
                    media.statut = "rejete"
                    publie = False
                elif config.MODERATION_IMAGES:
                    import moderation_provider
                    prov = moderation_provider.get_moderation_provider()
                    if prov:
                        verdict = prov.verifier(buf.getvalue())
                        if not verdict.get("ok"):
                            media.statut = "rejete"
                            publie = False
                s.commit()
            except Exception:
                s.rollback()
                # Choix assumé : en cas de panne du filtre, on PUBLIE.
                # Bloquer les dépôts parce qu'un service tiers est indisponible
                # reviendrait à éteindre la galerie au milieu d'une noce — une
                # panne bien pire que le risque évité. Mais c'est une décision,
                # pas un accident : elle est journalisée en avertissement.
                app.logger.warning(
                    "Filtre indisponible sur %s : photo PUBLIEE sans controle",
                    evenement_id, exc_info=True)
        # On ne rend le nom du fichier QUE s'il est publié.
        #
        # Sinon la réponse livrait à l'auteur du dépôt l'adresse exacte de ce
        # qu'on venait de lui refuser. Refuser puis tendre l'URL, c'est ne pas
        # refuser du tout.
        reponse = {"ok": True, "publie": publie}
        if publie:
            reponse["photo"] = nom
        return jsonify(reponse)

    @app.get("/api/galerie/<evenement_id>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def galerie_liste(evenement_id):
        s = db()
        evt = s.get(Evenement, evenement_id)
        if not evt:
            return jsonify({"erreur": "Événement introuvable"}), 404
        # N5 : galerie coupée = aucune photo exposée au public.
        if evt.galerie_active is not None and not evt.galerie_active:
            return jsonify({"photos": [], "galerie_active": False})
        # Mur de Souvenirs : rafales repliées (P1) ; après l'événement, la
        # grille « Héritage » trie par score qualité (P2). Repli sûr sur le
        # listage fichiers si rien n'est indexé.
        if config.MUR_SOUVENIRS_ACTIF:
            import mur_souvenirs
            from datetime import date as _date
            heritage = bool(evt.date_ceremonie) and evt.date_ceremonie < _date.today().isoformat()
            noms = mur_souvenirs.noms_visibles(s, evenement_id, heritage=heritage)
            if noms is not None:
                return jsonify({"photos": noms, "galerie_active": True,
                                "heritage": heritage,
                                "credits": _credits_pro(s, evenement_id)})
        cles = storage.get_storage().lister_prefix(f"{evenement_id}/galerie/")
        noms = sorted(k.rsplit("/", 1)[-1] for k in cles if k.lower().endswith(".jpg"))
        return jsonify({"photos": noms, "galerie_active": True,
                        "credits": _credits_pro(s, evenement_id)})

    def _credits_pro(s, evenement_id):
        """Les noms des professionnels ayant livré. Un remerciement, rien d'autre.

        Discipline de registre B : pas de logo, pas de lien « Réserver », pas
        de note sur cinq étoiles. Le jour où cet écran porte ça, on a
        transformé le souvenir d'une famille en support publicitaire.
        """
        import livraison_pro
        return livraison_pro.credit(s, evenement_id)

    @app.get("/api/galerie/<evenement_id>/pouls")
    @limiter.limit(config.RATE_LIMIT_POULS)
    def galerie_pouls(evenement_id):
        """Battement quasi-live : compteurs bruts, très bon marché. Le client
        sonde ceci toutes les ~3 s et ne recharge la galerie QUE si la signature
        (n photos, n interactions) change. Sans le flag Mur, renvoie actif=false
        et le client reste sur le rythme lent (15 s) — aucun coût ajouté."""
        if not config.MUR_SOUVENIRS_ACTIF:
            return jsonify({"actif": False})
        from sqlalchemy import func as _func
        from models import Media, Interaction
        s = db()
        n = s.scalar(select(_func.count()).select_from(Media).where(
            Media.evenement_id == evenement_id, Media.statut == "publie")) or 0
        i = s.scalar(select(_func.count()).select_from(Interaction).where(
            Interaction.evenement_id == evenement_id)) or 0
        return jsonify({"actif": True, "n": int(n), "i": int(i)})

    @app.get("/api/galerie/<evenement_id>/<photo>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def galerie_image(evenement_id, photo):
        if "/" in photo or ".." in photo:
            return jsonify({"erreur": "Invalide"}), 400
        # Le refus doit être RÉEL, et c'est ici qu'il se joue.
        #
        # Le filtre (flou, NSFW) marquait le média `statut="rejete"` et le
        # listage l'excluait — mais cette route servait n'importe quel fichier
        # par son nom, sans regarder son statut. Une image interdite déposée
        # sur la galerie d'un mariage restait donc hébergée et téléchargeable
        # sur le domaine des mariés, invisible dans la galerie : exactement ce
        # qu'un hébergement discret et déniable demande. Le refus n'était
        # qu'un masquage.
        #
        # Activer une IA de modération sans corriger ça aurait AGGRAVÉ les
        # choses : on aurait fabriqué l'illusion d'une protection.
        #
        # L'organisateur, lui, doit voir ce qui a été écarté : c'est le
        # responsable de traitement, c'est lui qui arbitre un faux positif.
        if config.MUR_SOUVENIRS_ACTIF:
            from models import Media
            s = db()
            media = s.scalar(select(Media).where(
                Media.evenement_id == evenement_id,
                Media.nom_fichier == photo))
            if media is not None and media.statut != "publie" \
                    and not sec.est_proprietaire(evenement_id):
                # Même réponse que pour un fichier absent : on ne confirme même
                # pas l'existence de ce qu'on refuse.
                return jsonify({"erreur": "Introuvable"}), 404
        data = storage.get_storage().read(f"{evenement_id}/galerie/{photo}")
        if data is None:
            return jsonify({"erreur": "Introuvable"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/jpeg")

    @app.delete("/api/galerie/<evenement_id>/<photo>")
    @sec.tenant_required
    def galerie_supprimer(evenement_id, photo):
        # N5 / LEG-02 : l'organisateur retire une photo (droit à l'image).
        if "/" in photo or ".." in photo or not photo.lower().endswith(".jpg"):
            return jsonify({"erreur": "Invalide"}), 400
        cle = f"{evenement_id}/galerie/{photo}"
        if not storage.get_storage().exists(cle):
            return jsonify({"erreur": "Introuvable"}), 404
        storage.get_storage().delete_prefix(cle)
        # Mur de Souvenirs Phase 1 : désindexer + promouvoir la suivante du groupe.
        if config.MUR_SOUVENIRS_ACTIF:
            try:
                import mur_souvenirs
                mur_souvenirs.retirer_media(db(), evenement_id, photo)
                db().commit()
            except Exception:
                db().rollback()
                app.logger.exception("Desindexation media en echec")
        return jsonify({"supprime": True, "photo": photo})

    # ---------------------------------------------------------------
    # Interactions galerie : likes + commentaires (Mur de Souvenirs P3).
    # Endpoints publics — empreinte anonyme, plafonds anti-abus, et la
    # galerie coupée (N5) coupe aussi les interactions.
    # ---------------------------------------------------------------
    def _media_public(s, evenement_id, photo):
        """Le média publié correspondant, ou None (+ contrôles communs)."""
        if not config.MUR_SOUVENIRS_ACTIF:
            return None, (jsonify({"erreur": "Fonction non disponible"}), 404)
        evt = s.get(Evenement, evenement_id)
        if not evt:
            return None, (jsonify({"erreur": "Événement introuvable"}), 404)
        if evt.galerie_active is not None and not evt.galerie_active:
            return None, (jsonify({"erreur": "La galerie de cet événement est désactivée"}), 403)
        from models import Media
        media = s.scalar(select(Media).where(
            Media.evenement_id == evenement_id, Media.nom_fichier == photo,
            Media.statut == "publie"))
        if not media:
            return None, (jsonify({"erreur": "Photo introuvable"}), 404)
        return media, None

    @app.get("/api/galerie/<evenement_id>/interactions")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def galerie_interactions(evenement_id):
        """Compteurs par photo + likes déjà posés par cette empreinte."""
        if not config.MUR_SOUVENIRS_ACTIF:
            return jsonify({"compteurs": {}})
        from models import Interaction, Media
        s = db()
        empreinte = (request.args.get("empreinte") or "")[:40]
        noms = {m.id: m.nom_fichier for m in s.scalars(select(Media).where(
            Media.evenement_id == evenement_id, Media.statut == "publie")).all()}
        compteurs, mes_likes = {}, []
        for i in s.scalars(select(Interaction).where(
                Interaction.evenement_id == evenement_id)).all():
            nom = noms.get(i.media_id)
            if not nom:
                continue
            c = compteurs.setdefault(nom, {"likes": 0, "commentaires": 0})
            c["likes" if i.type == "like" else "commentaires"] += 1
            if i.type == "like" and empreinte and i.empreinte == empreinte:
                mes_likes.append(nom)
        return jsonify({"compteurs": compteurs, "mes_likes": mes_likes})

    @app.post("/api/galerie/<evenement_id>/<photo>/like")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def galerie_like(evenement_id, photo):
        from models import Interaction
        s = db()
        media, erreur = _media_public(s, evenement_id, photo)
        if erreur:
            return erreur
        data = request.get_json(force=True, silent=True) or {}
        empreinte = (data.get("empreinte") or "")[:40]
        if not empreinte:
            return jsonify({"erreur": "Empreinte manquante"}), 400
        deja = s.scalar(select(Interaction).where(
            Interaction.media_id == media.id, Interaction.type == "like",
            Interaction.empreinte == empreinte))
        if deja:  # dé-like : le second clic retire le like
            s.delete(deja)
            s.commit()
            return jsonify({"ok": True, "like": False})
        s.add(Interaction(media_id=media.id, evenement_id=evenement_id,
                          type="like", empreinte=empreinte))
        s.commit()
        return jsonify({"ok": True, "like": True})

    @app.post("/api/galerie/<evenement_id>/<photo>/signaler")
    @limiter.limit(config.RATE_LIMIT_CODES)
    def galerie_signaler(evenement_id, photo):
        """Un invité signale une photo déplacée. Public, anonyme, silencieux.

        La réponse est TOUJOURS la même — succès — que le signalement soit
        nouveau, déjà émis, ou qu'il vienne de faire basculer la photo. Sinon
        l'auteur d'un abus apprendrait, en réessayant, combien de signalements
        il a réussi à placer, et l'auteur d'une photo saurait qu'elle vient
        d'être masquée.
        """
        if "/" in photo or ".." in photo:
            return jsonify({"erreur": "Invalide"}), 400
        import signalements as _sig
        s = db()
        data = request.get_json(force=True, silent=True) or {}
        ok, erreur = _sig.signaler(s, evenement_id, photo,
                                   data.get("empreinte"), data.get("motif"))
        if not ok:
            return jsonify({"erreur": erreur}), 400
        # Volontairement muet sur la suite : ni compteur, ni statut.
        return jsonify({"ok": True})

    @app.get("/api/evenements/<evenement_id>/signalements")
    @sec.tenant_required
    def signalements_lister(evenement_id):
        """Ce que l'organisateur doit voir pour arbitrer : des nombres, pas des noms."""
        import signalements as _sig
        return jsonify({"photos": _sig.lister(db(), evenement_id),
                        "seuil": config.SIGNALEMENTS_MASQUAGE})

    @app.post("/api/evenements/<evenement_id>/signalements/<media_id>/retablir")
    @sec.tenant_required
    def signalements_retablir(evenement_id, media_id):
        """L'organisateur tranche : la photo revient, et les signalements tombent."""
        import signalements as _sig
        ok, erreur = _sig.retablir(db(), evenement_id, media_id)
        if not ok:
            return jsonify({"erreur": erreur}), 404
        return jsonify({"ok": True})

    @app.get("/api/galerie/<evenement_id>/<photo>/commentaires")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def galerie_commentaires(evenement_id, photo):
        from models import Interaction
        s = db()
        media, erreur = _media_public(s, evenement_id, photo)
        if erreur:
            return erreur
        commentaires = s.scalars(select(Interaction).where(
            Interaction.media_id == media.id, Interaction.type == "commentaire")
            .order_by(Interaction.cree_le.asc())).all()
        return jsonify({"commentaires": [c.to_dict() for c in commentaires]})

    @app.post("/api/galerie/<evenement_id>/<photo>/commentaire")
    @limiter.limit(config.RATE_LIMIT_AUTH)  # plus strict : du texte libre public
    def galerie_commenter(evenement_id, photo):
        from sqlalchemy import func as _func
        from models import Interaction
        s = db()
        media, erreur = _media_public(s, evenement_id, photo)
        if erreur:
            return erreur
        data = request.get_json(force=True, silent=True) or {}
        texte = (data.get("texte") or "").strip()[:config.COMMENTAIRE_MAX_CAR]
        if not texte:
            return jsonify({"erreur": "Commentaire vide"}), 400
        nb = s.scalar(select(_func.count()).select_from(Interaction).where(
            Interaction.media_id == media.id, Interaction.type == "commentaire")) or 0
        if nb >= config.COMMENTAIRES_MAX_PAR_PHOTO:
            return jsonify({"erreur": "Le fil de cette photo est plein"}), 429
        inter = Interaction(
            media_id=media.id, evenement_id=evenement_id, type="commentaire",
            auteur_nom=(data.get("auteur") or "").strip()[:60],
            texte=texte, empreinte=(data.get("empreinte") or "")[:40])
        s.add(inter)
        s.commit()
        return jsonify({"ok": True, "commentaire": inter.to_dict()})

    @app.delete("/api/galerie/<evenement_id>/commentaire/<interaction_id>")
    @sec.tenant_required
    def galerie_moderer(evenement_id, interaction_id):
        """Modération (LEG) : l'organisateur retire n'importe quel commentaire."""
        from models import Interaction
        s = db()
        inter = s.scalar(select(Interaction).where(
            Interaction.id == interaction_id,
            Interaction.evenement_id == evenement_id))
        if not inter:
            return jsonify({"erreur": "Introuvable"}), 404
        s.delete(inter)
        s.commit()
        return jsonify({"supprime": True})

    # ---------------------------------------------------------------
    # Livre photo (Mur de Souvenirs Phase 2 / E5) — derrière le flag.
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/livre")
    @sec.tenant_required
    def livre_statut(evenement_id):
        if not config.MUR_SOUVENIRS_ACTIF:
            return jsonify({"disponible": False})
        s = db()
        commande = s.scalar(select(PrintOrder).where(
            PrintOrder.evenement_id == evenement_id))
        devise = (g.evenement.devise or "").upper()
        # Garde-fou : « commandable » seulement si un partenaire d'impression
        # est réellement branché — sinon on n'affiche pas de bouton qui
        # encaisserait sans pouvoir livrer.
        import print_provider
        try:
            print_provider.get_print_provider()
            commandable = True
        except Exception:
            commandable = False
        return jsonify({
            "disponible": commande is not None,
            "commandable": commandable,
            "commande": commande.to_dict() if commande else None,
            "prix": config.LIVRE_PRIX.get(devise),
            "devise": devise,
        })

    @app.post("/api/evenements/<evenement_id>/livre/checkout")
    @sec.tenant_required
    def livre_checkout(evenement_id):
        """Checkout en un clic. Montant fixé CÔTÉ SERVEUR à la création du
        brouillon (config.LIVRE_PRIX) — jamais depuis le client. La
        confirmation viendra du webhook (source de vérité, PAY-01/02/03)."""
        if not config.MUR_SOUVENIRS_ACTIF:
            return jsonify({"erreur": "Fonction non disponible"}), 404
        s = db()
        commande = s.scalar(select(PrintOrder).where(
            PrintOrder.evenement_id == evenement_id))
        if not commande:
            return jsonify({"erreur": "Aucun livre proposé pour cet événement"}), 404
        if commande.statut != "brouillon":
            return jsonify({"erreur": "Ce livre est déjà commandé", "statut": commande.statut}), 409
        # Verrou juridique (droit à l'image) : imprimer les visages des invités
        # dans un produit vendu dépasse le simple partage en galerie. L'organisateur
        # (responsable de traitement) DOIT attester détenir ce droit avant tout
        # paiement. Refus explicite sinon — on n'encaisse pas sans attestation.
        data = request.get_json(force=True, silent=True) or {}
        if data.get("droit_image") is not True:
            return jsonify({"erreur": "consentement_impression_requis",
                            "message": "L'attestation du droit à l'image est obligatoire "
                                       "pour commander un livre imprimé."}), 400
        # Garde-fou anti « paiement sans livraison » : on vérifie que le
        # partenaire d'impression est configuré AVANT d'encaisser. Sans lui,
        # on refuse la commande au lieu de débiter un client qu'on ne pourra
        # pas honorer (même esprit que PAY-02).
        import print_provider
        try:
            print_provider.get_print_provider()
        except Exception:
            app.logger.warning("Checkout livre refusé : partenaire print non configuré")
            return jsonify({"erreur": "Commande temporairement indisponible"}), 503

        # --- Destination : demandée AVANT le paiement, et vérifiée ---
        #
        # On n'encaisse jamais ce qu'on ne sait pas livrer. La clientèle de
        # Convivio, ce sont des familles de la diaspora qui offrent à des
        # proches restés au pays : la destination lointaine est le cas
        # COURANT. Encaisser d'abord et découvrir ensuite que personne ne
        # dessert Ouagadougou, c'est promettre un livre qui n'arrivera pas.
        import expedition
        try:
            adr = expedition.normaliser(data.get("adresse"))
        except expedition.AdresseIncomplete as e:
            return jsonify({"erreur": "adresse_incomplete",
                            "champs": str(e),
                            "message": "Adresse de livraison incomplète."}), 400
        nb_pages = len(json.loads(commande.media_noms or "[]")) + 1
        try:
            methode = expedition.devis(
                adr, config.LIVRE_GELATO_UID, commande.devise, nb_pages,
                f"{config.PUBLIC_BASE_URL}/api/evenements/{evenement_id}/livre/pdf")
        except expedition.DestinationNonDesservie as e:
            app.logger.warning("Checkout livre refusé (destination %s) : %s",
                               adr["dest_pays"], e)
            return jsonify({
                "erreur": "destination_non_desservie",
                "message": "Nous ne pouvons pas encore livrer à cette adresse. "
                           "Aucun montant n'a été prélevé.",
            }), 409
        except Exception:
            app.logger.exception("Devis d'expedition indisponible")
            return jsonify({"erreur": "Commande temporairement indisponible"}), 503

        # Garde-fou de dernier recours : si l'expédition vers ce pays coûte
        # plus que la marge, on vend à perte. Mieux vaut refuser une commande
        # que de la subir — et le journal dit exactement combien il manque.
        reste = expedition.marge_restante(
            float(commande.montant or 0), float(config.LIVRE_COUT_PRODUCTION),
            methode["cout"], commande.devise)
        if reste < 0:
            app.logger.error(
                "Checkout livre refusé : marge négative (%.2f %s) vers %s, "
                "expédition %.2f", reste, commande.devise, adr["dest_pays"],
                methode["cout"])
            return jsonify({
                "erreur": "destination_non_desservie",
                "message": "Nous ne pouvons pas encore livrer à cette adresse. "
                           "Aucun montant n'a été prélevé.",
            }), 409

        for champ, valeur in adr.items():
            setattr(commande, champ, valeur)
        commande.expedition_uid = methode["uid"]
        commande.expedition_nom = methode["nom"]
        commande.expedition_cout = methode["cout"]

        from datetime import datetime as _dt, timezone as _tz
        ref = "LIV-" + payments.nouvelle_reference()[3:]
        commande.ref_paiement = ref
        commande.consentement_impression_le = _dt.now(_tz.utc)  # trace de conformité
        s.commit()
        try:
            provider = payments.get_provider(commande.devise)
            init = provider.creer_paiement(
                montant=float(commande.montant), devise=commande.devise, ref=ref,
                description=f"Livre photo souvenir - evenement {evenement_id}",
                return_url=f"{config.PUBLIC_BASE_URL}/paiement/retour",
                notify_url=f"{config.PUBLIC_BASE_URL}/api/paiement/webhook",
            )
        except Exception as e:
            app.logger.exception("Initialisation paiement livre en echec")
            return jsonify({"erreur": str(e)}), 502
        return jsonify({"url_paiement": init["url"], "ref": ref})

    @app.get("/api/evenements/<evenement_id>/livre/pdf")
    @sec.tenant_required
    def livre_pdf(evenement_id):
        s = db()
        commande = s.scalar(select(PrintOrder).where(
            PrintOrder.evenement_id == evenement_id))
        if not commande or not commande.pdf_cle:
            return jsonify({"erreur": "Aucun livre disponible"}), 404
        data = storage.get_storage().read(commande.pdf_cle)
        if data is None:
            return jsonify({"erreur": "PDF introuvable"}), 404
        return send_file(_io.BytesIO(data), mimetype="application/pdf",
                         download_name=f"livre_souvenir_{evenement_id}.pdf")

    @app.get("/api/evenements/<evenement_id>/galerie-qr")
    @sec.tenant_required
    def galerie_qr(evenement_id):
        import io as _io, qrcode
        url = f"{config.PUBLIC_BASE_URL}/galerie/{evenement_id}"
        img = qrcode.make(url)
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return send_file(buf, mimetype="image/png")

    @app.get("/api/evenements/<evenement_id>/page-qr")
    @sec.tenant_required
    def page_qr(evenement_id):
        import io as _io, qrcode
        url = f"{config.PUBLIC_BASE_URL}/e/{evenement_id}"
        img = qrcode.make(url)
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return send_file(buf, mimetype="image/png")

    # ---------------------------------------------------------------
    # RSVP en ligne (public : l'invité répond via son lien personnel)
    # ---------------------------------------------------------------
    @app.get("/api/rsvp/<evenement_id>/<code>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def rsvp_info(evenement_id, code):
        import cotes
        s = db()
        ev = s.get(Evenement, evenement_id)
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code)) if ev else None
        if not ev or not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        evd = ev.to_dict()
        tbl = s.get(Table, inv.table_id) if inv.table_id else None
        # Pass vivant (E8) : la même URL, un contenu qui change de phase.
        import pass_vivant
        ph = pass_vivant.phase(ev.date_ceremonie, ev.fuseau)
        devoilee = pass_vivant.place_devoilee(ev.date_ceremonie, ev.fuseau)
        return jsonify({
            "phase": ph,
            "evenement": {
                "type": ev.type,
                "titre": types_evenement.titre_evenement(evd),
                "sous_titre": ev.sous_titre,
                "date": ev.date_ceremonie, "heure": ev.heure_ceremonie,
                "lieu_ceremonie": ev.lieu_ceremonie, "lieu_reception": ev.lieu_reception,
                "heure_reception": ev.heure_reception,
                "questions_rsvp": json.loads(ev.questions_rsvp or "[]"),
                # Le pass « après » renvoie vers la galerie — mais seulement si
                # l'organisateur l'a laissée ouverte (interrupteur N5).
                "galerie_active": bool(ev.galerie_active)
                if ev.galerie_active is not None else True,
            },
            "invite": {
                "prenom": inv.prenom, "nom": inv.nom,
                # Allocation : nombre d'accompagnants autorisés (plafond du RSVP).
                "accompagnants_max": inv.accompagnants_max or len(json.loads(inv.accompagnants or "[]")),
                "rsvp_reponse": inv.rsvp_reponse, "rsvp_nb": inv.rsvp_nb,
                "rsvp_extra": json.loads(inv.rsvp_extra or "{}"),
                # « La Place » : le nom de la table ne quitte la base QU'À
                # PARTIR du jour J. Un dévoilement qu'on peut lire dans la
                # réponse réseau n'est pas un dévoilement, c'est une animation.
                "table": (tbl.nom if tbl else None) if devoilee else None,
                "table_scellee": bool(tbl) and not devoilee,
                "pagne_confirme": bool(inv.pagne_confirme),
            },
            # « Aux couleurs des tiens » : le lien signé sait déjà à quel groupe
            # l'invité appartient — sa page s'ouvre donc DÉJÀ habillée de SES
            # couleurs. Il ne choisit rien, il découvre qu'il fait partie d'une
            # délégation. C'est toute la différence avec un champ « dress code ».
            "parure": cotes.pour_invite(ev, inv),
            # Combien d'autres portent ces mêmes couleurs. « Vous porterez ce
            # tissu avec 40 autres proches de la mariée » — l'appartenance
            # montrée, pas dite.
            "parure_groupe": _taille_groupe(s, evenement_id, inv.cote),
        })

    @app.get("/api/rsvp/<evenement_id>/<code>/qr.png")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def rsvp_qr(evenement_id, code):
        """Le QR signé de l'invité, plein écran, pour la porte (phase jour J).

        Le lien signé EST déjà le titre d'accès : servir le QR ici n'ouvre rien
        de plus que ce que l'invité peut déjà faire avec son invitation. En
        revanche il supprime le geste le plus fragile du jour J — retrouver
        l'image reçue sur WhatsApp trois semaines plus tôt.

        Registre A : lisible en plein soleil (grosse marge, contraste maximal),
        et rien d'autre sur l'écran.
        """
        import qrcode
        s = db()
        ev = s.get(Evenement, evenement_id)
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code)) if ev else None
        if not ev or not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        # Charge utile IDENTIQUE à celle de la carte imprimée (invitations.py) :
        # l'invité ne doit pas se retrouver avec deux QR différents selon qu'il
        # montre son écran ou son papier.
        acc = json.loads(inv.accompagnants or "[]")
        nb_places = int(inv.accompagnants_max or len(acc) or 0)
        charge = qr_signing.encoder_qr(
            {"c": inv.code, "n": inv.nom or "", "p": inv.prenom or "",
             "acc": nb_places}, ev.cle_hmac)
        img = qrcode.make(charge, box_size=12, border=3)
        buf = _io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        # Pas de cache public : le QR est nominatif.
        reponse = send_file(buf, mimetype="image/png")
        reponse.headers["Cache-Control"] = "private, max-age=300"
        return reponse
    def _taille_groupe(s, evenement_id, cote):
        """Nombre de personnes du même groupe. Un chiffre, aucun nom."""
        if not (cote or "").strip():
            return 0
        return s.scalar(select(func.count()).select_from(Invite).where(
            Invite.evenement_id == evenement_id,
            Invite.cote == cote)) or 0

    @app.post("/api/rsvp/<evenement_id>/<code>/pagne")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def rsvp_pagne(evenement_id, code):
        """L'invité déclare avoir son pagne. Alimente la jauge du groupe.

        Déclaratif et réversible : personne ne vérifie, et c'est très bien.
        Le but n'est pas de contrôler les gens, c'est d'éviter à
        l'organisateur de relancer 55 personnes une par une sur WhatsApp.
        """
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code))
        if not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        data = request.get_json(force=True, silent=True) or {}
        inv.pagne_confirme = bool(data.get("confirme", True))
        s.commit()
        return jsonify({"pagne_confirme": bool(inv.pagne_confirme)})

    @app.post("/api/rsvp/<evenement_id>/<code>")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def rsvp_repondre(evenement_id, code):
        from datetime import datetime, timezone
        data = request.get_json(force=True, silent=True) or {}
        reponse = data.get("reponse")
        if reponse not in ("present", "absent"):
            return jsonify({"erreur": "Réponse invalide"}), 400
        s = db()
        ev = s.get(Evenement, evenement_id)
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code)) if ev else None
        if not ev or not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        inv.rsvp_reponse = reponse
        # Plafond = allocation décidée par l'organisateur (modèle A) : l'invité ne
        # peut jamais confirmer plus d'accompagnants que ce qui lui est autorisé.
        alloc = inv.accompagnants_max or len(json.loads(inv.accompagnants or "[]"))
        try:
            demande = max(0, int(data.get("nb", 0) or 0))
        except (TypeError, ValueError):
            demande = 0
        inv.rsvp_nb = min(demande, alloc) if reponse == "present" else 0
        inv.rsvp_message = (data.get("message") or "")[:500]
        questions = json.loads(ev.questions_rsvp or "[]")
        inv.rsvp_extra = json.dumps(_filtrer_extra(data.get("extra"), questions), ensure_ascii=False)
        inv.rsvp_le = datetime.now(timezone.utc)
        inv.statut = "confirme" if reponse == "present" else "decline"
        s.commit()
        # Notifie l'organisateur (best effort, ne bloque jamais la réponse).
        try:
            proprietaire = s.get(Compte, ev.compte_id)
            if proprietaire:
                N = notif_i18n.strings(ev.langue)
                nom_inv = f"{inv.prenom} {inv.nom}".strip()
                etat = N["rsvp_present"] if reponse == "present" else N["rsvp_absent"]
                extra = (N["rsvp_extra"].format(n=inv.rsvp_nb)
                         if reponse == "present" and inv.rsvp_nb else "")
                html = mailer.gabarit_html(
                    N["rsvp_subject"],
                    [f"<b>{nom_inv}</b> {etat}.{extra}"],
                    bouton=(N["rsvp_see_guests"], f"{config.PUBLIC_BASE_URL}/evenements/{ev.id}"))
                mailer.get_mailer().envoyer(
                    proprietaire.email, N["rsvp_subject"],
                    f"{nom_inv} {etat}.{extra}", html=html)
        except Exception:
            app.logger.exception("Echec notification RSVP")
        # « La Place » (E8) : la table n'est révélée qu'à partir du jour J.
        # Avant, l'invité apprend qu'une place l'attend — pas laquelle. Le
        # scellement est appliqué ici aussi, sinon il suffirait de renvoyer le
        # RSVP pour l'ouvrir en avance.
        import pass_vivant
        tbl = s.get(Table, inv.table_id) if inv.table_id else None
        devoilee = pass_vivant.place_devoilee(ev.date_ceremonie, ev.fuseau)
        return jsonify({"ok": True,
                        # « La Place » (E8) : la table n'est révélée qu'à
                        # partir du jour J — y compris ici, sinon le RSVP
                        # serait une porte dérobée vers le nom de la table.
                        "table": (tbl.nom if tbl else None) if devoilee else None,
                        "table_scellee": bool(tbl) and not devoilee,
                        # « La parole des absents » : au « non », la page ne se
                        # ferme pas — elle propose de laisser un vœu. On le dit
                        # ici pour que le client sache ouvrir cette branche.
                        "peut_benir": reponse == "absent",
                        "benediction": inv.benediction or ""})

    # ---------------------------------------------------------------
    # La parole des absents : le « non » devient une porte, pas un mur.
    # Voir benedictions.py.
    # ---------------------------------------------------------------
    @app.post("/api/rsvp/<evenement_id>/<code>/benediction")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def rsvp_benir(evenement_id, code):
        """L'invité qui ne peut pas venir laisse ses mots.

        Aucun compte, aucune inscription : le lien signé sait déjà qui écrit,
        donc le message arrive nominatif. C'est aussi ce qui rend la
        modération triviale — seul un invité peut écrire.
        """
        import benedictions
        s = db()
        ev = s.get(Evenement, evenement_id)
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code)) if ev else None
        if not ev or not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        data = request.get_json(force=True, silent=True) or {}
        nouveau = benedictions.enregistrer(s, inv, data.get("texte"))

        # Notifie les mariés — mais seulement à la première parole, et jamais
        # si le texte est vide (effacer son mot ne s'annonce pas).
        if nouveau and (inv.benediction or "").strip():
            try:
                proprietaire = s.get(Compte, ev.compte_id)
                if proprietaire:
                    N = notif_i18n.strings(ev.langue)
                    auteur = f"{inv.prenom} {inv.nom}".strip()
                    html = mailer.gabarit_html(
                        N["benediction_subject"],
                        [N["benediction_p1"].format(auteur=auteur)],
                        bouton=(N["benediction_btn"],
                                f"{config.PUBLIC_BASE_URL}/evenements/{ev.id}"))
                    mailer.get_mailer().envoyer(
                        proprietaire.email, N["benediction_subject"],
                        N["benediction_text"].format(auteur=auteur), html=html)
            except Exception:
                app.logger.exception("Echec notification benediction")
        return jsonify({"ok": True, "benediction": inv.benediction or ""})

    @app.get("/api/evenements/<evenement_id>/benedictions")
    @sec.tenant_required
    def lister_benedictions(evenement_id):
        """Les vœux reçus, côté mariés — avec le dénominateur honnête.

        `absents` dit combien de personnes ont décliné : si le nombre est
        proche de zéro, cette fonctionnalité est un poids mort et il faut
        pouvoir le constater plutôt que de l'espérer.
        """
        import benedictions
        s = db()
        recues, absents = benedictions.compter(s, evenement_id)
        return jsonify({"benedictions": benedictions.lister(s, evenement_id),
                        "recues": recues, "absents": absents})

    @app.post("/api/evenements/<evenement_id>/benedictions/<invite_id>/masquer")
    @sec.tenant_required
    def masquer_benediction(evenement_id, invite_id):
        """Masque (ou réaffiche) un mot déplacé — sans jamais l'effacer.

        Même geste que la modération de la galerie : les mariés décident de ce
        qu'on montre, pas de ce qui a été dit.
        """
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.id == invite_id, Invite.evenement_id == evenement_id))
        if not inv:
            return jsonify({"erreur": "Invité introuvable"}), 404
        data = request.get_json(force=True, silent=True) or {}
        inv.benediction_masquee = bool(data.get("masquee", True))
        s.commit()
        return jsonify({"ok": True, "masquee": bool(inv.benediction_masquee)})

    # ---------------------------------------------------------------
    # Plan de table : tables et affectation des invités
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/tables")
    @sec.tenant_required
    def lister_tables(evenement_id):
        s = db()
        tables = s.scalars(select(Table).where(Table.evenement_id == evenement_id)
                           .order_by(Table.ordre, Table.cree_le)).all()
        invs = s.scalars(select(Invite).where(Invite.evenement_id == evenement_id)).all()
        par_table = {}
        for i in invs:
            par_table.setdefault(i.table_id, []).append(
                {"id": i.id, "nom": i.nom, "prenom": i.prenom, "rsvp_nb": i.rsvp_nb})
        return jsonify({
            "tables": [{**t.to_dict(), "invites": par_table.get(t.id, [])} for t in tables],
            "non_places": par_table.get(None, []),
        })

    @app.post("/api/evenements/<evenement_id>/tables")
    @sec.tenant_required
    def creer_table(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        nom = str(data.get("nom", "")).strip()[:80]
        if not nom:
            return jsonify({"erreur": "Nom requis"}), 400
        try:
            capacite = max(1, min(50, int(data.get("capacite", 8))))
        except (TypeError, ValueError):
            capacite = 8
        s = db()
        t = Table(evenement_id=evenement_id, nom=nom, capacite=capacite,
                  ordre=int(data.get("ordre", 0) or 0))
        s.add(t)
        s.commit()
        return jsonify(t.to_dict()), 201

    @app.patch("/api/evenements/<evenement_id>/tables/<table_id>")
    @sec.tenant_required
    def modifier_table(evenement_id, table_id):
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        t = s.scalar(select(Table).where(Table.id == table_id,
                                         Table.evenement_id == evenement_id))
        if not t:
            return jsonify({"erreur": "Table introuvable"}), 404
        if "nom" in data:
            nom = str(data["nom"]).strip()[:80]
            if nom:
                t.nom = nom
        if "capacite" in data:
            try:
                t.capacite = max(1, min(50, int(data["capacite"])))
            except (TypeError, ValueError):
                pass
        if "ordre" in data:
            try:
                t.ordre = int(data["ordre"])
            except (TypeError, ValueError):
                pass
        s.commit()
        return jsonify(t.to_dict())

    @app.delete("/api/evenements/<evenement_id>/tables/<table_id>")
    @sec.tenant_required
    def supprimer_table(evenement_id, table_id):
        s = db()
        t = s.scalar(select(Table).where(Table.id == table_id,
                                         Table.evenement_id == evenement_id))
        if not t:
            return jsonify({"erreur": "Table introuvable"}), 404
        # Détache les invités placés à cette table avant de la supprimer.
        for i in s.scalars(select(Invite).where(Invite.table_id == table_id)).all():
            i.table_id = None
        s.delete(t)
        s.commit()
        return jsonify({"ok": True})

    @app.post("/api/evenements/<evenement_id>/invites/<invite_id>/table")
    @sec.tenant_required
    def affecter_table(evenement_id, invite_id):
        data = request.get_json(force=True, silent=True) or {}
        table_id = data.get("table_id") or None
        s = db()
        inv = s.scalar(select(Invite).where(Invite.id == invite_id,
                                            Invite.evenement_id == evenement_id))
        if not inv:
            return jsonify({"erreur": "Invité introuvable"}), 404
        if table_id is not None:
            t = s.scalar(select(Table).where(Table.id == table_id,
                                             Table.evenement_id == evenement_id))
            if not t:
                return jsonify({"erreur": "Table introuvable"}), 404
        inv.table_id = table_id
        s.commit()
        return jsonify({"ok": True, "table_id": inv.table_id})

    # ---------------------------------------------------------------
    # Relances : invités sans réponse + lien personnel pour les relancer
    # ---------------------------------------------------------------
    @app.get("/api/evenements/<evenement_id>/relances")
    @sec.tenant_required
    def relances(evenement_id):
        s = db()
        invs = s.scalars(select(Invite).where(
            Invite.evenement_id == evenement_id,
            (Invite.rsvp_reponse == "") | (Invite.rsvp_reponse.is_(None)),
        )).all()
        base = config.PUBLIC_BASE_URL
        evd = g.evenement.to_dict()
        titre = types_evenement.titre_evenement(evd)
        sortie = []
        for i in invs:
            lien = f"{base}/e/{evenement_id}/{i.code}"
            prenom = i.prenom or i.nom
            message = (f"Bonjour {prenom}, vous êtes convié(e) à {titre}. "
                       f"Ouvrez votre invitation et confirmez votre présence ici : {lien}")
            sortie.append({
                "id": i.id, "nom": i.nom, "prenom": i.prenom,
                "telephone": i.telephone, "code": i.code,
                "lien_rsvp": lien, "message": message,
            })
        return jsonify({"sans_reponse": len(sortie), "invites": sortie})

    # ---------------------------------------------------------------
    # Page publique de l'événement (vitrine partageable, sans jeton)
    # Regroupe : identité, programme, lieux, mot des hôtes, galerie.
    # ---------------------------------------------------------------
    @app.get("/api/public/evenement/<evenement_id>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def public_evenement(evenement_id):
        s = db()
        ev = s.get(Evenement, evenement_id)
        if not ev:
            return jsonify({"erreur": "Événement introuvable"}), 404
        evd = ev.to_dict()
        # N5 : interrupteur organisateur — galerie coupée = masquée partout.
        galerie_ouverte = ev.galerie_active is None or bool(ev.galerie_active)
        # Nombre de photos déjà partagées (pour afficher/masquer la galerie).
        try:
            nb_photos = len([
                k for k in storage.get_storage().lister_prefix(f"{evenement_id}/galerie/")
                if k.lower().endswith(".jpg")
            ]) if galerie_ouverte else 0
        except Exception:
            nb_photos = 0
        return jsonify({
            "id": ev.id,
            "type": ev.type,
            "titre": types_evenement.titre_evenement(evd),
            "sous_titre": ev.sous_titre,
            "date": ev.date_ceremonie,
            "heure": ev.heure_ceremonie,
            "lieu_ceremonie": ev.lieu_ceremonie,
            "lieu_reception": ev.lieu_reception,
            "mot_hotes": types_evenement.phrase_publique(ev.type),
            "message": ev.message_verso,
            "couleur_primaire": ev.couleur_primaire,
            "couleur_secondaire": ev.couleur_secondaire,
            "theme_id": ev.theme_id,
            "motif": types_evenement.motif(ev.type),
            "galerie_active": galerie_ouverte and nb_photos > 0,
            "nb_photos": nb_photos,
            "cagnotte_active": bool(ev.cagnotte_active),
        })

    @app.get("/api/public/evenement/<evenement_id>/invite/<code>/apercu")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def public_invite_apercu(evenement_id, code):
        """Invitation/QR d'un invité, servie publiquement (capability = connaître le code)."""
        s = db()
        inv = s.scalar(select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code))
        if not inv:
            return jsonify({"erreur": "Invitation introuvable"}), 404
        data = storage.get_storage().read(f"{evenement_id}/{code}/apercu.png")
        if data is None:
            return jsonify({"erreur": "Invitation pas encore générée"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/png")

    @app.get("/api/public/evenement/<evenement_id>/cover")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def public_cover(evenement_id):
        """Photo de l'événement servie publiquement (pour l'aperçu de partage)."""
        data = storage.get_storage().read(f"{evenement_id}/photo.jpg")
        if data is None:
            return jsonify({"erreur": "Aucune image"}), 404
        return send_file(_io.BytesIO(data), mimetype="image/jpeg")

    @app.get("/api/og/<evenement_id>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def og_evenement(evenement_id):
        """Page HTML avec métadonnées Open Graph (servie aux robots des réseaux sociaux)."""
        from flask import Response
        import html as _html
        s = db()
        ev = s.get(Evenement, evenement_id)
        base = config.PUBLIC_BASE_URL
        if not ev:
            return Response(status=404)
        evd = ev.to_dict()
        titre = types_evenement.titre_evenement(evd)
        bouts = [b for b in (ev.date_ceremonie, ev.heure_ceremonie, ev.lieu_ceremonie) if b]
        desc = " · ".join(bouts) or "Vous êtes convié(e). Confirmez votre présence."
        a = lambda t: _html.escape(str(t or ""), quote=True)
        img = ""
        if storage.get_storage().read(f"{evenement_id}/photo.jpg") is not None:
            img = (f'<meta property="og:image" content="{base}/api/public/evenement/{evenement_id}/cover">')
        carte = "summary_large_image" if img else "summary"
        page = (
            f'<!doctype html><html lang="fr"><head><meta charset="utf-8">'
            f'<title>{a(titre)}</title>'
            f'<meta property="og:type" content="website">'
            f'<meta property="og:site_name" content="Convivio">'
            f'<meta property="og:title" content="{a(titre)}">'
            f'<meta property="og:description" content="{a(desc)}">'
            f'<meta property="og:url" content="{base}/e/{evenement_id}">'
            f'{img}'
            f'<meta name="twitter:card" content="{carte}">'
            f'<meta http-equiv="refresh" content="0; url=/e/{evenement_id}">'
            f'</head><body>Redirection…</body></html>'
        )
        return Response(page, mimetype="text/html")

    # ---------------------------------------------------------------
    # Cagnotte : contributions financières des invités (mobile money)
    # ---------------------------------------------------------------
    def _cagnotte_resume(s, ev, public=True):
        contribs = s.scalars(select(Contribution).where(
            Contribution.evenement_id == ev.id,
            Contribution.statut == "reussi").order_by(Contribution.cree_le.desc())).all()
        total = sum(float(c.montant or 0) for c in contribs)
        total_frais = sum(float(c.frais or 0) for c in contribs)
        resume = {
            "active": bool(ev.cagnotte_active),
            "titre": ev.cagnotte_titre or "Cagnotte",
            "message": ev.cagnotte_message,
            "objectif": float(ev.cagnotte_objectif or 0),
            "devise": (ev.devise or config.DEVISE).upper(),
            "total": total,
            "nb_contributions": len(contribs),
            "contributions": [c.to_dict(public=public) for c in contribs],
        }
        if not public:
            # Le décompte n'est montré qu'aux mariés. Publiquement, on affiche
            # le geste (ce qui a été donné), pas la plomberie bancaire.
            resume["frais"] = round(total_frais, 2)
            resume["net"] = round(total - total_frais, 2)
            resume["frais_donateur"] = bool(ev.cagnotte_frais_donateur)
        return resume

    @app.get("/api/cagnotte/<evenement_id>")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def cagnotte_publique(evenement_id):
        s = db()
        ev = s.get(Evenement, evenement_id)
        if not ev or not ev.cagnotte_active:
            return jsonify({"erreur": "Cagnotte indisponible"}), 404
        return jsonify(_cagnotte_resume(s, ev, public=True))

    @app.get("/api/cagnotte/<evenement_id>/decompte")
    @limiter.limit(config.RATE_LIMIT_SCAN)
    def cagnotte_decompte(evenement_id):
        """Le décompte d'un montant, AVANT de payer.

        Le donateur doit voir exactement ce qu'il va payer et ce que les mariés
        vont toucher, sur le même écran, avant de cliquer. Un écart découvert
        sur un relevé bancaire est une trahison, même de quatre dollars.

        C'est une simple estimation : la valeur qui fait foi est recalculée à
        la contribution. Les deux passent par `frais.decompte`, donc elles ne
        peuvent pas diverger.
        """
        import frais as _frais
        s = db()
        ev = s.get(Evenement, evenement_id)
        if not ev or not ev.cagnotte_active:
            return jsonify({"erreur": "Cagnotte indisponible"}), 404
        devise = (ev.devise or config.DEVISE).upper()
        frais_donateur = bool(ev.cagnotte_frais_donateur)
        try:
            montant = float(request.args.get("montant", 0))
        except (TypeError, ValueError):
            montant = 0
        mini = _frais.minimum(devise, frais_donateur)
        if montant < mini:
            return jsonify({"minimum": mini, "devise": devise,
                            "frais_donateur": frais_donateur}), 200
        try:
            d = _frais.decompte(montant, devise, frais_donateur)
        except ValueError:
            return jsonify({"erreur": "Contribution indisponible"}), 503
        return jsonify({**d, "minimum": mini})

    @app.post("/api/cagnotte/<evenement_id>/contribuer")
    @limiter.limit(config.RATE_LIMIT_AUTH)
    def cagnotte_contribuer(evenement_id):
        data = request.get_json(force=True, silent=True) or {}
        s = db()
        ev = s.get(Evenement, evenement_id)
        if not ev or not ev.cagnotte_active:
            return jsonify({"erreur": "Cagnotte indisponible"}), 404
        import frais as _frais
        try:
            montant = float(data.get("montant", 0))
        except (TypeError, ValueError):
            montant = 0
        devise = (ev.devise or config.DEVISE).upper()
        # La politique de frais vient de l'ÉVÉNEMENT, jamais de la requête :
        # un donateur ne décide pas qui paie les frais.
        frais_donateur = bool(ev.cagnotte_frais_donateur)
        minimum = _frais.minimum(devise, frais_donateur)
        if montant < minimum:
            return jsonify({"erreur": f"Montant invalide (minimum {minimum:g})"}), 400

        # Décompte calculé CÔTÉ SERVEUR. Le client affiche une estimation pour
        # que le donateur sache ce qu'il paie, mais c'est cette valeur-ci qui
        # est débitée — sinon n'importe qui règle son propre prix.
        try:
            d = _frais.decompte(montant, devise, frais_donateur)
        except ValueError as e:
            app.logger.error("Configuration de frais invalide : %s", e)
            return jsonify({"erreur": "Contribution indisponible"}), 503

        donateur = str(data.get("donateur", "")).strip()[:120]
        message = str(data.get("message", "")).strip()[:300]
        ref = payments.nouvelle_reference()
        c = Contribution(evenement_id=evenement_id, donateur=donateur, message=message,
                         montant=d["paye"], frais=d["frais"],
                         frais_donateur=frais_donateur,
                         devise=devise, ref_externe=ref,
                         statut="en_attente")
        s.add(c)
        s.commit()
        try:
            init = payments.get_provider(devise).creer_paiement(
                montant=d["paye"], devise=devise, ref=ref,
                description=f"Cagnotte - {types_evenement.titre_evenement(ev.to_dict())}",
                return_url=f"{config.PUBLIC_BASE_URL}/paiement/retour",
                notify_url=f"{config.PUBLIC_BASE_URL}/api/paiement/webhook",
            )
        except Exception as e:
            c.statut = "echoue"
            s.commit()
            app.logger.exception("Echec initialisation contribution")
            return jsonify({"erreur": f"Initialisation impossible : {e}"}), 502
        # Le décompte voyage avec la réponse : le client peut vérifier que ce
        # qu'on lui a annoncé est bien ce qui sera débité.
        return jsonify({"url_paiement": init["url"], "ref": ref, "decompte": d})

    @app.get("/api/evenements/<evenement_id>/cagnotte")
    @sec.tenant_required
    def cagnotte_suivi(evenement_id):
        return jsonify(_cagnotte_resume(db(), g.evenement, public=False))

    # Gestionnaire global : renvoie le message d'erreur réel (diagnostic).
    from werkzeug.exceptions import HTTPException

    @app.errorhandler(Exception)
    def _erreur_non_geree(e):
        if isinstance(e, HTTPException):
            return e
        # Clé de stockage refusée (traversée, antislash, chemin absolu) : c'est
        # une requête malformée, pas une panne. On répond 404 comme pour un
        # fichier absent — un attaquant n'apprend rien de la différence.
        if isinstance(e, storage.CleInvalide):
            app.logger.warning("Cle de stockage refusee")
            return jsonify({"erreur": "Introuvable"}), 404
        get_session().rollback()
        app.logger.exception("Erreur non gérée")
        # En production : message générique (ne pas exposer les détails internes).
        # En dev/test : on renvoie le détail pour faciliter le débogage.
        if config.ENV == "production":
            return jsonify({"erreur": "Une erreur interne est survenue."}), 500
        return jsonify({"erreur": str(e), "type": type(e).__name__}), 500

    return app


def _appliquer_paiement_reussi(s, p):
    """Marque un paiement de plan comme réussi : débloque l'événement + reçu e-mail."""
    p.statut = "reussi"
    ev = s.get(Evenement, p.evenement_id)
    plan = p.plan if p.plan in config.QUOTAS else "essentiel"
    if ev:
        ev.statut_paiement = "paye"
        ev.plan = plan
        ev.quota_invites = config.QUOTAS[plan]
    s.commit()
    try:
        proprietaire = s.get(Compte, ev.compte_id) if ev else None
        if proprietaire:
            N = notif_i18n.strings(ev.langue if ev else "fr")
            montant = f"{float(p.montant):.0f}"
            corps = N["pay_text"].format(plan=ev.plan, montant=montant, devise=p.devise)
            html = mailer.gabarit_html(
                N["pay_title"],
                [N["pay_p1"].format(plan=ev.plan, montant=montant, devise=p.devise),
                 N["pay_p2"]],
                bouton=(N["pay_open"], f"{config.PUBLIC_BASE_URL}/evenements/{ev.id}"))
            mailer.get_mailer().envoyer(
                proprietaire.email, N["pay_subject"], corps, html=html)
    except Exception:
        logging.getLogger(__name__).exception("Echec envoi reçu de paiement")


def _webhook_contribution(s, c, ref):
    """Traite le callback d'agrégateur pour une contribution à la cagnotte."""
    if c.statut == "reussi":
        return jsonify({"recu": True, "statut": "reussi", "deja_traite": True})
    verif = payments.get_provider(c.devise).verifier_paiement(ref)
    c.statut = verif["statut"]
    s.commit()
    if verif["statut"] == "reussi":
        try:
            ev = s.get(Evenement, c.evenement_id)
            proprietaire = s.get(Compte, ev.compte_id) if ev else None
            if proprietaire:
                N = notif_i18n.strings(ev.langue if ev else "fr")
                don = c.donateur or N["contrib_anon"]
                montant = f"{float(c.montant):.0f}"
                corps = N["contrib_text"].format(don=don, montant=montant, devise=c.devise)
                html = mailer.gabarit_html(
                    N["contrib_title"],
                    [N["contrib_p1"].format(don=don, montant=montant, devise=c.devise)]
                    + ([f"« {c.message} »"] if c.message else [])
                    + [N["contrib_thanks"]],
                    bouton=(N["contrib_see"], f"{config.PUBLIC_BASE_URL}/evenements/{c.evenement_id}"))
                mailer.get_mailer().envoyer(
                    proprietaire.email, N["contrib_subject"],
                    corps, html=html)
        except Exception:
            logging.getLogger(__name__).exception("Echec notification contribution")
    return jsonify({"recu": True, "statut": c.statut})


def _normaliser_questions(brut):
    """Valide/normalise la liste de questions RSVP envoyée par l'organisateur.

    Chaque question : {id, label, type ("texte"|"choix"), options:[...]}.
    On ignore les entrées sans label et on borne le nombre de questions/options.
    """
    import uuid as _uuid
    if not isinstance(brut, list):
        return []
    out = []
    for q in brut[:10]:  # 10 questions max
        if not isinstance(q, dict):
            continue
        label = str(q.get("label", "")).strip()[:120]
        if not label:
            continue
        typ = q.get("type") if q.get("type") in ("texte", "choix") else "texte"
        options = []
        if typ == "choix":
            options = [str(o).strip()[:80] for o in (q.get("options") or []) if str(o).strip()][:12]
            if not options:
                typ = "texte"  # un choix sans option retombe en texte libre
        out.append({
            "id": str(q.get("id") or _uuid.uuid4().hex[:8]),
            "label": label, "type": typ, "options": options,
        })
    return out


def _filtrer_extra(brut, questions):
    """Ne conserve que les réponses correspondant à des questions définies."""
    if not isinstance(brut, dict):
        return {}
    ids = {q["id"] for q in questions}
    return {k: str(v)[:300] for k, v in brut.items() if k in ids}


def _chemin_photo(evenement_id):
    """Chemin de la photo televersee pour l'evenement, ou None."""
    import os
    p = os.path.join(config.STORAGE_DIR, evenement_id, "photo.jpg")
    return p if os.path.exists(p) else None


def _code_auto(session, evenement_id):
    """Genere un code court unique au sein de l'evenement."""
    import secrets as _s
    from sqlalchemy import select as _select
    for _ in range(20):
        code = _s.token_hex(4)
        existe = session.scalar(_select(Invite).where(
            Invite.evenement_id == evenement_id, Invite.code == code))
        if not existe:
            return code
    return _s.token_hex(8)


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=(config.ENV == "development"))
