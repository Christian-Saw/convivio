#!/usr/bin/env bash
# ==========================================================================
# Déploiement de Convivio — avec filet.
#
#   ./scripts/deployer.sh                 déploiement complet
#   ./scripts/deployer.sh --verif-seule   contrôles préalables, sans rien changer
#
# Ce que ce script apporte par rapport à `docker compose up -d --build`
# ---------------------------------------------------------------------
# 1. Il SAUVEGARDE avant de toucher à quoi que ce soit, et vérifie que la
#    sauvegarde n'est pas vide. Une sauvegarde qu'on n'a pas vérifiée n'est
#    pas une sauvegarde.
#
# 2. Il MIGRE EXPLICITEMENT, dans un conteneur jetable, AVANT de basculer.
#    Aujourd'hui la migration est dans la commande de démarrage du backend
#    (`alembic upgrade head && gunicorn`). C'est pratique, mais ça veut dire
#    qu'un échec de migration survient APRÈS l'arrêt de l'ancienne version :
#    le conteneur boucle, et le site est déjà par terre. Ici, si la migration
#    échoue, l'ancienne version tourne toujours et personne n'a rien vu.
#
# 3. Il note le commit d'AVANT et affiche la procédure de retour arrière.
#
# 4. Il lance les tests de fumée à la fin, et le dit clairement si ça rate.
# ==========================================================================
set -euo pipefail

DIR_PROJET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR_PROJET"
COMPOSE="docker compose -f docker-compose.prod.yml"
VERIF_SEULE="${1:-}"

vert()  { printf '\033[32m%s\033[0m\n' "$*"; }
rouge() { printf '\033[31m%s\033[0m\n' "$*"; }
jaune() { printf '\033[33m%s\033[0m\n' "$*"; }
titre() { echo; echo "── $* ──"; }

echec() { rouge "ÉCHEC : $*"; exit 1; }

# --------------------------------------------------------------------------
titre "1. Contrôles préalables"
# --------------------------------------------------------------------------
[ -f .env ] || echec "Aucun fichier .env — le déploiement s'arrête ici."

# Les variables obligatoires ne sont PAS écrites en dur ici : elles sont lues
# depuis le fichier compose lui-même.
#
# Pourquoi cette gymnastique plutôt qu'une simple liste
# ------------------------------------------------------
# La première version de ce script listait `POSTGRES_PASSWORD`, un nom que ce
# projet n'utilise nulle part — le compose attend `DB_PASSWORD`. Le déploiement
# s'arrêtait donc sur une variable imaginaire, en accusant un `.env` correct.
# Une liste recopiée à la main diverge toujours, tôt ou tard, de la vérité.
#
# Dans un fichier compose, `${VAR}` sans `:-` signifie « obligatoire » : si elle
# manque, Docker substitue une chaîne vide en silence et le conteneur démarre
# mal. `${VAR:-defaut}` signifie « facultative ». On extrait exactement les
# premières.
OBLIGATOIRES="$(grep -oE '\$\{[A-Z_][A-Z0-9_]*\}' docker-compose.prod.yml \
                | tr -d '${}' | sort -u)"
[ -n "$OBLIGATOIRES" ] || echec "Impossible de lire les variables de docker-compose.prod.yml"

MANQUANTES=""
for v in $OBLIGATOIRES; do
  grep -qE "^${v}=.+" .env || MANQUANTES="$MANQUANTES $v"
done
if [ -n "$MANQUANTES" ]; then
  rouge "ÉCHEC : variables absentes ou vides dans .env :"
  for v in $MANQUANTES; do echo "    $v"; done
  echo
  echo "  Ces noms sont ceux qu'attend docker-compose.prod.yml. Une variable"
  echo "  manquante y devient une chaîne vide sans le moindre avertissement."
  exit 1
fi
vert "  ✓ variables obligatoires présentes ($(echo "$OBLIGATOIRES" | wc -w) lues depuis le compose)"

# Les trois interrupteurs qui doivent rester éteints tant que leurs verrous
# métier ne sont pas levés. Un flag allumé par accident, c'est une fonction
# vendue qu'on ne peut pas honorer.
for f in CARTON_ACTIF LIVRAISON_PRO_ACTIF MUR_SOUVENIRS_ACTIF; do
  valeur="$(grep -E "^${f}=" .env | cut -d= -f2- || true)"
  if [ "${valeur:-0}" = "1" ]; then
    jaune "  ⚠ $f=1 — vérifie que ses verrous sont bien levés (docs/SECURITE.md)"
  fi
