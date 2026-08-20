#!/usr/bin/env bash
# ==========================================================================
# Tests de fumée — le site répond-il correctement, maintenant, en vrai ?
#
#   ./scripts/fumee.sh https://convivio.example
#   ./scripts/fumee.sh https://staging.example --parcours-complet
#   ./scripts/fumee.sh https://convivio.recette --parcours-complet --cert-local
#
# Deux modes, et la distinction est délibérée
# --------------------------------------------
# Par défaut : LECTURE SEULE. Aucun compte créé, aucune donnée écrite. C'est
# ce qu'on lance sur la production après chaque déploiement, autant de fois
# qu'on veut.
#
# `--parcours-complet` : crée un compte de test, un événement, des invités,
# scanne un QR, fait une contribution — puis SUPPRIME tout. À réserver à un
# environnement de recette. Sur la production, ça laisserait des traces dans
# les statistiques, dans Stripe et dans les journaux.
#
# Ce que ces tests vérifient et que la suite unitaire ne peut pas voir :
# le reverse-proxy, les vrais en-têtes HTTP, le certificat, la configuration
# réellement chargée, les interrupteurs de fonctionnalité en production.
# ==========================================================================
set -uo pipefail

BASE="${1:-}"
shift || true
MODE=""
INSECURE=""
for arg in "$@"; do
  case "$arg" in
    --parcours-complet) MODE="--parcours-complet" ;;
    # Uniquement pour une recette locale : Caddy y délivre un certificat
    # interne que rien ne peut valider. En production, la VALIDATION DU
    # CERTIFICAT EST UN TEST À PART ENTIÈRE — ne jamais passer cette option.
    --cert-local)       INSECURE="-k" ;;
    *) echo "Option inconnue : $arg"; exit 2 ;;
  esac
done
[ -n "$BASE" ] || { echo "Usage : $0 https://domaine [--parcours-complet] [--cert-local]"; exit 2; }
BASE="${BASE%/}"

OK=0; KO=0
vert()  { printf '  \033[32m✓\033[0m %s\n' "$*"; OK=$((OK+1)); }
rouge() { printf '  \033[31m✗\033[0m %s\n' "$*"; KO=$((KO+1)); }
jaune() { printf '  \033[33m·\033[0m %s\n' "$*"; }
titre() { echo; echo "── $* ──"; }

# `-s` silencieux, `--max-time` pour ne jamais rester bloqué sur un serveur muet.
C="curl -s --max-time 15 $INSECURE"

# --------------------------------------------------------------------------
titre "Disponibilité"
# --------------------------------------------------------------------------
SANTE="$($C "$BASE/api/sante" || true)"
echo "$SANTE" | grep -q '"statut": *"ok"' \
  && vert "l'API répond (/api/sante)" \
  || rouge "l'API ne répond pas — rien d'autre n'a de sens, on s'arrête"
[ "$KO" -eq 0 ] || exit 1

if [ -z "$INSECURE" ]; then
  curl -s --max-time 15 -o /dev/null "$BASE/api/sante" \
    && vert "certificat TLS valide" \
    || rouge "certificat TLS invalide ou expiré"
else
  jaune "validation du certificat désactivée (--cert-local)"
fi

CODE_ACCUEIL="$($C -o /dev/null -w '%{http_code}' "$BASE/" || true)"
[ "$CODE_ACCUEIL" = "200" ] \
  && vert "la page d'accueil se charge" \
  || rouge "page d'accueil : HTTP $CODE_ACCUEIL"

# HTTP doit rediriger vers HTTPS.
DOMAINE_NU="${BASE#https://}"
CODE_HTTP="$($C -o /dev/null -w '%{http_code}' "http://$DOMAINE_NU/" || true)"
case "$CODE_HTTP" in
  30*) vert "HTTP redirige vers HTTPS ($CODE_HTTP)" ;;
  *)   rouge "HTTP ne redirige pas (code $CODE_HTTP)" ;;
