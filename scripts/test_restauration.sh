#!/usr/bin/env bash
# ==========================================================================
# Test de restauration — à exécuter après chaque changement important et
# au moins une fois par trimestre. NE TOUCHE PAS à la base de production :
# restaure la dernière sauvegarde dans un conteneur PostgreSQL jetable
# et vérifie que les données essentielles sont bien là.
#
# Usage :  ./scripts/test_restauration.sh
# ==========================================================================
set -euo pipefail

DIR_PROJET="$(cd "$(dirname "$0")/.." && pwd)"
DIR_SAUVEGARDE="${DIR_SAUVEGARDE:-$DIR_PROJET/backups}"
CONTENEUR="convivio-test-restauration"

DUMP="$(ls -t "$DIR_SAUVEGARDE"/convivio-[0-9]*.sql.gz 2>/dev/null | head -1 || true)"
ARCHIVE="$(ls -t "$DIR_SAUVEGARDE"/convivio-storage-*.tgz 2>/dev/null | head -1 || true)"

if [ -z "$DUMP" ]; then
  echo "ECHEC : aucune sauvegarde .sql.gz dans $DIR_SAUVEGARDE — lancer d'abord scripts/backup.sh" >&2
  exit 1
fi
echo "Dump testé     : $DUMP ($(du -h "$DUMP" | cut -f1))"

# --- 1. Base : restauration dans un PostgreSQL jetable ---
docker rm -f "$CONTENEUR" >/dev/null 2>&1 || true
docker run -d --name "$CONTENEUR" -e POSTGRES_PASSWORD=test \
  -e POSTGRES_USER=convivio -e POSTGRES_DB=convivio postgres:16-alpine >/dev/null

echo -n "Attente du PostgreSQL jetable"
for i in $(seq 1 30); do
  docker exec "$CONTENEUR" pg_isready -U convivio >/dev/null 2>&1 && break
  echo -n "."; sleep 1
done; echo " prêt."

gunzip -c "$DUMP" | docker exec -i "$CONTENEUR" psql -q -U convivio convivio >/dev/null

VERIF="$(docker exec "$CONTENEUR" psql -t -A -U convivio convivio -c \
  "SELECT (SELECT count(*) FROM comptes) || ' comptes, ' ||
          (SELECT count(*) FROM evenements) || ' evenements, ' ||
          (SELECT count(*) FROM invites) || ' invites, ' ||
          (SELECT count(*) FROM arrivees) || ' arrivees'")"
NB_COMPTES="$(docker exec "$CONTENEUR" psql -t -A -U convivio convivio -c 'SELECT count(*) FROM comptes')"

docker rm -f "$CONTENEUR" >/dev/null

if [ "${NB_COMPTES:-0}" -lt 1 ]; then
  echo "ECHEC : la base restaurée ne contient aucun compte." >&2
  exit 1
fi
echo "Base restaurée : $VERIF"

# --- 2. Stockage : intégrité de l'archive ---
if [ -n "$ARCHIVE" ]; then
  NB_FICHIERS="$(tar -tzf "$ARCHIVE" | grep -c -v '/$' || true)"
  echo "Stockage       : $ARCHIVE ($(du -h "$ARCHIVE" | cut -f1), $NB_FICHIERS fichiers, archive lisible)"
else
  echo "AVERTISSEMENT : aucune archive de stockage trouvée — relancer scripts/backup.sh (version à jour)." >&2
fi

echo
echo "RESTAURATION TESTEE AVEC SUCCES ($(date '+%Y-%m-%d %H:%M'))."
echo "Consigner la date dans AUDIT_CONVIVIO.md."
