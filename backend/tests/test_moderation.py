"""
La modération doit REFUSER, pas seulement masquer.

Le défaut que ces tests exposent
---------------------------------
`galerie_upload` écrit la photo dans le stockage AVANT de la soumettre au
filtre, puis se contente de marquer le média `statut="rejete"`. Le listage
(`noms_visibles`) l'exclut bien, mais `galerie_image` sert n'importe quel
fichier par son nom, sans jamais regarder son statut.

Conséquence, en enchaînant :
  1. quelqu'un dépose une image interdite sur la galerie d'un mariage ;
  2. le serveur la refuse et répond `publie: false` ;
  3. la même réponse lui rend le nom du fichier, donc son URL ;
  4. l'image est servie, sur le domaine des mariés, indéfiniment.

Elle n'apparaît nulle part dans la galerie — ce qui la rend plus utile encore
à qui veut un hébergement discret et déniable. Le refus était décoratif.

Activer une IA de modération sans corriger ça aurait AGGRAVÉ la situation :
on aurait fabriqué l'illusion d'une protection tout en distribuant l'adresse
exacte du fichier refusé.
"""

import io

import pytest
from PIL import Image

# ⚠ CET IMPORT DOIT VENIR EN PREMIER, avant `config` et avant tout module de
# l'application. `tests/test_api.py` fixe DATABASE_URL sur une base SQLite
# temporaire AU MOMENT DE SON IMPORT, puis importe l'app. Importer `config`
# avant lui fait lire la vraie DATABASE_URL de l'environnement : les tests
# tournent alors sur une base qui n'a pas le schéma courant, et échouent sur
# un « no such column » qui n'a rien à voir avec ce qu'on teste.
from tests.test_api import _inscrire, _auth, client  # noqa: E402,F401

import config as _config  # noqa: E402
import moderation_provider  # noqa: E402


class _ProviderQuiRefuse(moderation_provider.ModerationProvider):
    def verifier(self, image_bytes):
        return {"ok": False, "raison": "test"}


@pytest.fixture
def moderation_refusante(monkeypatch):
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "MODERATION_IMAGES", "fake")
    monkeypatch.setattr(moderation_provider, "get_moderation_provider",
                        lambda: _ProviderQuiRefuse())


def _photo_valide(graine=7):
    """Une image assez nette pour passer le filtre de flou."""
    img = Image.new("RGB", (400, 400))
    px = img.load()
    for x in range(400):
        for y in range(400):
            px[x, y] = (255, 255, 255) if (x // 8 + y // 8 + graine) % 2 else (0, 0, 0)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_photo_refusee_n_est_pas_servie(client, moderation_refusante):
    """LE test. Une photo rejetée ne doit pas être téléchargeable par son URL."""
    j = _inscrire(client, "moderation-1@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": "2027-06-01"}).get_json()

    r = client.post(f"/api/galerie/{ev['id']}",
                    data={"photo": (_photo_valide(), "p.png")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    corps = r.get_json()
    assert corps["publie"] is False, "la photo aurait dû être refusée"

    # Le nom ne doit PAS être rendu : c'est l'adresse du fichier refusé.
    assert not corps.get("photo"), \
        "la réponse livre l'URL de la photo qu'elle vient de refuser"


def test_photo_refusee_inaccessible_meme_en_devinant_le_nom(client, moderation_refusante):
    """Défense en profondeur : même en connaissant le nom, l'accès est refusé.

    Le nom peut fuiter autrement (journaux, sauvegarde, capture d'écran d'une
    ancienne version). La vérification doit vivre au service du fichier, pas
    seulement dans ce qu'on répond à l'auteur du dépôt.
    """
    from db import SessionLocal
    from models import Media
    from sqlalchemy import select

    j = _inscrire(client, "moderation-2@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": "2027-06-01"}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_valide(11), "p.png")},
                content_type="multipart/form-data")

    s = SessionLocal()
    try:
        media = s.scalar(select(Media).where(Media.evenement_id == ev["id"]))
        assert media is not None and media.statut == "rejete"
        nom = media.nom_fichier
    finally:
        SessionLocal.remove()

    rep = client.get(f"/api/galerie/{ev['id']}/{nom}")
    assert rep.status_code == 404, \
        f"une photo rejetée reste servie (HTTP {rep.status_code})"


def test_organisateur_peut_voir_ce_qui_a_ete_refuse(client, moderation_refusante):
    """Le refus ne doit pas être un trou noir.

    L'organisateur est le responsable de traitement : c'est lui qui arbitre.
    Un filtre automatique qui supprime sans recours transformerait un
    faux positif — une tenue traditionnelle, une photo de plage, un enfant au
    bain — en photo de mariage perdue, sans que personne ne sache pourquoi.
    """
    from db import SessionLocal
    from models import Media
    from sqlalchemy import select

    j = _inscrire(client, "moderation-3@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": "2027-06-01"}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_valide(13), "p.png")},
                content_type="multipart/form-data")

    s = SessionLocal()
    try:
        nom = s.scalar(select(Media).where(Media.evenement_id == ev["id"])).nom_fichier
    finally:
        SessionLocal.remove()

    # Authentifié comme propriétaire : l'accès est accordé.
    assert client.get(f"/api/galerie/{ev['id']}/{nom}",
                      headers=_auth(j)).status_code == 200


def test_la_galerie_publique_ne_liste_pas_la_photo_refusee(client, moderation_refusante):
    j = _inscrire(client, "moderation-4@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": "2027-06-01"}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_valide(17), "p.png")},
                content_type="multipart/form-data")
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == []


def test_fake_reste_interdit_en_production():
    """Un fournisseur factice en production annoncerait une modération absente."""
    avant_env, avant_nom = _config.ENV, _config.MODERATION_IMAGES
    try:
        _config.ENV = "production"
        _config.MODERATION_IMAGES = "fake"
        with pytest.raises(RuntimeError):
            moderation_provider.get_moderation_provider()
    finally:
        _config.ENV, _config.MODERATION_IMAGES = avant_env, avant_nom
