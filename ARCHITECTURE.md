# Convivio — Architecture & guide de maintenance

Ce document explique comment le projet est organisé et comment y intervenir sans rien
casser. Objectif : qu'une nouvelle personne (ou toi dans six mois) puisse ajouter une
fonctionnalité en suivant des recettes claires.

---

## 1. Vue d'ensemble

Convivio est un SaaS multi-tenant de gestion d'événements (invitations à QR signé, RSVP,
plan de table, cagnotte, galerie, pointage à l'entrée).

```
Navigateur (React/Vite)  ──HTTP──►  API Flask  ──►  PostgreSQL
        │                               │
        │                               ├─► Stockage fichiers (photos, invitations)
        │                               ├─► Stripe (paiements carte) / CinetPay (mobile money)
        └─ Caddy (HTTPS + reverse proxy)└─► Brevo (e-mails) · Sentry (erreurs) · Umami (analytics)
```

- **Backend** : Flask (pattern *app factory*), SQLAlchemy 2.0, Alembic, gunicorn.
- **Frontend** : Vite + React 18 + React Router 6 + MUI 5.
- **Prod** : Docker Compose + Caddy (HTTPS auto). Voir `GUIDE_DEPLOIEMENT.md`.

---

## 2. Arborescence

```
backend/
  app.py            # TOUTES les routes HTTP (create_app) — point d'entrée de l'API
  models.py         # Modèles SQLAlchemy (la « forme » de la base)
  config.py         # Configuration via variables d'environnement
  db.py             # Session SQLAlchemy
  security.py       # Auth (jetons), décorateurs auth_required / tenant_required
  qr_signing.py     # Signature/vérification HMAC des QR codes
  payments.py       # Fournisseurs de paiement (Stripe, CinetPay, Fake) — provider pattern
  invitations.py    # Génération des images d'invitation (Pillow)
  mailer.py         # Envoi d'e-mails (API Brevo)
  storage.py        # Lecture/écriture des fichiers
  types_evenement.py# Libellés/textes par type d'événement (mariage, gala…)
  migrations/versions/  # Migrations Alembic incrémentales et IDEMPOTENTES (0001 → 00NN)
  tests/test_api.py # Tests d'intégration de l'API

frontend/src/
  App.jsx           # Déclaration des routes (lazy)
  routes/prefetch.js# Source unique : table des pages + préchargement (perf navigation)
  api/client.js     # Client HTTP + cache mémoire des lectures (SWR)
  auth/             # Contexte d'authentification
  pages/            # Un fichier par écran
  components/       # Composants réutilisables
  theme/, theme.js  # Thème MUI (clair/sombre)
```

---

## 3. Conventions importantes

1. **Les migrations sont idempotentes.** Chaque migration vérifie l'existence de la
   colonne/index avant de l'ajouter. On ne fait JAMAIS `alembic downgrade -v` en prod ;
   on ajoute toujours une nouvelle migration. Elles s'appliquent au démarrage du backend.
2. **Multi-tenant = isolation par `tenant_required`.** Toute route qui touche un événement
   passe par ce décorateur, qui charge `g.compte` et `g.evenement` et garantit que le
   compte connecté possède bien l'événement. Ne jamais requêter un événement sans ça.
3. **Les QR sont signés (HMAC par événement).** Un QR d'un autre événement est rejeté.
   Ne pas contourner `qr_signing`.
4. **Paiements = provider pattern.** `get_provider(devise)` choisit Stripe (CAD/USD/EUR)
   ou CinetPay (XOF). Pour ajouter un fournisseur, on implémente la même interface.
5. **Front : une page = un fichier dans `pages/` + une ligne dans `routes/prefetch.js`.**
6. **Les variables d'environnement** se déclarent dans `config.py` ET, en prod, dans le
   bloc `environment:` du service `backend` de `docker-compose.prod.yml` (sinon elles
   n'atteignent pas le conteneur — erreur classique).

---

## 4. Recettes (les gestes courants)

### Ajouter un champ à un événement
1. `models.py` : ajouter la colonne au modèle `Evenement` + l'exposer dans `to_dict()`.
2. `backend/migrations/versions/` : créer `00NN_mon_champ.py` (copier une migration
   existante comme `0010_police.py` — garder le motif idempotent et `down_revision`).
3. `app.py` : si le champ est modifiable, l'ajouter à la liste blanche de
   `modifier_evenement`.
4. Front : ajouter le contrôle dans la page concernée (souvent `EventDetail.jsx`).

### Ajouter un endpoint API
1. `app.py` : déclarer la route dans `create_app`, avec le bon décorateur de sécurité
   (`@sec.tenant_required` pour les données d'un événement, `@sec.auth_required` pour le
   compte, rien + `@limiter.limit(...)` pour le public).
2. `frontend/src/api/client.js` : ajouter la fonction d'appel (les GET sont mis en cache
   automatiquement ; les écritures vident le cache).
3. `tests/test_api.py` : ajouter un test.

### Ajouter une page (écran)
1. Créer `frontend/src/pages/MaPage.jsx`.
2. `routes/prefetch.js` : ajouter une entrée dans `importeurs` ET une ligne dans `ROUTES`
   (pour le préchargement au survol).
3. `App.jsx` : `const MaPage = lazy(importeurs.MaPage);` + la balise `<Route>`.

### Ajouter un fournisseur de paiement
Implémenter une classe dans `payments.py` avec `creer_paiement(...)` /
`verifier_paiement(...)`, puis l'aiguiller dans `get_provider()`.

---

## 5. Lancer, tester, déployer

```bash
# Backend (tests)
cd backend && python -m pytest -q

# Frontend (build de prod)
cd frontend && npm run build

# Déploiement (sur le VPS)
git pull
docker compose -f docker-compose.prod.yml up -d --build
# Les migrations Alembic s'appliquent automatiquement au démarrage du backend.
```

Détails complets : `GUIDE_DEPLOIEMENT.md`.

---

## 6. Performance — ce qui rend l'app rapide

- **Navigation quasi instantanée** : `routes/prefetch.js` précharge tous les chunks de
  page à l'inactivité du navigateur + au survol des liens ; `api/client.js` met en cache
  les lectures (stale-while-revalidate, 20 s) et vide le cache à chaque écriture.
- **Base de données** : index sur les clés étrangères chaudes (ex. `arrivees.invite_id`
  est UNIQUE → pas de double-pointage et lookup en O(log n) à chaque scan).
- **Images d'invitation** : générées avec Pillow. Pour de très gros volumes, prévoir à
  terme une génération asynchrone (chantier identifié, non bloquant aujourd'hui).

---

## 7. Pièges connus (à garder en tête)

- Oublier d'ajouter une variable d'env au `docker-compose.prod.yml` (cf. §3.6).
- Modifier le `Caddyfile` sans recharger Caddy (`up -d --force-recreate caddy`).
- Recréer le backend avec une ancienne image après un changement d'env →
  utiliser `up -d --build`.
- La cagnotte encaisse aujourd'hui sur le compte Stripe de la plateforme ; un vrai
  reversement multi-tenant nécessitera Stripe Connect (non implémenté).
```