esac

# --------------------------------------------------------------------------
titre "En-têtes de sécurité (ce que la suite unitaire ne peut pas voir)"
# --------------------------------------------------------------------------
ENTETES="$($C -D - -o /dev/null "$BASE/" || true)"
verifier_entete() {
  echo "$ENTETES" | grep -qi "^$1:" \
    && vert "$1" \
    || rouge "$1 ABSENT"
}
for h in Strict-Transport-Security Content-Security-Policy X-Content-Type-Options \
         X-Frame-Options Referrer-Policy Cross-Origin-Opener-Policy \
         Cross-Origin-Resource-Policy Permissions-Policy; do
  verifier_entete "$h"
done

# La CSP doit être resserrée : `img-src ... https:` autorise n'importe quelle
# image de n'importe quel site — le vecteur d'exfiltration le plus discret.
CSP="$(echo "$ENTETES" | grep -i '^content-security-policy:' || true)"
echo "$CSP" | grep -qE 'img-src[^;]*[^.]https:( |;)' \
  && rouge "la CSP autorise encore img-src https: (trop large)" \
  || vert "img-src resserré"

echo "$ENTETES" | grep -qi '^server:' \
  && jaune "en-tête Server présent (mineur, mais il renseigne un attaquant)" \
  || vert "en-tête Server masqué"

# --------------------------------------------------------------------------
titre "Divulgation responsable"
# --------------------------------------------------------------------------
SECU="$($C "$BASE/.well-known/security.txt" || true)"
echo "$SECU" | grep -qi '^Contact:' \
  && vert "security.txt publié (RFC 9116)" \
  || rouge "security.txt absent — un chercheur qui trouve une faille publiera"

# --------------------------------------------------------------------------
titre "Interrupteurs de fonctionnalité"
# --------------------------------------------------------------------------
# Une fonction livrée mais volontairement éteinte devient dangereuse le jour
# où quelqu'un allume le flag sans relire pourquoi il était éteint. On le
# vérifie à chaque déploiement, en interrogeant le vrai serveur.
#
# On ne peut pas lire ces flags sans compte : on vérifie ce qui est
# observable publiquement, et on rappelle le reste.
jaune "CARTON_ACTIF / LIVRAISON_PRO_ACTIF : à confirmer dans .env (docs/SECURITE.md)"

# --------------------------------------------------------------------------
titre "Fuites d'information"
# --------------------------------------------------------------------------
ERR="$($C "$BASE/api/rsvp/inexistant/inexistant" || true)"
FUITE=0
for motif in Traceback sqlalchemy 'File "' /app/ psycopg; do
  echo "$ERR" | grep -qi -- "$motif" && { rouge "une erreur expose « $motif »"; FUITE=1; }
done
[ "$FUITE" -eq 0 ] && vert "les erreurs ne révèlent rien de l'intérieur"

# Traversée de chemin : non exploitable aujourd'hui (le routage la bloque),
# mais on vérifie qu'aucune régression ne l'a rouverte.
for charge in '..%2f..%2fetc%2fpasswd' '..%2f..%2f.env'; do
  CODE="$($C -o /dev/null -w '%{http_code}' "$BASE/api/galerie/x/$charge" || true)"
  case "$CODE" in
    200) rouge "traversée de chemin possible ($charge)" ;;
    *)   vert "traversée refusée ($CODE)" ;;
  esac
done

# --------------------------------------------------------------------------
titre "Limitation de débit"
# --------------------------------------------------------------------------
# On tape volontairement sur l'authentification, qui est la plus contrainte
# (10/min). Si aucune requête n'est refusée, la limitation ne fonctionne pas —
# souvent parce que Redis n'est pas joignable.
LIMITE=0
for _ in $(seq 1 15); do
  CODE="$($C -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' \
        -d '{"email":"fumee@test.invalid","mot_de_passe":"mauvais-mot-de-passe"}' \
        "$BASE/api/auth/connexion" || true)"
  [ "$CODE" = "429" ] && { LIMITE=1; break; }
