"""
Configuration centrale du backend multi-tenant.

PRINCIPE DE SECURITE (Sprint 0) :
  Aucun secret n'est code en dur ici. Tout vient des variables
  d'environnement. En developpement, des valeurs de repli sont
  utilisees UNIQUEMENT si l'environnement ne fournit rien.
"""

import os
import secrets


def _env(cle: str, defaut: str = None, requis_en_prod: bool = False) -> str:
    val = os.environ.get(cle, defaut)
    if requis_en_prod and ENV == "production" and not os.environ.get(cle):
        raise RuntimeError(
            f"Variable d'environnement obligatoire manquante en production : {cle}"
        )
    return val


# Environnement : "development" | "test" | "production"
ENV = os.environ.get("APP_ENV", "development")

# --- Base de donnees ---
# En production : URL PostgreSQL fournie par l'hebergeur (Render).
# En dev/test : repli SQLite local pour pouvoir lancer sans serveur PG.
DATABASE_URL = _env(
    "DATABASE_URL",
    defaut="sqlite:///./dev_multitenant.db",
    requis_en_prod=True,
)
# SQLAlchemy attend "postgresql+psycopg://" pour psycopg v3
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# --- Cle de signature des jetons de session (JWT-like) ---
# A NE PAS confondre avec les cles HMAC des QR (une par evenement, en base).
SECRET_KEY = _env("APP_SECRET_KEY", defaut=secrets.token_hex(32), requis_en_prod=True)

# Duree de validite d'un jeton d'authentification (secondes)
TOKEN_TTL = int(os.environ.get("APP_TOKEN_TTL", "86400"))  # 24 h
# Duree de validite d'un lien de reinitialisation de mot de passe (secondes)
TOKEN_RESET_TTL = int(os.environ.get("APP_TOKEN_RESET_TTL", "3600"))  # 1 h
# Jeton de scanner délégué (accès par PIN, limité au pointage d'un événement).
TOKEN_SCANNER_TTL = int(os.environ.get("APP_TOKEN_SCANNER_TTL", "57600"))  # 16 h (la journée J)

# --- E-mail transactionnel ---
# "console" (dev : affiche dans les logs) ou "smtp" (production).
MAIL_BACKEND = os.environ.get("MAIL_BACKEND", "console")
MAIL_FROM = os.environ.get("MAIL_FROM", "no-reply@convivio.app")
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_TLS = os.environ.get("SMTP_TLS", "true").lower() == "true"
# Brevo via API HTTP (port 443, non bloqué par les hébergeurs). Prioritaire si défini.
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")

# --- Observabilité (Sentry) ---
SENTRY_DSN = os.environ.get("SENTRY_DSN", "")

# --- Paiement (CinetPay) ---
CINETPAY_API_KEY = _env("CINETPAY_API_KEY", defaut="")
CINETPAY_SITE_ID = _env("CINETPAY_SITE_ID", defaut="")
CINETPAY_BASE_URL = os.environ.get(
    "CINETPAY_BASE_URL", "https://api-checkout.cinetpay.com/v2"
)
# URL publique du backend (pour les callbacks de paiement)
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://localhost:5000")

# --- Paiement (Stripe : Canada / international, cartes) ---
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
# PAY-01 : si Stripe est actif en production, le secret de webhook est
# obligatoire — sans lui, le webhook accepterait des evenements non signes
# (n'importe qui pourrait "confirmer" un paiement).
if ENV == "production" and STRIPE_SECRET_KEY and not STRIPE_WEBHOOK_SECRET:
    raise RuntimeError(
        "STRIPE_WEBHOOK_SECRET est obligatoire en production quand STRIPE_SECRET_KEY "
        "est defini (Dashboard Stripe -> Developpeurs -> Webhooks -> Signing secret)."
    )
STRIPE_BASE_URL = os.environ.get("STRIPE_BASE_URL", "https://api.stripe.com/v1")
# Abonnement « Agence » : identifiants de prix Stripe (créés dans le dashboard Stripe).
STRIPE_PRICE_MOIS = os.environ.get("STRIPE_PRICE_MOIS", "")
STRIPE_PRICE_AN = os.environ.get("STRIPE_PRICE_AN", "")

