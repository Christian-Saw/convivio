#!/usr/bin/env bash
# ==========================================================================
# Sauvegarde automatique de la base PostgreSQL de Convivio.
# À lancer via cron sur le VPS (voir GUIDE_DEPLOIEMENT.md, étape 7).
#   Exemple cron quotidien à 3h : 0 3 * * * /chemin/scripts/backup.sh >> /var/log/convivio-backup.log 2>&1
# ==========================================================================
set -euo pipefail

# Dossier où sont stockées les sauvegardes (à adapter).
DIR_PROJET="$(cd "$(dirname "$0")/.." && pwd)"
DIR_SAUVEGARDE="${DIR_SAUVEGARDE:-$DIR_PROJET/backups}"
RETENTION_JOURS="${RETENTION_JOURS:-14}"
COMPOSE="docker compose -f $DIR_PROJET/docker-compose.prod.yml"

mkdir -p "$DIR_SAUVEGARDE"
HORODATAGE="$(date +%Y%m%d-%H%M%S)"
FICHIER="$DIR_SAUVEGARDE/convivio-$HORODATAGE.sql.gz"

echo "[$(date)] Sauvegarde -> $FICHIER"
$COMPOSE exec -T db pg_dump -U convivio convivio | gzip > "$FICHIER"

# Vérifie que le fichier n'est pas vide.
if [ ! -s "$FICHIER" ]; then
  echo "ERREUR : sauvegarde vide, on conserve quand même mais à vérifier." >&2
fi

# --- Volume de stockage (photos, gabarits, invitations générées) ---
# Sans lui, une restauration rend l'app incohérente : la base référence des
# fichiers qui n'existent plus. On archive /data/storage depuis le backend.
FICHIER_STORAGE="$DIR_SAUVEGARDE/convivio-storage-$HORODATAGE.tgz"
echo "[$(date)] Sauvegarde du stockage -> $FICHIER_STORAGE"
$COMPOSE exec -T backend tar -czf - -C /data storage > "$FICHIER_STORAGE"
if [ ! -s "$FICHIER_STORAGE" ]; then
  echo "ERREUR : archive de stockage vide — à vérifier." >&2
fi

# Purge des sauvegardes plus vieilles que la rétention.
find "$DIR_SAUVEGARDE" -name "convivio-*.sql.gz" -mtime +"$RETENTION_JOURS" -delete
find "$DIR_SAUVEGARDE" -name "convivio-storage-*.tgz" -mtime +"$RETENTION_JOURS" -delete

# Copie hors-site (Backblaze B2, Cloudflare R2…) si RCLONE_DEST est défini.
# Exemple : RCLONE_DEST="b2backup:mon-bucket/convivio-backups"
if [ -n "${RCLONE_DEST:-}" ]; then
  echo "[$(date)] Copie hors-site -> $RCLONE_DEST"
  rclone copy "$FICHIER" "$RCLONE_DEST" \
    && rclone copy "$FICHIER_STORAGE" "$RCLONE_DEST" \
    && echo "[$(date)] Copie hors-site OK"

  # N6 / OPS-01 : purge hors-site — supprime les sauvegardes > RETENTION_HORS_SITE_JOURS
  # (30 j par défaut, plus long que la rétention locale : le hors-site est le
  # dernier recours). --min-age ne touche qu'aux fichiers plus vieux que le seuil.
  RETENTION_HORS_SITE_JOURS="${RETENTION_HORS_SITE_JOURS:-30}"
  echo "[$(date)] Purge hors-site (> $RETENTION_HORS_SITE_JOURS j) sur $RCLONE_DEST"
  rclone delete "$RCLONE_DEST" --min-age "${RETENTION_HORS_SITE_JOURS}d" \
    --include "convivio-*.sql.gz" --include "convivio-storage-*.tgz" \
    && echo "[$(date)] Purge hors-site OK" \
    || echo "AVERTISSEMENT : purge hors-site en échec (la sauvegarde, elle, est faite)." >&2
  # NB Backblaze B2 : si le bucket garde les versions masquées, ajouter aussi une
  # règle de cycle de vie côté B2 (« Keep only the last version », 30 jours)
  # pour que l'espace soit réellement libéré. Voir GUIDE_DEPLOIEMENT.md.
fi
echo "[$(date)] Sauvegarde terminée."