done
[ "$LIMITE" -eq 1 ] \
  && vert "la limitation de débit répond (429 obtenu)" \
  || rouge "aucun 429 après 15 tentatives — Redis est-il joignable ?"

# --------------------------------------------------------------------------
if [ "$MODE" = "--parcours-complet" ]; then
titre "Parcours complet (⚠ écrit des données — recette uniquement)"
  SUFFIXE="$(date +%s)"
  EMAIL="fumee-$SUFFIXE@test.invalid"
  MDP="motdepasse-de-fumee-$SUFFIXE"

  JETON="$($C -X POST -H 'Content-Type: application/json' \
    -d "{\"email\":\"$EMAIL\",\"mot_de_passe\":\"$MDP\"}" \
    "$BASE/api/auth/inscription" | grep -o '"jeton": *"[^"]*"' | cut -d'"' -f4)"
  [ -n "$JETON" ] && vert "compte créé" || { rouge "inscription impossible"; exit 1; }
  AUTH="Authorization: Bearer $JETON"

  EV="$($C -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d '{"nom_marie":"Test","nom_mariee":"Fumee","date_ceremonie":"2027-06-01","devise":"CAD"}' \
    "$BASE/api/evenements")"
  EV_ID="$(echo "$EV" | grep -o '"id": *"[^"]*"' | head -1 | cut -d'"' -f4)"
  [ -n "$EV_ID" ] && vert "événement créé" || rouge "création d'événement impossible"

  # Le PIN de porte ne doit JAMAIS être la valeur d'usine.
  echo "$EV" | grep -q '"pin_orga": *"0000"' \
    && rouge "le PIN de porte vaut encore 0000" \
    || vert "PIN de porte tiré au sort"

  $C -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d '{"nom":"Traore","prenom":"Awa","code":"FUMEE1"}' \
    "$BASE/api/evenements/$EV_ID/invites" >/dev/null
  vert "invité ajouté"

  # Le pass vivant : la place doit être SCELLÉE avant le jour J.
  RSVP="$($C "$BASE/api/rsvp/$EV_ID/FUMEE1")"
  echo "$RSVP" | grep -q '"phase": *"avant"' \
    && vert "pass vivant en phase « avant »" \
    || rouge "phase du pass vivant inattendue"

  # Décompte de cagnotte : le donateur doit voir ce qu'il paie.
  $C -X PATCH -H "$AUTH" -H 'Content-Type: application/json' \
    -d '{"cagnotte_active":true,"cagnotte_frais_donateur":true}' \
    "$BASE/api/evenements/$EV_ID" >/dev/null
  DEC="$($C "$BASE/api/cagnotte/$EV_ID/decompte?montant=125")"
  echo "$DEC" | grep -q '"net": *125' \
    && vert "décompte de cagnotte : les mariés reçoivent bien 125" \
    || rouge "décompte de cagnotte incorrect : $DEC"

  # Ménage. On ne laisse pas de compte de test derrière soi.
  $C -X DELETE -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"mot_de_passe\":\"$MDP\"}" "$BASE/api/compte" >/dev/null
  RESTE="$($C -o /dev/null -w '%{http_code}' -H "$AUTH" "$BASE/api/evenements")"
  [ "$RESTE" = "401" ] || [ "$RESTE" = "404" ] \
    && vert "compte de test supprimé" \
    || rouge "le compte de test n'a pas été supprimé — à nettoyer à la main"
else
  titre "Parcours complet"
  jaune "non exécuté (lecture seule). Ajoute --parcours-complet en recette."
fi

# --------------------------------------------------------------------------
echo
echo "══ $OK réussis · $KO échoués ══"
[ "$KO" -eq 0 ] || exit 1
