# Runbook ops — Convivio (VPS de production)

> Procédures à exécuter sur le VPS (`ssh root@VPS`, projet dans `/root/convivio`).
> Dernière mise à jour : 2026-07-09.

## 1. Cron de purge RGPD (une fois — si pas déjà fait)

```bash
# Test à blanc d'abord (ne modifie rien) :
docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m purge_rgpd --dry-run

# Puis installer le cron (4h30, après la sauvegarde de 3h) :
crontab -e
30 4 * * * docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m purge_rgpd >> /var/log/convivio-purge.log 2>&1

# Contrôle le lendemain :
tail /var/log/convivio-purge.log
```

## 2. Rotation des secrets de production (reliquat SEC-02)

> Pourquoi : l'ancien historique git (avec la base legacy) a été clonable
> jusqu'au 2026-07-09. Aucun secret de prod n'y figurait, mais la rotation
> est une hygiène à faible coût. Ordre recommandé ci-dessous.

| Secret (.env) | Où le régénérer | Impact de la rotation |
|---|---|---|
| `APP_SECRET_KEY` | `python -c "import secrets;print(secrets.token_hex(32))"` | Tous les organisateurs sont déconnectés (ils se reconnectent) ; liens de réinitialisation en cours invalidés. Sans gravité |
| `DB_PASSWORD` | `ALTER USER convivio WITH PASSWORD '...';` dans psql, PUIS mettre à jour `.env` | Redémarrage requis. Faire les deux dans la foulée sinon le backend perd la base |
| `BREVO_API_KEY` | Dashboard Brevo → SMTP & API → régénérer | Aucun (nouvelle clé immédiatement active) |
| `STRIPE_SECRET_KEY` | Dashboard Stripe → Développeurs → Clés → « Roll key » | Stripe laisse 12 h de recouvrement — mettre à jour `.env` dans la journée |
| `STRIPE_WEBHOOK_SECRET` | Recréé si l'endpoint webhook est recréé ; sinon inchangé | — |
| `CINETPAY_API_KEY` | Back-office CinetPay → Intégration | Vérifier un paiement test après |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` (R2/B2) | Console du fournisseur → nouvelles clés, supprimer les anciennes | Mettre à jour `.env` avant suppression des anciennes |
| `UMAMI_SECRET` | Nouvelle chaîne aléatoire | Sessions du dashboard Umami invalidées |

**Procédure (fenêtre calme, ~15 min) :**

```bash
cd /root/convivio
cp .env .env.avant-rotation-$(date +%Y%m%d)   # filet de sécurité local (chmod 600)
nano .env                                      # remplacer les valeurs une à une
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml logs backend --tail 20   # démarre sans erreur ?
# Vérifier : connexion à l'app, envoi d'un e-mail (reset mdp), paiement test.
rm .env.avant-rotation-*                       # une fois tout validé
```

## 3. Règle de cycle de vie Backblaze B2 (console web, 2 min)

1. backblaze.com → connexion → **Buckets** → bucket des sauvegardes.
2. **Lifecycle Settings** → choisir **« Keep only the last version of the file »**
   (suppression des versions masquées après 1 jour).
3. Sans cette règle, le `rclone delete` du backup.sh ne fait que masquer les
   fichiers : l'espace facturé ne diminue pas.

## 4. Rappels périodiques

| Quoi | Quand | Référence |
|---|---|---|
| Test de restauration (`scripts/test_restauration.sh`) | Trimestriel — prochain : **octobre 2026** | OPS-01 |
| Revue KPI (Umami + Sentry + pilote) → réordonner la ROADMAP | Mensuel | ROADMAP.md §comment |
| Vérifier `convivio-purge.log` et `convivio-backup.log` | Hebdo (30 s) | N4 / OPS-01 |
| Rotation des secrets | Annuel, ou après tout soupçon de fuite | §2 |

## Pré-vol J-2 (veille jour J)

Le mardi au calme, on parcourt les événements des 5 jours à venir et on
vérifie **ce qui ne se répare qu'avant** : invitations réellement générées,
code de porte trop faible, quota du plan dépassé, fuseau manquant.

```bash
# À blanc d'abord — un cron doit pouvoir se répéter sans conséquence :
docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m veille_jour_j --dry-run

