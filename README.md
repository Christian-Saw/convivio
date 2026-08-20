# Convivio

Plateforme SaaS multi-tenant de gestion d'événements : invitation à code QR signé, RSVP, plan de table, cagnotte, galerie photo et pointage à l'entrée.

Conçue, développée et mise en production par une seule personne. En exploitation sur [conviviotech.com](https://conviviotech.com).

---

## Ce que le projet résout

Organiser un mariage ou un gala, c'est tenir une liste d'invités dans un tableur, envoyer des invitations une par une, ne pas savoir qui vient réellement, et improviser le contrôle à la porte le jour même. Convivio remplace ce bricolage par un cycle unique : l'invitation part avec un code QR signé, l'invité confirme sa présence, l'organisateur voit son plan de table se remplir, et le soir venu on scanne à l'entrée.

---

## Architecture

```
Navigateur (React / Vite)  ──HTTPS──►  API Flask  ──►  PostgreSQL
        │                                  │
        │                                  ├─► Stockage fichiers (photos, invitations)
        │                                  ├─► Stripe (carte) · CinetPay (mobile money)
        └─ Caddy (TLS + reverse proxy)     └─► Brevo (e-mail) · Sentry · Umami
```

| Couche | Technologies |
|---|---|
| Backend | Python, Flask (*app factory*), SQLAlchemy 2.0, Alembic, gunicorn |
| Frontend | React 18, Vite, React Router 6, MUI 5 |
| Données | PostgreSQL, Redis |
| Exploitation | Docker Compose, Caddy (TLS automatique), Sentry, Umami auto-hébergé |

`ARCHITECTURE.md` détaille l'arborescence, les conventions et les procédures d'intervention courantes. Les décisions structurantes sont consignées dans `docs/ADR-*.md`.

---

## Quatre décisions de conception qui valent la lecture

**1. L'isolation multi-tenant passe par un décorateur, pas par la discipline.**
Toute route qui touche un événement traverse `tenant_required`, qui charge le compte et l'événement puis vérifie que le premier possède bien le second. Aucune requête d'événement ne s'écrit sans lui. Faire de l'isolation une propriété du routage plutôt qu'une règle à retenir supprime la classe entière de bogues « j'ai oublié le `WHERE compte_id` ».

**2. Les codes QR sont signés par HMAC, avec une clé propre à chaque événement.**
Un QR valide pour un mariage est rejeté à la porte d'un autre. Sans cela, un identifiant d'invité deviné ou recyclé suffirait à entrer.

**3. Les fournisseurs de paiement sont derrière une interface commune.**
`get_provider(devise)` route vers Stripe pour CAD/USD/EUR et vers CinetPay pour le XOF (mobile money d'Afrique de l'Ouest). Ajouter un fournisseur, c'est implémenter la même interface — pas toucher au code appelant. Cette décision est ce qui rend le produit utilisable des deux côtés de l'Atlantique.

**4. Les migrations sont idempotentes et s'appliquent au démarrage.**
Chaque migration vérifie l'existence de la colonne ou de l'index avant de l'ajouter, et on n'exécute jamais de `downgrade` en production : on ajoute une migration. Le déploiement se réduit à `docker compose up -d`, sans étape manuelle à oublier sous pression.

---

## Mise en route locale

```bash
cp .env.production.example .env      # puis renseigner les valeurs
docker compose up -d                 # PostgreSQL + Redis
cd backend && pip install -r ../requirements.txt && flask run
cd frontend && npm install && npm run dev
```

`DEMARRAGE.md` donne la procédure complète. Aucune clé réelle n'est nécessaire : les fournisseurs de paiement et d'e-mail disposent d'un mode factice.

---

## Tests

```bash
cd backend && pytest tests/
```

Les tests d'intégration couvrent l'API : authentification, isolation entre comptes, signature et vérification des QR, cycle de paiement.

---

## Ce que ce dépôt ne contient pas

Le code d'exploitation, les documents commerciaux et les données d'événements réels restent privés. Les fichiers `.env.*.example` ne portent que des valeurs de remplacement.

---

## Licence

Code publié à des fins de démonstration et d'évaluation technique. Tous droits réservés — voir `LICENSE`.

---

**Christian Kevin Sawadogo** — Chicoutimi, Québec
Étudiant en génie informatique, Université du Québec à Chicoutimi