done

# Un secret trop court ou laissé à une valeur d'exemple.
SECRET="$(grep -E '^APP_SECRET_KEY=' .env | cut -d= -f2-)"
[ "${#SECRET}" -ge 32 ] || echec "APP_SECRET_KEY fait moins de 32 caractères"
case "$SECRET" in
  *change*|*exemple*|*secret*|*test*) echec "APP_SECRET_KEY ressemble à une valeur d'exemple" ;;
esac
vert "  ✓ APP_SECRET_KEY sérieuse"

# Caddyfile : une erreur ici et le site ne répond plus du tout.
if $COMPOSE run --rm --no-deps -T caddy caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
  vert "  ✓ Caddyfile valide"
else
  echec "Caddyfile invalide — le reverse-proxy ne démarrerait pas."
fi

# Les scripts dont ce déploiement dépend. Un contrôle préalable qui ne vérifie
# pas ses propres outils n'est pas un contrôle préalable : la première version
# est tombée sur un `backup.sh` non exécutable À L'ÉTAPE 2, juste après avoir
# affiché « Sauvegarde AVANT tout ». Découvrir un outil manquant au moment de
# s'en servir, c'est le découvrir trop tard.
for s in scripts/backup.sh scripts/fumee.sh; do
  [ -r "$s" ] || echec "$s introuvable ou illisible"
done
vert "  ✓ scripts auxiliaires lisibles"

# De la place pour l'image ET la sauvegarde.
LIBRE_MO=$(df -Pm . | awk 'NR==2 {print $4}')
[ "$LIBRE_MO" -gt 2048 ] || echec "Moins de 2 Go libres (${LIBRE_MO} Mo) — build et sauvegarde risquent d'échouer"
vert "  ✓ ${LIBRE_MO} Mo libres"

COMMIT_ACTUEL="$(git rev-parse --short HEAD)"
echo "  commit courant : $COMMIT_ACTUEL"

if [ "$VERIF_SEULE" = "--verif-seule" ]; then
  vert "Contrôles préalables OK. Rien n'a été modifié."
  exit 0
fi

# --------------------------------------------------------------------------
titre "2. Sauvegarde AVANT tout"
# --------------------------------------------------------------------------
# Appelé via `bash` et non `./` DÉLIBÉRÉMENT.
#
# Le dépôt est développé sous Windows, qui ne suit pas le bit d'exécution.
# Les scripts arrivaient donc en 100644 sur le VPS et le déploiement mourait
# sur « Permission denied » — juste après avoir annoncé « Sauvegarde AVANT
# tout », c'est-à-dire à l'endroit le plus inquiétant possible.
#
# Le bit est désormais correct dans l'index git (100755), ce qui règle le cas
# du clone neuf. Mais un `chmod` local, un `unzip`, une copie via un partage
# réseau ou un `umask` restrictif le reperdent sans prévenir. Invoquer
# l'interpréteur explicitement rend la question sans objet.
bash ./scripts/backup.sh
DERNIERE="$(ls -t backups/convivio-*.sql.gz 2>/dev/null | head -1 || true)"
[ -n "$DERNIERE" ] || echec "Aucune sauvegarde produite"
TAILLE=$(stat -c%s "$DERNIERE")
[ "$TAILLE" -gt 1024 ] || echec "Sauvegarde suspecte (${TAILLE} octets) — on ne déploie pas là-dessus"
vert "  ✓ $DERNIERE ($((TAILLE / 1024)) Ko)"

# --------------------------------------------------------------------------
titre "3. Construction des images"
# --------------------------------------------------------------------------
# Sans --no-cache : on veut un build rapide. Le lockfile garantit déjà que les
# dépendances sont les mêmes qu'en CI.
$COMPOSE build backend frontend
vert "  ✓ images construites"

# --------------------------------------------------------------------------
titre "4. Migrations — AVANT la bascule, dans un conteneur jetable"
# --------------------------------------------------------------------------
echo "  révision actuelle :"
$COMPOSE run --rm -T backend alembic current 2>&1 | grep -v "^INFO" || true

if ! $COMPOSE run --rm -T backend alembic upgrade head; then
  rouge "La migration a échoué. L'ancienne version tourne TOUJOURS."
  echo
  echo "  Pour restaurer la base dans l'état d'avant :"
  echo "    gunzip -c $DERNIERE | $COMPOSE exec -T db psql -U convivio convivio"
  exit 1
