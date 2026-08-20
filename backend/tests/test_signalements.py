"""
Le signalement par les invités : masquer vite, sans jamais nommer personne.

Ces tests protègent trois disciplines aussi importantes que le mécanisme :
l'anonymat de celui qui signale, l'invisibilité publique du signalement, et
la réversibilité du masquage. Chacune, perdue, transformerait un dispositif
de protection en machine à brouilles de famille.
"""

# ⚠ Import en premier : tests/test_api.py fixe DATABASE_URL sur une base
# temporaire au moment de son import (cf. tests/test_moderation.py).
from tests.test_api import _inscrire, _auth, client  # noqa: F401
from tests.test_moderation import _photo_valide  # noqa: F401

import pytest  # noqa: E402

import config as _config  # noqa: E402


@pytest.fixture
def mur(monkeypatch):
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "SIGNALEMENTS_MASQUAGE", 3)


def _evenement_avec_photo(client, email, graine=3):
    j = _inscrire(client, email)
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": "2027-06-01"}).get_json()
    r = client.post(f"/api/galerie/{ev['id']}",
                    data={"photo": (_photo_valide(graine), "p.png")},
                    content_type="multipart/form-data").get_json()
    assert r["publie"] is True, "la photo de départ doit être publiée"
    return j, ev["id"], r["photo"]


def _signaler(client, ev, photo, empreinte):
    return client.post(f"/api/galerie/{ev}/{photo}/signaler",
                       json={"empreinte": empreinte})


# ---------------------------------------------------------------------------
# Le mécanisme
# ---------------------------------------------------------------------------
def test_sous_le_seuil_la_photo_reste_visible(client, mur):
    """Deux signalements ne suffisent pas. Un désaccord n'est pas un verdict."""
    j, ev, photo = _evenement_avec_photo(client, "sig-1@test.com", 3)
    for e in ("aa", "bb"):
        assert _signaler(client, ev, photo, e).status_code == 200
    assert client.get(f"/api/galerie/{ev}").get_json()["photos"] == [photo]
    assert client.get(f"/api/galerie/{ev}/{photo}").status_code == 200


def test_au_seuil_la_photo_disparait_vraiment(client, mur):
    """Trois invités distincts : la photo quitte la galerie ET cesse d'être servie."""
    j, ev, photo = _evenement_avec_photo(client, "sig-2@test.com", 5)
    for e in ("aa", "bb", "cc"):
        assert _signaler(client, ev, photo, e).status_code == 200
    assert client.get(f"/api/galerie/{ev}").get_json()["photos"] == []
    # Le masquage doit valoir aussi pour qui connaît l'URL — sinon il n'a
    # masqué que la vignette.
    assert client.get(f"/api/galerie/{ev}/{photo}").status_code == 404


def test_le_meme_invite_ne_compte_qu_une_fois(client, mur):
    """Trois clics d'une seule personne ne masquent rien."""
    j, ev, photo = _evenement_avec_photo(client, "sig-3@test.com", 7)
    for _ in range(3):
        assert _signaler(client, ev, photo, "toujours-le-meme").status_code == 200
    assert client.get(f"/api/galerie/{ev}").get_json()["photos"] == [photo]


# ---------------------------------------------------------------------------
# Les disciplines — ce qui ne doit JAMAIS fuiter
# ---------------------------------------------------------------------------
def test_la_reponse_au_signalement_ne_dit_rien(client, mur):
    """Ni compteur, ni statut, ni « déjà signalé ».

    Une réponse qui varierait apprendrait à l'auteur d'un abus combien de
    signalements il a placés, et à l'auteur d'une photo qu'elle vient d'être
    masquée — en pleine réception.
    """
    j, ev, photo = _evenement_avec_photo(client, "sig-4@test.com", 11)
    corps = []
    for e in ("aa", "aa", "bb", "cc", "dd"):
        corps.append(_signaler(client, ev, photo, e).get_json())
    assert all(c == {"ok": True} for c in corps), \
        f"la réponse varie selon l'état : {corps}"