# Devises traitées par Stripe (les autres, ex. XOF, passent par CinetPay).
DEVISES_STRIPE = set(
    d.strip().upper() for d in
    os.environ.get("DEVISES_STRIPE", "CAD,USD,EUR").split(",") if d.strip()
)
# Devises « zéro décimale » (le montant est déjà dans la plus petite unité).
DEVISES_ZERO_DECIMALE = {"XOF", "XAF", "JPY", "KRW", "CLP", "VND", "GNF"}

# --- Securite ---
# Origines autorisees pour le CORS. En dev : "*" (tout). En prod : la/les
# URL(s) du front, separees par des virgules (ex. "https://app.mondomaine.com").
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")
# Taille maximale des fichiers televerses (photo, import) en octets.
MAX_UPLOAD = int(os.environ.get("MAX_UPLOAD", str(12 * 1024 * 1024)))  # 12 Mo
# Limites de debit (rate limiting) configurables.
RATE_LIMIT_DEFAUT = os.environ.get("RATE_LIMIT_DEFAUT", "1200 per hour")
RATE_LIMIT_AUTH = os.environ.get("RATE_LIMIT_AUTH", "10 per minute")
RATE_LIMIT_SCAN = os.environ.get("RATE_LIMIT_SCAN", "120 per minute")
# Battement quasi-live de la galerie (endpoint /pouls) : lecture triviale de
# compteurs, sondée toutes les ~3 s. Limite généreuse — plusieurs invités
# derrière le même Wi-Fi de salle partagent une IP publique.
RATE_LIMIT_POULS = os.environ.get("RATE_LIMIT_POULS", "1000 per minute")

# SECU : les endpoints qui ÉCRIVENT des octets coûtent bien plus cher qu'une
# lecture (CPU de ré-encodage Pillow, stockage, egress). RATE_LIMIT_SCAN
# (120/min) est taillé pour le scan à la porte — un geste de lecture, répété
# vite. L'appliquer à un upload laisse un lien fuité brûler un quota entier en
# quelques minutes. Limite dédiée, volontairement plus basse.
RATE_LIMIT_UPLOAD = os.environ.get("RATE_LIMIT_UPLOAD", "30 per minute")

# SECU : /api/scan/<ev>/codes renvoie TOUS les codes d'invités (nécessaire au
# mode hors-ligne). C'est le seul endpoint qui livre un jeu de données complet.
# L'agent l'appelle une fois en début de soirée, pas cent : une limite basse ne
# gêne personne et transforme une fuite de jeton en nuisance bornée.
RATE_LIMIT_CODES = os.environ.get("RATE_LIMIT_CODES", "10 per minute")

# SECU : l'aperçu du studio est l'endpoint le plus cher du produit. Un appel =
# un rendu Node complet (fabric, polices, images décodées) + un tampon Pillow.
# Ce n'est pas une lecture, c'est un calcul, et il est déclenché par une seule
# requête authentifiée. Limite dédiée, calée sur l'usage réel d'un éditeur :
# on regarde un aperçu, on modifie, on regarde à nouveau — pas dix fois par
# seconde. Voir ADR-004 §12 : la génération de masse ne passera JAMAIS par là,
# elle attend le worker.
RATE_LIMIT_APERCU = os.environ.get("RATE_LIMIT_APERCU", "20 per minute")
# Stockage partagé des compteurs de rate limiting (Redis en prod multi-workers).
RATE_LIMIT_STORAGE_URI = os.environ.get("RATE_LIMIT_STORAGE_URI", "")
# ARCH-02 : en production multi-workers, un stockage mémoire par worker rend
# les limites (anti-bruteforce) N fois trop laxistes. Redis est donc requis.
# Échappatoire explicite pour un déploiement mono-worker : ALLOW_MEMORY_RATE_LIMIT=1.
if ENV == "production" and not RATE_LIMIT_STORAGE_URI \
        and os.environ.get("ALLOW_MEMORY_RATE_LIMIT", "") != "1":
    raise RuntimeError(
        "RATE_LIMIT_STORAGE_URI est obligatoire en production (ex. redis://redis:6379). "
        "Pour un déploiement mono-worker assumé, définir ALLOW_MEMORY_RATE_LIMIT=1."
    )
# Nombre maximal de photos dans la galerie publique d'un événement (SEC-04) :
# borne l'espace disque qu'un tiers peut consommer via l'endpoint public.
GALERIE_MAX_PHOTOS = int(os.environ.get("GALERIE_MAX_PHOTOS", "500"))

