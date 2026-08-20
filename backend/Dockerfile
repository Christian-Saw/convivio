# Backend Flask — image de production
#
# ⚠ LE CONTEXTE DE BUILD EST LA RACINE DU DÉPÔT, pas `backend/`.
#   Voir docker-compose.prod.yml (`context: .` + `dockerfile: backend/Dockerfile`).
#
# Pourquoi ce changement (2026-08-11, en branchant l'API du studio)
# ------------------------------------------------------------------
# `carte_document` lit `polices/registre.json` et `ornements/registre.json` À
# L'IMPORT, et lève si l'un manque — délibérément : sans registre, la liste
# blanche serait vide et toute carte refusée en silence. Ces deux dossiers, plus
# `modeles/`, vivent à la RACINE du dépôt, parce qu'ils sont la source unique
# partagée avec le service de rendu Node.
#
# Avec l'ancien contexte (`build: ./backend`), ils n'entraient pas dans l'image.
# La première ligne `import carte_document` dans `app.py` aurait donc tué le
# backend entier au démarrage en production — pas le studio, TOUT le backend.
# Découvert en regardant ce Dockerfile, pas en exécutant les tests : sur le
# poste, les fichiers sont là.
FROM python:3.11-slim

# Dependances systeme : polices (rendu des invitations), libs Pillow/pdfplumber.
# fonts-noto-core  : alphabet arabe (Noto Naskh/Sans Arabic).
# fonts-noto-cjk   : ideogrammes chinois (Noto Sans/Serif CJK).
RUN apt-get update && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
        fonts-noto-core \
        fonts-noto-cjk \
        libjpeg62-turbo \
        zlib1g \
        libfreetype6 \
    && rm -rf /var/lib/apt/lists/*

# On reproduit la disposition du DEPOT dans l'image (/app/backend, /app/polices,
# /app/modeles, /app/ornements) au lieu de tout aplatir. Les modules resolvent
# leurs chemins par `dirname(dirname(__file__))` : garder la meme forme des deux
# cotes evite d'avoir a raisonner deux fois sur les memes chemins.
WORKDIR /app/backend

COPY backend/requirements.txt backend/requirements.lock ./
# Met à jour pip/wheel (corrige les alertes des outils d'installation) puis installe.
RUN pip install --no-cache-dir --upgrade pip wheel
# Versions EPINGLEES : l'image doit etre reproductible. Un `docker build`
# relance dans six mois doit produire exactement le meme code — sinon un
# incident de production n'est pas rejouable.
RUN pip install --no-cache-dir -r requirements.lock

# Les sources partagees AVANT le code applicatif : elles changent bien moins
# souvent, donc le cache de couches tient plus longtemps.
COPY polices   /app/polices
COPY ornements /app/ornements
COPY modeles   /app/modeles

COPY backend/ /app/backend/

# Le registre doit etre lisible DANS l'image, et on le verifie a la
# construction plutot qu'au premier appel d'un organisateur. Un `import` qui
# echoue ici arrete le build ; le meme import qui echoue en production arrete
# le site.
RUN python -c "import carte_document, ornements, modeles; \
print('registres ok :', len(carte_document.POLICES), 'polices,', \
      len(carte_document.ORNEMENTS), 'ornements,', \
      len(modeles.structures()), 'structures')"

# Stockage persistant des invitations/photos (monter un volume en prod)
ENV STORAGE_DIR=/data/storage
RUN mkdir -p /data/storage

EXPOSE 5000

# create_app() applique les migrations au demarrage via entrypoint (voir compose)
CMD ["gunicorn", "app:create_app()", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "120"]
