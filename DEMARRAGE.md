# Démarrage de la plateforme

Deux façons de lancer le tout : **Docker** (recommandé, tout-en-un) ou
**manuel** (pour développer).

## Option A — Docker (toute la pile en une commande)

Prérequis : Docker + Docker Compose.

```bash
# À la racine du projet
cp backend/.env.example backend/.env        # ajuster si besoin
docker compose up --build
```

- Application : http://localhost:8080
- API : http://localhost:8080/api/sante

Le compose démarre PostgreSQL, applique les migrations Alembic, lance le
backend (gunicorn) et sert le front (nginx). Les données (base + invitations)
sont persistées dans des volumes Docker.

Variables utiles (à définir avant `up`, ou dans un fichier `.env` racine) :

```
DB_PASSWORD=...            # mot de passe PostgreSQL
APP_SECRET_KEY=...         # clé de signature des jetons (obligatoire en prod)
PUBLIC_BASE_URL=https://votre-domaine
CINETPAY_API_KEY=...       # vide = mode paiement factice (dev)
CINETPAY_SITE_ID=...
```

## Option B — Manuel (développement)

### Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head        # crée le schéma (ou laisse SQLite se créer en dev)
python app.py               # http://localhost:5000
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local  # VITE_API_URL=http://localhost:5000
npm run dev                 # http://localhost:5173
```

## Migrer les données de l'ancien système (mono-événement)

```bash
cd backend
DATABASE_URL=postgresql://... python migrate_sqlite_to_pg.py \
  --sqlite ../data/mariage.db \
  --email proprietaire@example.com --mot-de-passe "********" \
  --nom-marie YVES --nom-mariee LAURENTIA \
  --cle-hmac <clé_d_origine_si_QR_déjà_distribués>
```

## Tests

```bash
cd backend && APP_ENV=test python -m pytest -q
cd frontend && npm run build      # vérifie que le front compile
```

## Faire évoluer le schéma de base (après modification des modèles)

```bash
cd backend
alembic revision --autogenerate -m "description du changement"
alembic upgrade head
```
