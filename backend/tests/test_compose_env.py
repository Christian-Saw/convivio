"""
Le contrat entre `.env` et le conteneur.

Le bug que ce fichier empêche de revenir
-----------------------------------------
`config.py` lit une cinquantaine de variables d'environnement. Le conteneur
backend n'en reçoit que celles qui sont explicitement listées dans le bloc
`environment:` de `docker-compose.prod.yml`. Rien, dans Docker comme dans
Python, ne signale l'écart : une variable absente du compose devient
simplement une valeur par défaut, en silence, à chaud, en production.

Le 2026-08-04 on a découvert que `FRAIS_POURCENT_*` et `COMMISSION_POURCENT`
n'étaient pas passés. Conséquence exacte : le correctif qui rend la plateforme
neutre sur les frais de cagnotte était inopérant en production, et le taux
réel (~3,3 % constaté sur relevé) ne pouvait pas être corrigé sans reconstruire
l'image. On perdait de l'argent à chaque don, sans aucun signal.

Même famille de défaut sur `CARTON_ACTIF` et `LIVRAISON_PRO_ACTIF` : le script
de déploiement AVERTISSAIT quand ils valaient 1 dans `.env`, alors qu'ils
n'avaient aucun effet. Un avertissement sur un levier débranché est pire que
pas d'avertissement : il fabrique la confiance qu'il devrait donner.

Pourquoi une liste explicite plutôt que « toutes les variables de config.py »
------------------------------------------------------------------------------
Beaucoup de variables sont des réglages internes qu'on ne veut PAS voir
manipulés depuis un `.env` (seuils d'image, TTL de jetons). Les exiger toutes
rendrait le compose illisible et le test bruyant, donc ignoré. On ne garde ici
que celles dont un changement sans redéploiement a une conséquence réelle :
l'argent, les interrupteurs de fonctionnalité, et les limites qu'on veut
pouvoir resserrer pendant un incident.

Ajouter une variable à cette liste est une décision : elle dit « un exploitant
doit pouvoir changer ça à 3 h du matin sans reconstruire l'image ».
"""

import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
COMPOSE = RACINE / "docker-compose.prod.yml"

# Ce qui coûte de l'argent, ce qui vend une fonction, ce qui protège le site.
REGLABLES_SANS_REDEPLOIEMENT = [
    # L'argent. Un écart ici se paie en euros, à chaque don, sans alerte.
    "FRAIS_POURCENT_CAD", "FRAIS_POURCENT_USD", "FRAIS_POURCENT_EUR",
    "FRAIS_POURCENT_XOF", "FRAIS_POURCENT_DEFAUT",
    "FRAIS_FIXE_CAD", "FRAIS_FIXE_USD", "FRAIS_FIXE_EUR",
    "FRAIS_FIXE_XOF", "FRAIS_FIXE_DEFAUT",
    "COMMISSION_POURCENT",
    # Les interrupteurs. Un drapeau qui ment est pire qu'un drapeau absent.
    "CARTON_ACTIF", "LIVRAISON_PRO_ACTIF", "MUR_SOUVENIRS_ACTIF",
    # Les limites, qu'on veut resserrer pendant un incident.
    "MAX_UPLOAD", "RATE_LIMIT_AUTH", "RATE_LIMIT_UPLOAD", "RATE_LIMIT_CODES",
]


@pytest.fixture(scope="module")
def compose():
    if not COMPOSE.exists():
        pytest.skip("docker-compose.prod.yml absent de cette arborescence")
    return COMPOSE.read_text(encoding="utf-8")


@pytest.mark.parametrize("nom", REGLABLES_SANS_REDEPLOIEMENT)
def test_variable_reglable_est_transmise_au_conteneur(compose, nom):
    """La variable doit apparaître comme clé du bloc `environment:`.

    On cherche `  NOM: ...` en début de ligne, pas une simple occurrence : le
    nom peut figurer dans un commentaire sans être transmis pour autant, et
    c'est précisément l'illusion qu'on veut casser.
    """
    assert re.search(rf"^\s+{nom}:\s", compose, re.M), (
        f"{nom} est lue par config.py mais n'est pas transmise au conteneur "
        f"backend. La définir dans .env n'aura AUCUN effet : le code retombera "
        f"sur sa valeur par défaut, en silence."
    )


def test_trappe_du_limiteur_reste_hors_du_compose(compose):
    """ALLOW_MEMORY_RATE_LIMIT ne doit PAS être exposée.

    Elle autorise le démarrage sans Redis, avec un compteur par worker : la
    limitation devient trois fois plus permissive qu'annoncée, sans que rien
    ne le dise. C'est un geste de dépannage conscient, pas un réglage qu'on
    hérite d'un fichier `.env` recopié.
    """
    assert not re.search(r"^\s+ALLOW_MEMORY_RATE_LIMIT:", compose, re.M), (
        "ALLOW_MEMORY_RATE_LIMIT ne doit pas être passée par le compose : "
        "elle dégrade la limitation de débit sans le dire."
    )


def test_obligatoires_du_compose_sont_documentees(compose):
    """`${VAR}` sans valeur par défaut = obligatoire. Il doit y en avoir peu.

    Chacune est un déploiement qui casse si elle manque. `deployer.sh` extrait
    cette même liste du compose pour ses contrôles préalables : ce test fige
    la convention dont il dépend.
    """
    obligatoires = set(re.findall(r"\$\{([A-Z_][A-Z0-9_]*)\}", compose))
    attendues = {"DOMAIN", "ACME_EMAIL", "APP_SECRET_KEY", "DB_PASSWORD",
                 "UMAMI_DB_PASSWORD", "UMAMI_SECRET"}
    assert obligatoires == attendues, (
        "La liste des variables obligatoires a changé. Si c'est voulu, mettre "
        "à jour ce test ET .env.recette ET la documentation de déploiement — "
        f"ajoutées : {obligatoires - attendues} / retirées : {attendues - obligatoires}"
    )