# --- Purge RGPD post-événement (LEG-01 / N4) ---
# Durées de conservation après la date de l'événement, en mois.
# Invités (liste, RSVP, pointage) : 6 mois — minimisation des données.
# Photos de galerie : 13 mois — couvre la relance anniversaire J+365 (ADR-003) ;
# l'organisateur peut les supprimer avant via l'interrupteur galerie (N5).
PURGE_INVITES_MOIS = int(os.environ.get("PURGE_INVITES_MOIS", "6"))
PURGE_PHOTOS_MOIS = int(os.environ.get("PURGE_PHOTOS_MOIS", "13"))
# Avertissement envoyé à l'organisateur N jours avant la purge des invités.
PURGE_AVERTISSEMENT_JOURS = int(os.environ.get("PURGE_AVERTISSEMENT_JOURS", "14"))

# --- Mur de Souvenirs (ADR-003, branche exploration — Phase 1) ---
# Feature flag : 0 = comportement historique inchangé (défaut), 1 = actif.
MUR_SOUVENIRS_ACTIF = os.environ.get("MUR_SOUVENIRS_ACTIF", "0") == "1"
# Dédoublonnage : distance de Hamming max entre deux dHash 64 bits pour
# considérer deux photos comme une même rafale (0 = identiques, 64 = opposées).
PHASH_SEUIL_HAMMING = int(os.environ.get("PHASH_SEUIL_HAMMING", "10"))
# Relance anniversaire : fenêtre de rattrapage bornée (jours après J+365).
RELANCE_ANNIV_FENETRE_JOURS = int(os.environ.get("RELANCE_ANNIV_FENETRE_JOURS", "7"))

# --- Mur de Souvenirs Phase 2 : livre photo (E5) ---
# Prix de vente par devise (voir Analyse_marge_livre_photo.xlsx). Les devises
# absentes (ex. XOF) = livre non proposé (expédition print non viable en V1).
LIVRE_PRIX = {
    "CAD": int(os.environ.get("LIVRE_PRIX_CAD", "89")),
    "USD": int(os.environ.get("LIVRE_PRIX_USD", "69")),
    "EUR": int(os.environ.get("LIVRE_PRIX_EUR", "59")),
}
LIVRE_NB_PHOTOS = int(os.environ.get("LIVRE_NB_PHOTOS", "50"))     # sélection max
LIVRE_MIN_PHOTOS = int(os.environ.get("LIVRE_MIN_PHOTOS", "10"))   # seuil de proposition
LIVRE_JOURS_APRES = int(os.environ.get("LIVRE_JOURS_APRES", "7"))  # proposition à J+7
LIVRE_FENETRE_JOURS = int(os.environ.get("LIVRE_FENETRE_JOURS", "14"))  # rattrapage borné
# Partenaire print-on-demand (Gelato). Vide = fournisseur factice hors prod.
GELATO_API_KEY = os.environ.get("GELATO_API_KEY", "")
# Identifiant produit Gelato du livre. Le format carré 21×21 N'EXISTE PAS au
# catalogue Gelato (vérifié par devis le 2026-07-21) : le carré relié le plus
# proche est le 20×20 cm (8×8"). Production réelle 60 p. : ~24,31 CAD.
# UID configurable pour changer de format sans toucher au code.
LIVRE_GELATO_UID = os.environ.get(
    "LIVRE_GELATO_UID",
    "photobooks-hardcover_pf_200x200-mm-8x8-inch_pt_170-gsm-65lb-coated-silk"
    "_cl_4-4_ccl_4-4_bt_glued-left_ct_matt-lamination_prt_1-0"
    "_cpt_130-gsm-65-lb-cover-coated-silk_ver")
# Côté du livre en mm (doit correspondre au format du produit ci-dessus).
LIVRE_COTE_MM = int(os.environ.get("LIVRE_COTE_MM", "200"))
# Coût de production observé au devis Gelato du 2026-08-04 : 24,31 CAD pour
# 60 pages en 20×20. Sert au garde-fou de marge du checkout, qui refuse une
# commande dont l'expédition mangerait tout le bénéfice.
#
# ⚠ Cette valeur est en CAD et n'est PAS convertie. Tant que le livre ne se
# vend qu'en CAD/USD/EUR à des prix proches, l'approximation reste du bon côté
# (elle surestime le coût pour l'EUR, donc protège). À reprendre le jour où
# les écarts de change deviennent significatifs.
LIVRE_COUT_PRODUCTION = float(os.environ.get("LIVRE_COUT_PRODUCTION", "24.31"))