# Puis le cron du mardi 9h (assez tôt pour réparer avant le week-end) :
crontab -e
0 9 * * 2 docker compose -f /root/convivio/docker-compose.prod.yml exec -T backend python -m veille_jour_j >> /var/log/convivio-prevol.log 2>&1
```

Deux sorties :

- **le digest ops**, envoyé à `ADMIN_EMAIL` (vide = pas d'envoi). Il compte,
  il ne nomme jamais : « 12 invités sans invitation générée », jamais
  lesquels ;
- **un mot à l'organisateur**, uniquement s'il y a une anomalie. Un événement
  sain ne reçoit rien — un e-mail hebdomadaire « tout va bien » finit en
  dossier spam.

**La semaine vide est une information.** Quand aucune fête ne tombe dans la
fenêtre, le digest le dit en toutes lettres : « Rien avant le … Déploie, dors,
pars. » C'est le seul monitoring qui donne le droit de débrancher — une
supervision classique ne sait dire que « rien pour l'instant ».

**Ce qui n'est PAS livré :** le battement en direct (détecter qu'un événement
n'a jamais commencé, ou s'est arrêté net). Il manque la ligne de base — combien
de minutes séparent normalement `heure_reception` du premier scan. Sans elle,
un détecteur de silence n'a pas de seuil et ne fera que crier au loup. Cette
mesure est aussi le critère go/no-go n°1 de BIZ-01 : une requête, deux réponses.

**Ce qui reste hors de portée :** la supervision de l'infrastructure elle-même
(le VPS est-il vivant ? le certificat ? le disque ?) exige une sonde
**externe** — une machine ne peut pas signaler sa propre mort. Sujet distinct,
à ne pas ranger dans le pré-vol métier.

---

## Régler les frais de cagnotte sur le VRAI relevé

**À faire avant la première cagnotte encaissée en production.** Tant que ce
n'est pas fait, la plateforme peut perdre de l'argent à chaque don sans qu'aucun
signal ne le dise : rien ne plante, les chiffres sont simplement faux.

### Pourquoi la grille publique ne suffit pas

Stripe affiche 2,9 % + 0,30 $. Un relevé réel a montré **120,90 $ nets pour
125 $ encaissés**, soit environ **3,3 %**. L'écart vient de ce que la grille
n'inclut pas : cartes émises à l'étranger (+1,5 % chez Stripe), conversion de
devise (+2 %), et parfois un supplément par mode de paiement. Or la clientèle
visée — diaspora en Amérique du Nord, familles en Afrique de l'Ouest — est
précisément celle qui paie avec des cartes étrangères. **Le cas « majoré » est
le cas normal ici, pas l'exception.**

### La mesure

1. Dans le tableau de bord Stripe, ouvrir **un paiement réel** (pas la grille
   tarifaire) et relever `montant` et `frais`.
2. Recommencer sur **trois paiements de devises et d'origines différentes**.
   Un seul échantillon ne distingue pas le taux du supplément fixe.
3. Résoudre : `frais = montant × pourcent + fixe`. Avec deux montants
   différents dans la même devise, les deux inconnues se déduisent.
4. Écrire le résultat dans `.env`, **arrondi vers le haut** — mieux vaut
   quelques centimes de marge qu'une perte silencieuse :

   ```
   FRAIS_POURCENT_CAD=0.034
   FRAIS_FIXE_CAD=0.30
   ```

5. `./scripts/deployer.sh`, puis vérifier le décompte affiché sur un don test.

### Ce que ces variables ne font PAS

Elles ne changent **rien** à ce que Stripe prélève. Elles servent à ce que le
montant annoncé au donateur corresponde à ce qui arrive réellement aux mariés.
Un taux sous-estimé ici ne coûte rien à Stripe : il coûte à la plateforme, qui
reverse un net qu'elle n'a pas encaissé.

### À revérifier

À chaque changement de grille Stripe, à chaque nouvelle devise ouverte, et
**une fois par trimestre** — la répartition des cartes étrangères dans le
volume évolue avec la clientèle, et le taux moyen constaté avec elle.