fi
vert "  ✓ base à jour"

# --------------------------------------------------------------------------
titre "5. Bascule"
# --------------------------------------------------------------------------
$COMPOSE up -d
vert "  ✓ conteneurs relancés"

# Caddy doit être rechargé EXPLICITEMENT, et c'est contre-intuitif.
#
# Le Caddyfile est monté en volume (`./Caddyfile:/etc/caddy/Caddyfile:ro`).
# `docker compose up -d` compare la DÉFINITION des services, jamais le contenu
# d'un fichier monté : la définition étant inchangée, Compose laisse le
# conteneur tel quel, avec la configuration qu'il a chargée en mémoire à son
# dernier démarrage.
#
# Conséquence observée le 2026-08-05 : le déploiement s'annonçait réussi, mais
# les en-têtes COOP/CORP, la CSP resserrée et security.txt restaient absents en
# production. Le fichier était correct sur le disque, validé par les contrôles
# préalables, et sans effet. Un durcissement invisible est pire qu'un
# durcissement absent : on croit être protégé.
#
# `reload` recharge à chaud, sans coupure ni perte de connexion. La config a
# déjà été validée à l'étape 1, donc un échec ici signale autre chose (Caddy
# injoignable) et ne doit pas passer sous silence.
if $COMPOSE exec -T caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
  vert "  ✓ Caddy rechargé (en-têtes et CSP à jour)"
else
  rouge "  ✗ rechargement de Caddy en échec — les en-têtes de sécurité"
  rouge "    peuvent rester ceux de la version précédente. À vérifier :"
  echo  "      $COMPOSE exec caddy caddy reload --config /etc/caddy/Caddyfile"
fi

echo -n "  attente du backend"
for _ in $(seq 1 60); do
  if $COMPOSE exec -T backend python -c "import urllib.request as u; u.urlopen('http://localhost:5000/api/sante')" >/dev/null 2>&1; then
    echo " prêt"; break
  fi
  echo -n "."; sleep 2
done

# --------------------------------------------------------------------------
titre "6. Tests de fumée"
# --------------------------------------------------------------------------
DOMAINE="$(grep -E '^DOMAIN=' .env | cut -d= -f2-)"
if bash ./scripts/fumee.sh "https://$DOMAINE"; then
  echo
  vert "═══ DÉPLOIEMENT RÉUSSI ═══"
  echo "  commit : $COMMIT_ACTUEL"
  echo "  sauvegarde d'avant : $DERNIERE"
else
  echo
  rouge "═══ LES TESTS DE FUMÉE ONT ÉCHOUÉ ═══"
  echo
  echo "  Le site est DÉPLOYÉ. Un test de fumée rouge ne veut pas dire qu'il"
  echo "  est par terre : relis les lignes ci-dessus avant toute décision."
  echo
  echo "  ── D'abord : de quoi s'agit-il ? ──"
  echo
  echo "  Si « l'API répond » est au VERT, le site fonctionne. Des en-têtes"
  echo "  manquants, une CSP trop large ou un security.txt absent sont des"
  echo "  défauts de configuration du reverse-proxy — pas une panne."
  echo "  Le plus souvent, Caddy tourne encore avec son ancienne config :"
  echo "    $COMPOSE exec caddy caddy reload --config /etc/caddy/Caddyfile"
  echo
  echo "  Si « l'API ne répond pas » est au ROUGE, regarde les journaux :"
  echo "    $COMPOSE logs --tail=80 backend"
  echo
  echo "  ── Retour arrière ──"
  echo
  echo "  Le code seul (sans toucher aux données) suffit dans la plupart"
  echo "  des cas, et se tente en premier :"
  echo "    git checkout $COMMIT_ACTUEL && $COMPOSE up -d --build"
  echo
  rouge "  ⚠ NE RESTAURE LA BASE QUE SI LES DONNÉES SONT CORROMPUES."
  echo "  La restauration ci-dessous ÉCRASE tout ce qui a été écrit depuis"
  echo "  $DERNIERE : RSVP, arrivées, contributions. Sur un simple en-tête"
  echo "  manquant, elle détruirait des données parfaitement saines."
  echo "    gunzip -c $DERNIERE | $COMPOSE exec -T db psql -U convivio convivio"
  exit 1
fi