# --- Mur de Souvenirs Phase 3 : interactions + filtre qualité ---
# Likes/commentaires (endpoints publics — plafonds anti-abus).
COMMENTAIRE_MAX_CAR = int(os.environ.get("COMMENTAIRE_MAX_CAR", "280"))
COMMENTAIRES_MAX_PAR_PHOTO = int(os.environ.get("COMMENTAIRES_MAX_PAR_PHOTO", "100"))
# Poids de l'engagement dans le tri « Héritage » (0..1 ; le reste = netteté).
HERITAGE_POIDS_ENGAGEMENT = float(os.environ.get("HERITAGE_POIDS_ENGAGEMENT", "0.5"))
# Rejet automatique des photos trop floues (variance de contours < seuil).
# 0 = désactivé (défaut) — à calibrer sur des données réelles avant activation.
NETTETE_MIN = float(os.environ.get("NETTETE_MIN", "0"))
# Modération d'images (NSFW) : "" = désactivée, "fake" = factice (dev/test).
# Un adaptateur réel (API tierce) se branchera dans moderation_provider.py.
MODERATION_IMAGES = os.environ.get("MODERATION_IMAGES", "")

# Nombre de signalements distincts avant masquage automatique d'une photo.
#
# Seuil BAS assumé, à cause de l'asymétrie des deux erreurs possibles :
# masquer à tort est RÉVERSIBLE (l'organisateur est prévenu et rétablit d'un
# geste, quelques heures d'absence) ; laisser une photo ignoble pendant la
# réception ne se répare pas. Trois invités qui signalent la même photo,
# indépendamment, pendant une noce, ne se trompent presque jamais tous les
# trois.
SIGNALEMENTS_MASQUAGE = int(os.environ.get("SIGNALEMENTS_MASQUAGE", "3"))

# --- Stockage des invitations generees ---
# En production : monter un volume persistant ou utiliser un bucket objet (S3/R2).
STORAGE_DIR = os.environ.get(
    "STORAGE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage")
)
# Backend de stockage : "local" (disque, dev) ou "s3" (S3 / Cloudflare R2, prod).
STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local")
S3_BUCKET = os.environ.get("S3_BUCKET", "")
S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "")   # ex. https://<id>.r2.cloudflarestorage.com
S3_REGION = os.environ.get("S3_REGION", "auto")
S3_ACCESS_KEY = os.environ.get("S3_ACCESS_KEY", "")
S3_SECRET_KEY = os.environ.get("S3_SECRET_KEY", "")
# Pas de photo par defaut : chaque evenement televerse la sienne
# (POST /api/evenements/<id>/photo). La generation fonctionne meme sans photo.

# --- Tarifs ---
# DEVISE = devise par défaut d'un nouvel événement (l'organisateur peut la changer).
DEVISE = os.environ.get("DEVISE", "CAD")
QUOTAS = {"gratuit": 25, "essentiel": 150, "prestige": 100000}
# Prix des plans par devise. XOF (FCFA) et CAD (dollars) ; étendre au besoin.
TARIFS_PAR_DEVISE = {
    "XOF": {
        "gratuit": 0,
        "essentiel": int(os.environ.get("PRIX_ESSENTIEL", "20000")),
        "prestige": int(os.environ.get("PRIX_PRESTIGE", "49000")),
    },
    "CAD": {
        "gratuit": 0,
        "essentiel": int(os.environ.get("PRIX_ESSENTIEL_CAD", "39")),
        "prestige": int(os.environ.get("PRIX_PRESTIGE_CAD", "99")),
    },
}
# Compatibilité : TARIFS = tarifs de la devise par défaut.
TARIFS = {
    plan: {"prix": TARIFS_PAR_DEVISE.get(DEVISE, TARIFS_PAR_DEVISE["XOF"])[plan],
           "quota_invites": QUOTAS[plan]}
    for plan in QUOTAS
}


