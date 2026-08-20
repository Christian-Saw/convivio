# Guide de déploiement — Convivio (VPS + Docker + Caddy)

Ce guide te mène de zéro à une application en ligne, en HTTPS, avec paiements et sauvegardes.
Suis les étapes dans l'ordre. Tu peux t'arrêter et reprendre à tout moment.

---

## Étape 1 — Le nom de domaine

1. Choisis un nom (idéalement le nom de ta marque, ex. `convivio.app` ou `monconvivio.com`).
2. Achète-le chez un registrar : **Namecheap**, **OVH**, **Gandi** ou **Cloudflare** (~15 $CA/an).
3. Ne configure rien pour l'instant — on pointera le domaine vers le serveur à l'étape 5.

> Conseil : un `.com` est le plus simple et universel. Évite les extensions exotiques.

---

## Étape 2 — Les comptes de services

Crée (ou prépare) ces comptes :

- **Hébergeur VPS** : Hetzner (recommandé, ~6 $CA/mois pour un CX22), Contabo, ou DigitalOcean.
- **Stripe** : compte activé avec ton entreprise québécoise (clé API + clé webhook).
- **CinetPay** (optionnel, marché africain) : à activer plus tard avec une entité locale.
- **E-mail transactionnel** : un compte SMTP. Options simples : **Brevo** (ex-Sendinblue), **Mailgun**, ou un SMTP Gmail/Workspace. Tu obtiendras un hôte, un port, un utilisateur et un mot de passe.

---

## Étape 3 — Créer le serveur (VPS)

1. Crée un VPS **Ubuntu 24.04 LTS** (2 vCPU / 4 Go suffisent largement au début).
2. Note son **adresse IP publique**.
3. Connecte-toi en SSH :
   ```bash
   ssh root@TON_IP
   ```
4. Installe Docker :
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
5. (Recommandé) Active le pare-feu en n'ouvrant que SSH + web :
   ```bash
   ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
   ```

---

## Étape 4 — Déposer le code sur le serveur

Deux options :

**A. Via Git (recommandé)** — pousse ton projet sur un dépôt privé (GitHub/GitLab) puis :
```bash
git clone TON_DEPOT convivio && cd convivio
```

**B. Via copie directe** depuis ton ordinateur :
```bash
scp -r "C:\Users\kevin\OneDrive\Documents\Claude\Projects\gestion_invite_de_mariage" root@TON_IP:/root/convivio
```

---

## Étape 5 — Pointer le domaine vers le serveur

Dans le tableau de bord de ton registrar (zone DNS), crée un enregistrement :

| Type | Nom | Valeur          |
|------|-----|-----------------|
| A    | @   | TON_IP_PUBLIQUE |

(Optionnel : un enregistrement `A` pour `www` aussi.) La propagation DNS prend de quelques minutes à quelques heures. Caddy obtiendra automatiquement le certificat HTTPS dès que le domaine pointe vers le serveur.

---

## Étape 6 — Configurer les variables et lancer

1. Sur le serveur, dans le dossier du projet, crée le fichier `.env` à partir du modèle :
   ```bash
   cp .env.production.example .env
   nano .env
   ```