def test_l_organisateur_voit_des_nombres_jamais_des_noms(client, mur):
    """Savoir QUI a signalé la photo de qui serait une brouille pour dix ans."""
    j, ev, photo = _evenement_avec_photo(client, "sig-5@test.com", 13)
    for e in ("empreinte-de-tata", "empreinte-du-cousin", "empreinte-du-voisin"):
        _signaler(client, ev, photo, e)

    vue = client.get(f"/api/evenements/{ev}/signalements", headers=_auth(j)).get_json()
    assert len(vue["photos"]) == 1
    entree = vue["photos"][0]
    assert entree["signalements"] == 3 and entree["origine"] == "invites"
    brut = str(vue)
    for empreinte in ("tata", "cousin", "voisin"):
        assert empreinte not in brut, f"l'empreinte « {empreinte} » fuite vers l'organisateur"


def test_le_public_ne_voit_aucun_compteur(client, mur):
    """Afficher « 2 signalements » sur une photo serait déjà une accusation."""
    j, ev, photo = _evenement_avec_photo(client, "sig-6@test.com", 17)
    _signaler(client, ev, photo, "aa")
    public = str(client.get(f"/api/galerie/{ev}").get_json())
    assert "signal" not in public.lower()
    inter = str(client.get(f"/api/galerie/{ev}/interactions").get_json())
    assert "signal" not in inter.lower()


def test_le_pouls_live_ne_bouge_pas_sur_un_signalement(client, mur):
    """Le compteur du battement ferait vibrer la galerie de tous les invités.

    C'est la raison pour laquelle les signalements ne sont PAS rangés dans la
    table `interactions`.
    """
    j, ev, photo = _evenement_avec_photo(client, "sig-7@test.com", 19)
    avant = client.get(f"/api/galerie/{ev}/pouls").get_json()
    _signaler(client, ev, photo, "aa")
    apres = client.get(f"/api/galerie/{ev}/pouls").get_json()
    assert avant["i"] == apres["i"], "un signalement a bougé le compteur public"


# ---------------------------------------------------------------------------
# La réversibilité — ce qui rend le seuil bas acceptable
# ---------------------------------------------------------------------------
def test_l_organisateur_retablit_et_ca_tient(client, mur):
    """Rétablir doit EFFACER les signalements.

    Sinon le signalement suivant re-masquerait aussitôt, et la décision de
    l'organisateur ne tiendrait pas : c'est lui qui arbitre, pas le compteur.
    """
    j, ev, photo = _evenement_avec_photo(client, "sig-8@test.com", 23)
    for e in ("aa", "bb", "cc"):
        _signaler(client, ev, photo, e)
    vue = client.get(f"/api/evenements/{ev}/signalements", headers=_auth(j)).get_json()
    media_id = vue["photos"][0]["id"]

    assert client.post(f"/api/evenements/{ev}/signalements/{media_id}/retablir",
                       headers=_auth(j)).status_code == 200
    assert client.get(f"/api/galerie/{ev}").get_json()["photos"] == [photo]

    # Un quatrième signalement ne doit pas suffire à re-masquer.
    _signaler(client, ev, photo, "dd")
    assert client.get(f"/api/galerie/{ev}").get_json()["photos"] == [photo]


def test_l_organisateur_voit_la_photo_masquee(client, mur):
    """Arbitrer sans voir serait signer les yeux fermés."""
    j, ev, photo = _evenement_avec_photo(client, "sig-9@test.com", 29)
    for e in ("aa", "bb", "cc"):
        _signaler(client, ev, photo, e)
    assert client.get(f"/api/galerie/{ev}/{photo}", headers=_auth(j)).status_code == 200


def test_un_autre_compte_ne_peut_ni_voir_ni_retablir(client, mur):
    """L'isolation multi-tenant vaut aussi pour cet écran."""
    j, ev, photo = _evenement_avec_photo(client, "sig-10@test.com", 31)
    for e in ("aa", "bb", "cc"):
        _signaler(client, ev, photo, e)
    intrus = _inscrire(client, "intrus-sig@test.com")
    assert client.get(f"/api/evenements/{ev}/signalements",
                      headers=_auth(intrus)).status_code == 404
    assert client.get(f"/api/galerie/{ev}/{photo}", headers=_auth(intrus)).status_code == 404


def test_signalement_sans_empreinte_refuse(client, mur):
    j, ev, photo = _evenement_avec_photo(client, "sig-11@test.com", 37)
    assert client.post(f"/api/galerie/{ev}/{photo}/signaler",
                       json={}).status_code == 400