def tarif(plan: str, devise: str = None) -> int:
    """Prix d'un plan dans la devise demandée (repli sur la devise par défaut)."""
    devise = (devise or DEVISE).upper()
    table = TARIFS_PAR_DEVISE.get(devise) or TARIFS_PAR_DEVISE.get(DEVISE) or TARIFS_PAR_DEVISE["XOF"]
    return int(table.get(plan, 0))


def cle_hmac_nouvelle() -> str:
    """Genere une cle HMAC unique (256 bits) pour un nouvel evenement."""
    return secrets.token_hex(32)


# ---------------------------------------------------------------------------
# Le carton d'honneur (idée du 2026-07-27) — vente INERTE par défaut.
#
# Deux verrous hors du code, tant qu'ils tiennent la fonction ne s'allume pas :
#   1. la marge, à chiffrer par un devis Gelato réel (20 exemplaires TOUS
#      DIFFÉRENTS, pas 20 fois la même carte) — voir devis_gelato.py ;
#   2. le verdict du pilote BIZ-01 (fin août).
#
# Aucun prix par défaut, volontairement : un prix inventé qui traîne dans un
# fichier de configuration finit toujours par être facturé à quelqu'un.
# ---------------------------------------------------------------------------
CARTON_ACTIF = os.environ.get("CARTON_ACTIF", "0") == "1"

# UID produit chez l'imprimeur (carte nominative). À renseigner avec le devis.
CARTON_GELATO_UID = os.environ.get("CARTON_GELATO_UID", "")

# Prix UNITAIRE par devise. Vide = pas de vente possible (cf. carton_prix).
CARTON_PRIX = {
    "CAD": float(os.environ.get("CARTON_PRIX_CAD", "0") or 0),
    "EUR": float(os.environ.get("CARTON_PRIX_EUR", "0") or 0),
    "USD": float(os.environ.get("CARTON_PRIX_USD", "0") or 0),
}


def carton_prix(devise=None):
    """Prix unitaire dans la devise, ou 0 s'il n'est pas configuré.

    0 n'est pas « gratuit » : c'est « pas à vendre ». `carton_honneur.disponible()`
    s'en sert pour garder le bouton éteint.
    """
    return float(CARTON_PRIX.get((devise or DEVISE).upper(), 0) or 0)


# Destinataire du digest ops (pré-vol J-2, veille_jour_j.py). Vide = pas
# d'envoi. À cette échelle, un e-mail à soi-même suffit : pas de PagerDuty,
# pas de Grafana — payer un superviseur pour un VPS et onze événements serait
# la dépendance gratuite que la charte interdit.
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "")


# ---------------------------------------------------------------------------
# Livraison professionnelle (« Celui qui revient samedi prochain », 31/07).
#
# Éteinte par défaut. Deux verrous hors du code :
#   1. le verdict BIZ-01, ET un signal venu des professionnels eux-mêmes —
#      c'est la seule idée du vivier qui exige le oui d'un tiers qui n'est pas
#      notre client ;
#   2. la position juridique du prestataire, écrite et validée
#      (docs/POSITION_PRESTATAIRE.md) AVANT le premier dépôt.
#
# C'est aussi la première fonction du produit à avoir un vrai coût marginal
# (stockage + egress R2) : LIVRAISON_MAX_PHOTOS le borne par livraison, sans
# toucher au plafond global de la galerie (qui protège SEC-04).
# ---------------------------------------------------------------------------
LIVRAISON_PRO_ACTIF = os.environ.get("LIVRAISON_PRO_ACTIF", "0") == "1"
LIVRAISON_MAX_PHOTOS = int(os.environ.get("LIVRAISON_MAX_PHOTOS", "300"))

# Plafond de taille PAR FICHIER sur le seul chemin professionnel. Un export
# JPEG de reflex pèse couramment 8 à 20 Mo : le plafond global de 12 Mo
# (MAX_UPLOAD) les rejetterait. On élargit ici et nulle part ailleurs — la
# galerie invités et l'import de listes restent à 12 Mo.
LIVRAISON_MAX_UPLOAD = int(os.environ.get(
    "LIVRAISON_MAX_UPLOAD", str(30 * 1024 * 1024)))  # 30 Mo