2. Renseigne **au minimum** :
   - `DOMAIN=mondomaine.com`
   - `ACME_EMAIL=ton-email@exemple.com` (pour Let's Encrypt)
   - `DB_PASSWORD=` (un mot de passe fort)
   - `APP_SECRET_KEY=` (générer : `python3 -c "import secrets;print(secrets.token_hex(32))"`)
   - `STRIPE_SECRET_KEY=` et `STRIPE_WEBHOOK_SECRET=` (voir étape 8)
   - les `SMTP_*` de ton fournisseur d'e-mail
   - `DEVISE=CAD` (ou `XOF`)
3. Lance toute la pile :
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   ```
4. Vérifie que tout tourne :
   ```bash
   docker compose -f docker-compose.prod.yml ps
   docker compose -f docker-compose.prod.yml logs -f backend
   ```
   Tu dois voir les migrations Alembic s'appliquer, puis gunicorn démarrer.
5. Ouvre `https://mondomaine.com` — l'application doit s'afficher en HTTPS. 🎉

---

## Étape 7 — Sauvegardes automatiques

1. Rends le script exécutable :
   ```bash
   chmod +x scripts/backup.sh
   ```
2. Teste-le une fois :
   ```bash
   ./scripts/backup.sh
   ```
   Un fichier `backups/convivio-*.sql.gz` doit apparaître.
3. Programme-le chaque nuit via cron :
   ```bash
   crontab -e
   # ajouter :
   0 3 * * * /root/convivio/scripts/backup.sh >> /var/log/convivio-backup.log 2>&1
   ```
4. (Recommandé) Configure `rclone` pour copier les sauvegardes vers un stockage objet
   hors-site (Backblaze B2, Cloudflare R2…) — décommente la ligne `rclone` dans le script.
5. Purge hors-site (N6) : le script supprime automatiquement les sauvegardes distantes
   de plus de 30 jours (`RETENTION_HORS_SITE_JOURS` pour changer le seuil).
   **Backblaze B2** : `rclone delete` ne fait que *masquer* les fichiers si le bucket
   versionne. Dans la console B2 → bucket → *Lifecycle Settings*, choisir
   **« Keep only the last version of the file »** avec suppression des versions
   masquées après 1 jour, sinon l'espace (et la facture) ne diminue pas.

> Restauration : `gunzip -c backups/FICHIER.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U convivio convivio`

6. Purge RGPD quotidienne (N4 / LEG-01) — supprime automatiquement les données
   invités 6 mois après l'événement et les photos 13 mois après, avec e-mail
   d'avertissement J-14 (voir `docs/CONFORMITE_RGPD.md`) :
   ```bash
   crontab -e
   # ajouter (après la sauvegarde de 3h) :
   30 4 * * * docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m purge_rgpd >> /var/log/convivio-purge.log 2>&1
   ```
   Test sans risque : ajouter `--dry-run` pour voir ce qui serait purgé.
   Variables optionnelles : `PURGE_INVITES_MOIS` (6), `PURGE_PHOTOS_MOIS` (13),
   `PURGE_AVERTISSEMENT_JOURS` (14).

7. Relance anniversaire J+365 (Mur de Souvenirs — seulement si
   `MUR_SOUVENIRS_ACTIF=1` dans le `.env`, sans effet sinon) :
   ```bash
   crontab -e
   # ajouter :
   0 5 * * * docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m relance_j365 >> /var/log/convivio-relance.log 2>&1
   ```
   Après activation du flag, indexer les photos existantes une fois :
   `docker compose -f docker-compose.prod.yml exec -T backend python -m mur_souvenirs`

---

## Étape 8 — Brancher les paiements

### Stripe
1. Tableau de bord Stripe → **Développeurs → Webhooks → Ajouter un endpoint**.
2. URL : `https://mondomaine.com/api/paiement/stripe-webhook`
3. Événement à écouter : `checkout.session.completed`.
4. Copie le **secret de signature** (`whsec_…`) dans `.env` → `STRIPE_WEBHOOK_SECRET`, puis
   `docker compose -f docker-compose.prod.yml up -d` pour recharger.
5. Fais un **vrai paiement test** (petit montant) pour valider le déblocage.

### CinetPay (si activé plus tard)
- URL de notification : `https://mondomaine.com/api/paiement/webhook`
- Renseigne `CINETPAY_API_KEY` et `CINETPAY_SITE_ID` dans `.env`.

---

## Étape 9 — Observabilité (erreurs)

Pour être alerté des bugs en production, crée un compte **Sentry** (offre gratuite) et ajoute
le DSN. (L'intégration Sentry côté code peut être ajoutée en quelques lignes — me le demander.)
À défaut, surveille les logs : `docker compose -f docker-compose.prod.yml logs -f backend`.

---

## Étape 10 — Mises à jour

Pour déployer une nouvelle version :
```bash
git pull            # ou re-copier les fichiers
docker compose -f docker-compose.prod.yml up -d --build
```
Les migrations Alembic s'appliquent automatiquement au démarrage du backend.

---

## Récapitulatif des coûts mensuels indicatifs

| Poste            | Coût approx.        |
|------------------|---------------------|
| VPS              | ~6–8 $CA / mois     |
| Domaine          | ~15 $CA / an        |
| E-mail (SMTP)    | gratuit à ~10 $CA   |
| Stripe           | commission par transaction |
| Sauvegardes obj. | ~quelques $ / mois  |

*(Prix indicatifs — vérifie les tarifs actuels au moment de souscrire.)*
