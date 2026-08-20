# Backend multi-tenant — Plateforme de gestion d'invités

API REST (Flask + SQLAlchemy) qui transforme le système mono-événement
d'origine en plateforme multi-clients. C'est le backend que le front
React consommera.

## Ce qui est inclus (Sprint 0 + cœur du Sprint 1)

- **Secrets externalisés** : plus aucune clé en dur, tout vient de l'environnement (`config.py`, `.env.example`).
- **Clé HMAC unique par événement** : un QR d'un événement est rejeté par tout autre (vérifié par test).
- **Schéma multi-tenant PostgreSQL** : `comptes → evenements → invites / arrivees / paiements` (`models.py`, `schema.sql`).
- **Authentification** : inscription/connexion, mots de passe hachés (PBKDF2), jetons signés.
- **Isolation par tenant** : décorateur `tenant_required` — un compte ne voit jamais les données d'un autre.
- **Paiement abstrait + adaptateur CinetPay** : déblocage de l'événement uniquement par webhook serveur signé (`payments.py`).
- **Script de migration** SQLite → PostgreSQL (`migrate_sqlite_to_pg.py`).
- **Tests automatisés** (`tests/test_api.py`) : auth, isolation, QR par événement, double-scan, quota, paiement.

## Installation

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # ou .venv\Scripts\activate sous Windows
pip install -r requirements.txt
cp .env.example .env        # ajuster si besoin
```

## Lancer en développement (SQLite automatique)

```bash
python app.py
# API sur http://localhost:5000  — essayer GET /api/sante
```

## Lancer les tests

```bash
APP_ENV=test python -m pytest -q
```

> Note : la suite de tests Flask doit être exécutée dans cet environnement
> (elle nécessite les paquets de `requirements.txt`). La propriété de sécurité
> centrale — isolation du QR par événement — a déjà été validée
> indépendamment via `qr_signing.py`.

## Production (Render)

1. Provisionner une base PostgreSQL managée ; copier son URL dans `DATABASE_URL`.
2. Définir `APP_ENV=production`, `APP_SECRET_KEY`, et les variables CinetPay.
3. Démarrage : `gunicorn "app:create_app()" -b 0.0.0.0:$PORT`.

## Migration des données existantes

```bash
DATABASE_URL=postgresql://... python migrate_sqlite_to_pg.py \
  --sqlite ../data/mariage.db \
  --email proprietaire@example.com --mot-de-passe "********" \
  --nom-marie YVES --nom-mariee LAURENTIA \
  --cle-hmac <clé_d_origine_si_QR_déjà_distribués>
```

## Principaux points d'entrée de l'API

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/api/auth/inscription`, `/api/auth/connexion` | Comptes |
| GET/POST | `/api/evenements` | Lister / créer un événement |
| GET/PATCH/DELETE | `/api/evenements/{id}` | Gérer un événement |
| GET/POST | `/api/evenements/{id}/invites` | Invités |
| POST | `/api/evenements/{id}/verifier-qr` | Vérifier un QR (jour J) |
| POST | `/api/evenements/{id}/confirmer-arrivee` | Pointer une arrivée |
| GET | `/api/evenements/{id}/statistiques` | Taux de présence |
| POST | `/api/evenements/{id}/payer` | Initier un paiement |
| POST | `/api/paiement/webhook` | Callback agrégateur (source de vérité) |

## Prochaine étape

Front React (écrans : connexion, tableau de bord, création d'événement,
import invités, paiement, génération/partage) + portage du scanner mobile
et du dashboard temps réel sur cette API.
```