# ---------------------------------------------------------------------------
# Frais de transaction (voir frais.py).
#
# ⚠ CES TAUX NE SONT PAS UNE VERITE UNIVERSELLE. Ils dependent du contrat, du
# pays, du type de carte (une carte internationale coute plus cher qu'une carte
# domestique) et du fournisseur. Les valeurs ci-dessous sont celles du tarif
# Stripe canadien standard — A VERIFIER SUR UN VRAI RELEVE avant de s'y fier.
#
# Tout est surchargeable par variable d'environnement, precisement pour qu'on
# n'ait jamais a toucher au code pour corriger un chiffre.
# ---------------------------------------------------------------------------
FRAIS_POURCENT = {
    "CAD": float(os.environ.get("FRAIS_POURCENT_CAD", "0.029")),
    "USD": float(os.environ.get("FRAIS_POURCENT_USD", "0.029")),
    "EUR": float(os.environ.get("FRAIS_POURCENT_EUR", "0.015")),
    # CinetPay / mobile money : structure differente, souvent plus chere.
    "XOF": float(os.environ.get("FRAIS_POURCENT_XOF", "0.035")),
    "_defaut": float(os.environ.get("FRAIS_POURCENT_DEFAUT", "0.029")),
}

FRAIS_FIXE = {
    "CAD": float(os.environ.get("FRAIS_FIXE_CAD", "0.30")),
    "USD": float(os.environ.get("FRAIS_FIXE_USD", "0.30")),
    "EUR": float(os.environ.get("FRAIS_FIXE_EUR", "0.25")),
    # Devise sans decimale : la part fixe s'exprime en unites entieres.
    "XOF": float(os.environ.get("FRAIS_FIXE_XOF", "0")),
    "_defaut": float(os.environ.get("FRAIS_FIXE_DEFAUT", "0.30")),
}

# Commission de la plateforme sur la cagnotte. ZERO aujourd'hui, et c'est un
# choix : on couvre nos couts, rien de plus. C'est un argument de vente face
# aux cagnottes qui se servent, et on ne justifie pas une commission avant
# d'avoir des preuves d'usage.
#
# Le jour ou cette valeur passe au-dessus de zero, elle doit apparaitre EN
# TOUTES LETTRES dans l'ecran du donateur. Une commission cachee finit
# toujours par se decouvrir, et alors c'est la confiance qui part.
COMMISSION_POURCENT = float(os.environ.get("COMMISSION_POURCENT", "0"))

# --------------------------------------------------------------------------
# Studio de cartes (ADR-004)
# --------------------------------------------------------------------------
# Le service de rendu Node. En production il vit sur un reseau `internal` de
# docker-compose : joignable depuis le backend, et depuis rien d'autre. Il n'a
# ni acces a la base, ni aux secrets, ni a Internet (ADR-004 §2.1).
URL_RENDU = os.environ.get("URL_RENDU", "http://rendu:5001")

# Delai d'attente d'un rendu. Genereux a dessein : un A5 a 300 ppp avec des
# images en base64 n'est pas instantane, et un delai trop court transformerait
# une carte lente en carte impossible.
DELAI_RENDU_S = int(os.environ.get("DELAI_RENDU_S", "30"))

# Le studio est-il ouvert aux organisateurs ? ETEINT PAR DEFAUT.
#
# Meme discipline que CARTON_ACTIF et LIVRAISON_PRO_ACTIF : une fonctionnalite
# qui depend d'un fournisseur exterieur -- ici un conteneur Node avec des
# dependances natives Cairo -- s'allume quand ce fournisseur a fait ses
# preuves, pas le jour ou le code est ecrit. Un studio dont l'apercu ne
# s'affiche jamais est pire que pas de studio du tout.
STUDIO_ACTIF = os.environ.get("STUDIO_ACTIF", "0") == "1"

# Studio : resolution des invitations REELLES et taille des lots.
#
# 260 ppp est celui du moteur historique (1080 x 1530 px pour un A6, soit
# 261 ppp). Livrer le studio a la resolution de l'apercu aurait degrade le
# produit d'un tiers sans que personne ne le decide.
#
# Six invites par requete : une carte de studio coute DEUX rendus Node plus un
# tampon Pillow, un ordre de grandeur au-dessus d'une carte Pillow. Le front
# boucle deja ; il suffit de lui donner un lot a la mesure de ce moteur-ci.
STUDIO_PPP_GENERATION = int(os.environ.get("STUDIO_PPP_GENERATION", "260"))
STUDIO_LOT_MAX = int(os.environ.get("STUDIO_LOT_MAX", "6"))
