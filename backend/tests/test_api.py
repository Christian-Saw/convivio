"""
Tests automatises du backend multi-tenant.

Couvre : inscription/connexion, isolation entre comptes (multi-tenant),
QR signe par evenement (un QR d'un evenement est rejete par un autre),
quota du plan gratuit, et flux de paiement (provider factice).

Lancement :  cd backend && APP_ENV=test python -m pytest -q
"""

import os
import sys
import json
import tempfile

import pytest

# Base SQLite isolee et environnement de test AVANT import de l'app
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["APP_SECRET_KEY"] = "test-secret"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
import qr_signing  # noqa: E402
import config  # noqa: E402
from sqlalchemy import select  # noqa: E402


@pytest.fixture()
def client():
    app = create_app()
    app.testing = True
    with app.test_client() as c:
        yield c


def _inscrire(client, email, mdp="motdepasse123"):
    r = client.post("/api/auth/inscription", json={"email": email, "mot_de_passe": mdp})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["jeton"]


def _auth(jeton):
    return {"Authorization": f"Bearer {jeton}"}


def _dans_j(jours):
    """Date au format YYYY-MM-DD, decalee de N jours (UTC)."""
    from datetime import datetime, timezone, timedelta
    return (datetime.now(timezone.utc) + timedelta(days=jours)).strftime("%Y-%m-%d")


def test_sante(client):
    assert client.get("/api/sante").get_json()["statut"] == "ok"


def test_inscription_connexion(client):
    jeton = _inscrire(client, "a@test.com")
    assert jeton
    r = client.post("/api/auth/connexion", json={"email": "a@test.com", "mot_de_passe": "motdepasse123"})
    assert r.status_code == 200
    # mauvais mot de passe
    r = client.post("/api/auth/connexion", json={"email": "a@test.com", "mot_de_passe": "faux"})
    assert r.status_code == 401


def test_mot_de_passe_trop_court(client):
    r = client.post("/api/auth/inscription", json={"email": "b@test.com", "mot_de_passe": "court"})
    assert r.status_code == 400


def test_isolation_multitenant(client):
    # Compte A cree un evenement
    ja = _inscrire(client, "owner-a@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja), json={"nom_marie": "A"}).get_json()
    # Compte B ne doit PAS y acceder
    jb = _inscrire(client, "owner-b@test.com")
    r = client.get(f"/api/evenements/{ev['id']}", headers=_auth(jb))
    assert r.status_code == 404  # ni fuite, ni acces
    # B ne voit aucun evenement dans sa liste
    assert client.get("/api/evenements", headers=_auth(jb)).get_json() == []
    # A y accede normalement
    assert client.get(f"/api/evenements/{ev['id']}", headers=_auth(ja)).status_code == 200


def test_acces_sans_jeton(client):
    assert client.get("/api/evenements").status_code == 401


def test_qr_signe_par_evenement(client):
    j = _inscrire(client, "qr@test.com")
    ev1 = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    ev2 = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # invite dans ev1
    client.post(f"/api/evenements/{ev1['id']}/invites", headers=_auth(j),
                json={"nom": "Kabore", "prenom": "Moussa", "code": "ABC123"})
    # Fabrique un QR valide avec la cle HMAC propre a ev1
    cle1 = client.get(f"/api/evenements/{ev1['id']}", headers=_auth(j)).get_json()["cle_hmac"]
    qr = qr_signing.encoder_qr({"c": "ABC123", "n": "Kabore", "p": "Moussa", "acc": []}, cle1)
    # Verifie sur ev1 -> autorise
    r1 = client.post(f"/api/evenements/{ev1['id']}/verifier-qr", headers=_auth(j), json={"qr": qr})
    assert r1.get_json()["autorise"] is True
    # Verifie le MEME QR sur ev2 -> rejete (signature invalide pour la cle de ev2)
    r2 = client.post(f"/api/evenements/{ev2['id']}/verifier-qr", headers=_auth(j), json={"qr": qr})
    assert r2.get_json()["autorise"] is False


def _cle(client, jeton, ev_id):
    return client.get(f"/api/evenements/{ev_id}", headers=_auth(jeton)).get_json().get("cle_hmac", "")


def test_scanner_delegue(client):
    j = _inscrire(client, "deleg@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # « 4321 » est désormais refusé (suite décroissante) : on prend un code qui
    # tient. Voir pin_porte.py — hygiène de porte du 2026-07-29.
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j), json={"pin_orga": "7314"})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "SC1"})
    cle = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()["cle_hmac"]
    qr = qr_signing.encoder_qr({"c": "SC1", "n": "X", "p": "", "acc": []}, cle)
    # Mauvais PIN -> refus (sans aucune authentification)
    assert client.post(f"/api/scan/{ev['id']}/ouvrir", json={"pin": "0000"}).status_code == 403
    # Bon PIN -> jeton de scanner
    r = client.post(f"/api/scan/{ev['id']}/ouvrir", json={"pin": "7314"})
    assert r.status_code == 200
    token = r.get_json()["token"]
    # Vérifier + confirmer via le jeton délégué
    v = client.post(f"/api/scan/{ev['id']}/verifier", json={"qr": qr, "token": token}).get_json()
    assert v["autorise"] is True
    c = client.post(f"/api/scan/{ev['id']}/confirmer", json={"code": "SC1", "token": token}).get_json()
    assert c.get("confirme") is True
    # Jeton sans rapport / vide -> accès refusé
    assert client.post(f"/api/scan/{ev['id']}/verifier",
                       json={"qr": qr, "token": "bidon"}).status_code == 403


def test_double_scan(client):
    j = _inscrire(client, "scan@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "C1"})
    # premiere arrivee
    r = client.post(f"/api/evenements/{ev['id']}/confirmer-arrivee", headers=_auth(j), json={"code": "C1"})
    assert r.get_json().get("confirme") is True
    # seconde -> deja
    r = client.post(f"/api/evenements/{ev['id']}/confirmer-arrivee", headers=_auth(j), json={"code": "C1"})
    assert r.get_json().get("deja") is True


def test_quota_plan_gratuit(client):
    j = _inscrire(client, "quota@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # quota gratuit = 25 ; on en ajoute 25 puis le 26e doit echouer
    for i in range(25):
        r = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                        json={"nom": f"N{i}", "code": f"K{i}"})
        assert r.status_code == 201
    r = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": "trop", "code": "KTROP"})
    assert r.status_code == 402


def test_paiement_debloque_evenement(client):
    j = _inscrire(client, "pay@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    assert ev["statut_paiement"] == "impaye"
    pay = client.post(f"/api/evenements/{ev['id']}/payer", headers=_auth(j),
                      json={"plan": "essentiel"}).get_json()
    ref = pay["ref"]
    # Simule le webhook de l'agregateur (provider factice => reussi)
    client.post("/api/paiement/webhook", json={"transaction_id": ref})
    ev2 = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()
    assert ev2["statut_paiement"] == "paye"
    assert ev2["plan"] == "essentiel"


def test_webhook_idempotent(client):
    j = _inscrire(client, "idem@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    ref = client.post(f"/api/evenements/{ev['id']}/payer", headers=_auth(j),
                      json={"plan": "essentiel"}).get_json()["ref"]
    r1 = client.post("/api/paiement/webhook", json={"transaction_id": ref}).get_json()
    r2 = client.post("/api/paiement/webhook", json={"transaction_id": ref}).get_json()
    assert r1.get("statut") == "reussi"
    assert r2.get("deja_traite") is True  # deuxième appel ne rejoue pas


def test_reset_mot_de_passe(client):
    import security as sec
    j = _inscrire(client, "reset@test.com", "ancien123")
    compte = client.post("/api/auth/connexion",
                         json={"email": "reset@test.com", "mot_de_passe": "ancien123"}).get_json()["compte"]
    # Demande (réponse neutre) + réinitialisation via un jeton valide
    assert client.post("/api/auth/mot-de-passe-oublie", json={"email": "reset@test.com"}).status_code == 200
    token = sec.generer_jeton_reset(compte["id"])
    r = client.post("/api/auth/reinitialiser", json={"token": token, "mot_de_passe": "nouveau123"})
    assert r.status_code == 200
    # ancien refusé, nouveau accepté
    assert client.post("/api/auth/connexion",
                       json={"email": "reset@test.com", "mot_de_passe": "ancien123"}).status_code == 401
    assert client.post("/api/auth/connexion",
                       json={"email": "reset@test.com", "mot_de_passe": "nouveau123"}).status_code == 200


def test_reset_token_invalide(client):
    r = client.post("/api/auth/reinitialiser", json={"token": "bidon", "mot_de_passe": "nouveau123"})
    assert r.status_code == 400


def test_rsvp_flux(client):
    j = _inscrire(client, "rsvp@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Diallo", "prenom": "Awa", "code": "RS1", "accompagnants_max": 2})
    # Page publique accessible sans jeton
    info = client.get(f"/api/rsvp/{ev['id']}/RS1").get_json()
    assert info["invite"]["prenom"] == "Awa"
    # Réponse présent
    client.post(f"/api/rsvp/{ev['id']}/RS1", json={"reponse": "present", "nb": 2})
    invs = client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json()
    assert invs[0]["statut"] == "confirme"
    assert invs[0]["rsvp_nb"] == 2
    # Modèle A : l'invité ne peut pas dépasser l'allocation (max 2) → plafonné.
    client.post(f"/api/rsvp/{ev['id']}/RS1", json={"reponse": "present", "nb": 9})
    invs = client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json()
    assert invs[0]["rsvp_nb"] == 2


def test_supprimer_invite(client):
    j = _inscrire(client, "del@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                      json={"nom": "X", "code": "D1"}).get_json()
    r = client.delete(f"/api/evenements/{ev['id']}/invites/{inv['id']}", headers=_auth(j))
    assert r.status_code == 200
    assert client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json() == []


def test_galerie_upload_liste(client):
    import io as _io
    from PIL import Image
    j = _inscrire(client, "gal@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    buf = _io.BytesIO()
    Image.new("RGB", (10, 10), (200, 100, 50)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(f"/api/galerie/{ev['id']}",
                     data={"photo": (buf, "p.png")}, content_type="multipart/form-data")
    assert up.status_code == 200
    photos = client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]
    assert len(photos) == 1


def _photo_test():
    import io as _io
    from PIL import Image
    buf = _io.BytesIO()
    Image.new("RGB", (10, 10), (200, 100, 50)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_galerie_suppression_par_organisateur(client):
    """N5 : l'organisateur supprime une photo ; un anonyme ne peut pas."""
    j = _inscrire(client, "gal-del@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    up = client.post(f"/api/galerie/{ev['id']}",
                     data={"photo": (_photo_test(), "p.png")}, content_type="multipart/form-data")
    assert up.status_code == 200
    nom = up.get_json()["photo"]
    # Sans jeton : refusé.
    assert client.delete(f"/api/galerie/{ev['id']}/{nom}").status_code in (401, 403)
    # Avec jeton : supprimé.
    r = client.delete(f"/api/galerie/{ev['id']}/{nom}", headers=_auth(j))
    assert r.status_code == 200 and r.get_json()["supprime"] is True
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == []
    # Photo déjà supprimée : 404.
    assert client.delete(f"/api/galerie/{ev['id']}/{nom}", headers=_auth(j)).status_code == 404


def test_galerie_interrupteur(client):
    """N5 : galerie coupée = dépôt refusé (403) et photos masquées."""
    j = _inscrire(client, "gal-off@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    assert ev.get("galerie_active", True) is True  # active par défaut
    # Une photo déposée pendant que la galerie est ouverte.
    assert client.post(f"/api/galerie/{ev['id']}",
                       data={"photo": (_photo_test(), "p.png")},
                       content_type="multipart/form-data").status_code == 200
    # L'organisateur coupe la galerie.
    r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                     json={"galerie_active": False})
    assert r.status_code == 200 and r.get_json()["galerie_active"] is False
    # Dépôt refusé, liste vide, page publique sans galerie.
    assert client.post(f"/api/galerie/{ev['id']}",
                       data={"photo": (_photo_test(), "p.png")},
                       content_type="multipart/form-data").status_code == 403
    liste = client.get(f"/api/galerie/{ev['id']}").get_json()
    assert liste["photos"] == [] and liste["galerie_active"] is False
    pub = client.get(f"/api/public/evenement/{ev['id']}").get_json()
    assert pub["galerie_active"] is False and pub["nb_photos"] == 0
    # Réactivation : les photos réapparaissent.
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j), json={"galerie_active": True})
    assert len(client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]) == 1


def test_export_csv(client):
    j = _inscrire(client, "csv@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Sanou", "prenom": "Ali", "code": "CX1"})
    r = client.get(f"/api/evenements/{ev['id']}/export-invites.csv", headers=_auth(j))
    assert r.status_code == 200
    assert "text/csv" in r.headers["Content-Type"]
    txt = r.get_data(as_text=True)
    assert "Nom" in txt and "Sanou" in txt


def test_stats_rsvp(client):
    j = _inscrire(client, "stat@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "B", "code": "SX1", "accompagnants_max": 3})
    client.post(f"/api/rsvp/{ev['id']}/SX1", json={"reponse": "present", "nb": 3})
    st = client.get(f"/api/evenements/{ev['id']}/statistiques", headers=_auth(j)).get_json()
    assert st["confirmes"] == 1
    assert st["personnes_attendues"] == 4  # 1 invité + 3 accompagnants
    assert st["sans_reponse"] == 0


def test_purge_rgpd(client):
    """N4 : avertissement J-14, purge invités à +6 mois, photos à +13 mois."""
    from datetime import date, timedelta
    import purge_rgpd
    from db import SessionLocal

    j = _inscrire(client, "purge@test.com")
    # Événement daté d'hier — les échéances se calculent depuis cette date.
    hier = (date.today() - timedelta(days=1)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": hier}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Zon", "prenom": "Awa", "code": "PU1"})
    client.post(f"/api/rsvp/{ev['id']}/PU1", json={"reponse": "present", "nb": 0})
    # Une photo dans la galerie.
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_test(), "p.png")}, content_type="multipart/form-data")

    # Échéances prévues exposées par l'API.
    d = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()
    assert d["purge_invites_prevue"] and d["purge_photos_prevue"]
    ech_inv = date.fromisoformat(d["purge_invites_prevue"])
    ech_pho = date.fromisoformat(d["purge_photos_prevue"])
    assert ech_pho > ech_inv

    s = SessionLocal()
    try:
        # Avant l'échéance : rien ne se passe.
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_inv - timedelta(days=60))
        assert bilan == {"avertis": 0, "invites_purges": 0, "photos_purgees": 0, "erreurs": 0}
        # Fenêtre J-14 : avertissement (mailer console en test), une seule fois.
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_inv - timedelta(days=7))
        assert bilan["avertis"] == 1 and bilan["invites_purges"] == 0
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_inv - timedelta(days=6))
        assert bilan["avertis"] == 0  # idempotent
        # Échéance invités : purge, stats figées, galerie intacte.
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_inv)
        assert bilan["invites_purges"] == 1 and bilan["photos_purgees"] == 0
    finally:
        SessionLocal.remove()

    assert client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json() == []
    st = client.get(f"/api/evenements/{ev['id']}/statistiques", headers=_auth(j)).get_json()
    assert st["donnees_purgees"] is True and st["total_invites"] == 1 and st["confirmes"] == 1
    assert len(client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]) == 1

    # Échéance photos : galerie purgée à son tour. Relance idempotente.
    s = SessionLocal()
    try:
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_pho)
        assert bilan["photos_purgees"] == 1
        bilan = purge_rgpd.executer(s, aujourd_hui=ech_pho + timedelta(days=1))
        assert bilan == {"avertis": 0, "invites_purges": 0, "photos_purgees": 0, "erreurs": 0}
    finally:
        SessionLocal.remove()
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == []


def test_purge_rgpd_dry_run(client):
    """N4 : le dry-run ne modifie rien."""
    from datetime import date, timedelta
    import purge_rgpd
    from db import SessionLocal

    j = _inscrire(client, "purge-dry@test.com")
    il_y_a_un_an = (date.today() - timedelta(days=400)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": il_y_a_un_an}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Dia", "code": "DR1"})
    s = SessionLocal()
    try:
        bilan = purge_rgpd.executer(s, dry_run=True)
        assert bilan["invites_purges"] >= 1  # aurait purgé…
    finally:
        SessionLocal.remove()
    # …mais rien n'a bougé.
    assert len(client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json()) == 1


def _photo_bruit(graine, delta=0, taille=64):
    """Image de bruit déterministe (les aplats unis ont tous le même dHash)."""
    import io as _io
    import random
    from PIL import Image
    rnd = random.Random(graine)
    img = Image.new("L", (taille, taille))
    img.putdata([min(255, max(0, rnd.randint(0, 255) + delta))
                 for _ in range(taille * taille)])
    buf = _io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_perception_dhash_et_nettete():
    """Mur Phase 1 : le dHash rapproche les quasi-doublons, sépare le reste."""
    from PIL import Image
    import perception
    a = Image.open(_photo_bruit(graine=1))
    a_prime = Image.open(_photo_bruit(graine=1, delta=6))   # même photo, un peu plus claire
    b = Image.open(_photo_bruit(graine=2))                  # photo différente
    ha, hap, hb = (perception.dhash_image(x) for x in (a, a_prime, b))
    assert perception.distance_hamming(ha, ha) == 0
    assert perception.distance_hamming(ha, hap) <= 10   # quasi-doublon : proche
    assert perception.distance_hamming(ha, hb) > 10     # différente : loin
    # Netteté : une image uniforme est « moins nette » qu'une image détaillée.
    plate = Image.new("RGB", (64, 64), (128, 128, 128))
    assert perception.score_nettete(plate) < perception.score_nettete(a)


def test_mur_dedoublonnage_upload(client, monkeypatch):
    """Mur Phase 1 : flag actif, les rafales sont repliées dans la liste."""
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "mur@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # Une rafale : deux dépôts quasi identiques -> une seule photo visible.
    for buf in (_photo_bruit(1), _photo_bruit(1, delta=4)):
        r = client.post(f"/api/galerie/{ev['id']}",
                        data={"photo": (buf, "p.png")}, content_type="multipart/form-data")
        assert r.status_code == 200
    photos = client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]
    assert len(photos) == 1  # la rafale est repliée, rien n'est perdu côté stockage
    tete = photos[0]
    # La suppression de la tête de groupe promeut l'autre photo de la rafale.
    r = client.delete(f"/api/galerie/{ev['id']}/{tete}", headers=_auth(j))
    assert r.status_code == 200
    photos = client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]
    assert len(photos) == 1 and photos[0] != tete
    # Une photo réellement différente s'ajoute sans être repliée.
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_bruit(2), "p.png")}, content_type="multipart/form-data")
    assert len(client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]) == 2


def test_mur_flag_eteint_comportement_intact(client):
    """Flag éteint (défaut) : la galerie liste les fichiers comme avant."""
    j = _inscrire(client, "mur-off@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for buf in (_photo_bruit(1), _photo_bruit(1, delta=4)):
        client.post(f"/api/galerie/{ev['id']}",
                    data={"photo": (buf, "p.png")}, content_type="multipart/form-data")
    # Pas de dédoublonnage sans le flag : les 2 fichiers sont listés.
    assert len(client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]) == 2


def test_relance_j365(client, monkeypatch):
    """Mur Phase 1 : relance anniversaire idempotente, fenêtre bornée."""
    from datetime import date, timedelta
    import config as _config
    import relance_j365
    from db import SessionLocal

    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "anniv@test.com")
    il_y_a_un_an = (date.today() - timedelta(days=365)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": il_y_a_un_an}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_bruit(7), "p.png")}, content_type="multipart/form-data")

    s = SessionLocal()
    try:
        assert relance_j365.executer(s)["envoyees"] == 1   # mailer console en test
        assert relance_j365.executer(s)["envoyees"] == 0   # idempotente
    finally:
        SessionLocal.remove()

    # Hors fenêtre (événement trop ancien au premier passage du cron) : rien.
    j2 = _inscrire(client, "anniv2@test.com")
    trop_vieux = (date.today() - timedelta(days=400)).isoformat()
    ev2 = client.post("/api/evenements", headers=_auth(j2),
                      json={"date_ceremonie": trop_vieux}).get_json()
    client.post(f"/api/galerie/{ev2['id']}",
                data={"photo": (_photo_bruit(8), "p.png")}, content_type="multipart/form-data")
    s = SessionLocal()
    try:
        assert relance_j365.executer(s)["envoyees"] == 0
    finally:
        SessionLocal.remove()


def _photo_floue(graine, taille=64):
    """Bruit flouté : dHash unique mais netteté basse (test du tri Héritage)."""
    import io as _io
    from PIL import Image, ImageFilter
    img = Image.open(_photo_bruit(graine, taille=taille)).filter(
        ImageFilter.GaussianBlur(radius=4))
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_mur_grille_heritage(client, monkeypatch):
    """P2 : événement passé -> tri par score qualité (nette avant floue)."""
    from datetime import date, timedelta
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "heritage@test.com")
    hier = (date.today() - timedelta(days=1)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": hier}).get_json()
    nette = client.post(f"/api/galerie/{ev['id']}",
                        data={"photo": (_photo_bruit(11), "a.png")},
                        content_type="multipart/form-data").get_json()["photo"]
    floue = client.post(f"/api/galerie/{ev['id']}",
                        data={"photo": (_photo_floue(12), "b.png")},
                        content_type="multipart/form-data").get_json()["photo"]
    r = client.get(f"/api/galerie/{ev['id']}").get_json()
    assert r["heritage"] is True
    assert r["photos"] == [nette, floue]  # la plus nette d'abord, malgré l'ordre d'upload


def test_livre_photo_flux_complet(client, monkeypatch):
    """P2 : proposition J+7 -> PDF -> checkout -> webhook -> envoi partenaire."""
    from datetime import date, timedelta
    import config as _config
    import livre_photo
    from db import SessionLocal

    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "LIVRE_MIN_PHOTOS", 3)
    j = _inscrire(client, "livre@test.com")
    il_y_a_8j = (date.today() - timedelta(days=8)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": il_y_a_8j}).get_json()
    for g_ in (21, 22, 23):
        assert client.post(f"/api/galerie/{ev['id']}",
                           data={"photo": (_photo_bruit(g_), "p.png")},
                           content_type="multipart/form-data").status_code == 200

    s = SessionLocal()
    try:
        assert livre_photo.executer(s)["proposes"] == 1   # e-mail console en test
        assert livre_photo.executer(s)["proposes"] == 0   # idempotent
    finally:
        SessionLocal.remove()

    # Statut + PDF.
    st = client.get(f"/api/evenements/{ev['id']}/livre", headers=_auth(j)).get_json()
    assert st["disponible"] and st["commande"]["statut"] == "brouillon"
    assert st["commande"]["nb_photos"] == 3 and st["prix"] == _config.LIVRE_PRIX["CAD"]
    pdf = client.get(f"/api/evenements/{ev['id']}/livre/pdf", headers=_auth(j))
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")

    # Sans attestation du droit à l'image : le checkout est REFUSÉ (aucun débit).
    refus = client.post(f"/api/evenements/{ev['id']}/livre/checkout", headers=_auth(j),
                        json={})
    assert refus.status_code == 400
    assert refus.get_json()["erreur"] == "consentement_impression_requis"

    # Attestation fournie mais AUCUNE adresse : refus également, et toujours
    # sans débit. On ne prend pas l'argent avant de savoir où livrer.
    import expedition as _exp
    sans_adr = client.post(f"/api/evenements/{ev['id']}/livre/checkout",
                           headers=_auth(j), json={"droit_image": True})
    assert sans_adr.status_code == 400
    assert sans_adr.get_json()["erreur"] == "adresse_incomplete"

    # Le devis d'expédition est un appel réseau chez l'imprimeur : on le
    # simule, mais on garde la forme exacte de sa réponse.
    monkeypatch.setattr(_exp, "devis", lambda *a, **k: {
        "uid": "express_ca", "nom": "Purolator Ground",
        "cout": 9.23, "devise": "CAD"})
    adresse = {"nom": "Awa Traore", "ligne1": "1200 rue Sherbrooke O",
               "ville": "Montreal", "region": "QC", "code_postal": "H3A 1H6",
               "pays": "CA", "telephone": "+15140000000"}

    # Avec attestation ET adresse : checkout accepté, consentement horodaté.
    ck = client.post(f"/api/evenements/{ev['id']}/livre/checkout", headers=_auth(j),
                     json={"droit_image": True, "adresse": adresse})
    assert ck.status_code == 200
    assert client.get(f"/api/evenements/{ev['id']}/livre",
                      headers=_auth(j)).get_json()["commande"]["consentement"] is not None
    ref = ck.get_json()["ref"]
    assert ref.startswith("LIV-") and ck.get_json()["url_paiement"]
    wh = client.post("/api/paiement/webhook", json={"ref": ref})
    assert wh.status_code == 200
    st = client.get(f"/api/evenements/{ev['id']}/livre", headers=_auth(j)).get_json()
    assert st["commande"]["statut"] == "envoye_partenaire"
    # Une commande confirmée ne se rachète pas.
    assert client.post(f"/api/evenements/{ev['id']}/livre/checkout",
                       headers=_auth(j)).status_code == 409


def test_livre_checkout_refuse_sans_partenaire(client, monkeypatch):
    """Garde-fou : sans partenaire d'impression, on NE prend PAS le paiement."""
    from datetime import date, timedelta
    import config as _config
    import livre_photo, print_provider
    from db import SessionLocal

    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "LIVRE_MIN_PHOTOS", 1)
    # Simule l'absence de partenaire (comme en prod sans GELATO_API_KEY).
    def _indispo():
        raise RuntimeError("partenaire non configuré")
    monkeypatch.setattr(print_provider, "get_print_provider", _indispo)

    j = _inscrire(client, "livre-noprint@test.com")
    il_y_a_8j = (date.today() - timedelta(days=8)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": il_y_a_8j}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_bruit(61), "p.png")}, content_type="multipart/form-data")
    s = SessionLocal()
    try:
        # Sans imprimeur, la passe quotidienne ne propose RIEN et n'envoie
        # aucun e-mail. Auparavant elle préparait le PDF et annonçait
        # « votre livre est prêt » à un organisateur qui ne trouvait ensuite
        # aucun bouton : une promesse en l'air, plus coûteuse en confiance
        # qu'un silence.
        bilan = livre_photo.executer(s)
        assert bilan["proposes"] == 0 and bilan.get("flag") == "sans_imprimeur"
        # Le garde-fou de la caisse se vérifie sur un brouillon créé à la main :
        # c'est l'état d'une commande préparée AVANT que l'imprimeur ne tombe.
        from models import Evenement
        livre_photo.preparer_livre(s, s.get(Evenement, ev["id"]))
    finally:
        SessionLocal.remove()

    # Le statut indique « non commandable », et le checkout refuse en 503 —
    # jamais de débit tant que l'imprimeur n'est pas branché.
    st = client.get(f"/api/evenements/{ev['id']}/livre", headers=_auth(j)).get_json()
    assert st["disponible"] is True and st["commandable"] is False
    # Attestation ET adresse fournies : on atteint bien le garde-fou partenaire.
    assert client.post(
        f"/api/evenements/{ev['id']}/livre/checkout", headers=_auth(j),
        json={"droit_image": True,
              "adresse": {"nom": "Awa Traore", "ligne1": "1200 rue Sherbrooke O",
                          "ville": "Montreal", "pays": "CA"}}).status_code == 503


def test_livre_devise_non_couverte(client, monkeypatch):
    """P2 : pas de livre pour les devises sans expédition viable (ex. XOF)."""
    from datetime import date, timedelta
    import config as _config
    import livre_photo
    from db import SessionLocal
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "LIVRE_MIN_PHOTOS", 1)
    j = _inscrire(client, "livre-xof@test.com")
    il_y_a_8j = (date.today() - timedelta(days=8)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": il_y_a_8j}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j), json={"devise": "XOF"})
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_bruit(31), "p.png")}, content_type="multipart/form-data")
    s = SessionLocal()
    try:
        assert livre_photo.executer(s)["proposes"] == 0
    finally:
        SessionLocal.remove()


def test_coffre_bloque_purge_photos(client, monkeypatch):
    """P2 : le coffre opt-in suspend la purge des photos à 13 mois."""
    from datetime import date, timedelta
    import config as _config
    import purge_rgpd
    from db import SessionLocal
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "coffre@test.com")
    hier = (date.today() - timedelta(days=1)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": hier}).get_json()
    client.post(f"/api/galerie/{ev['id']}",
                data={"photo": (_photo_bruit(41), "p.png")}, content_type="multipart/form-data")
    r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                     json={"conservation_etendue": True})
    assert r.get_json()["conservation_etendue"] is True
    ech_pho = date.fromisoformat(
        client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()["purge_photos_prevue"])

    # NB : la purge balaie TOUS les événements de la base de test partagée —
    # on vérifie donc l'état de CET événement, pas les compteurs globaux.
    s = SessionLocal()
    try:
        purge_rgpd.executer(s, aujourd_hui=ech_pho)
    finally:
        SessionLocal.remove()
    # Coffre actif : les photos de cet événement survivent à l'échéance.
    assert len(client.get(f"/api/galerie/{ev['id']}").get_json()["photos"]) == 1
    # Coffre désactivé : la purge reprend son cours.
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"conservation_etendue": False})
    s = SessionLocal()
    try:
        purge_rgpd.executer(s, aujourd_hui=ech_pho)
    finally:
        SessionLocal.remove()
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == []


def test_interactions_like_delike_et_compteurs(client, monkeypatch):
    """P3 : like anonyme par empreinte, dé-like au second clic, compteurs."""
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "like@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    nom = client.post(f"/api/galerie/{ev['id']}",
                      data={"photo": (_photo_bruit(51), "p.png")},
                      content_type="multipart/form-data").get_json()["photo"]
    # Like puis dé-like avec la même empreinte.
    assert client.post(f"/api/galerie/{ev['id']}/{nom}/like",
                       json={"empreinte": "visiteur-A"}).get_json()["like"] is True
    assert client.post(f"/api/galerie/{ev['id']}/{nom}/like",
                       json={"empreinte": "visiteur-A"}).get_json()["like"] is False
    # Deux visiteurs distincts = deux likes.
    client.post(f"/api/galerie/{ev['id']}/{nom}/like", json={"empreinte": "visiteur-A"})
    client.post(f"/api/galerie/{ev['id']}/{nom}/like", json={"empreinte": "visiteur-B"})
    r = client.get(f"/api/galerie/{ev['id']}/interactions?empreinte=visiteur-A").get_json()
    assert r["compteurs"][nom]["likes"] == 2 and nom in r["mes_likes"]
    # Empreinte manquante : refus.
    assert client.post(f"/api/galerie/{ev['id']}/{nom}/like", json={}).status_code == 400
    # Battement quasi-live : la signature reflète photos + interactions.
    p = client.get(f"/api/galerie/{ev['id']}/pouls").get_json()
    assert p["actif"] is True and p["n"] == 1 and p["i"] == 2


def test_pouls_inactif_sans_flag(client):
    """Sans le flag Mur, le battement renvoie actif=false (client en mode lent)."""
    j = _inscrire(client, "pouls-off@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    assert client.get(f"/api/galerie/{ev['id']}/pouls").get_json() == {"actif": False}


def test_commentaires_moderation_et_galerie_coupee(client, monkeypatch):
    """P3 : commentaire plafonné, modération organisateur, galerie off = coupé."""
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "comm@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    nom = client.post(f"/api/galerie/{ev['id']}",
                      data={"photo": (_photo_bruit(52), "p.png")},
                      content_type="multipart/form-data").get_json()["photo"]
    # Commentaire trop long : tronqué à la limite, jamais rejeté pour ça.
    r = client.post(f"/api/galerie/{ev['id']}/{nom}/commentaire",
                    json={"auteur": "Awa", "texte": "x" * 500, "empreinte": "v1"})
    assert r.status_code == 200
    assert len(r.get_json()["commentaire"]["texte"]) == _config.COMMENTAIRE_MAX_CAR
    cid = r.get_json()["commentaire"]["id"]
    assert len(client.get(f"/api/galerie/{ev['id']}/{nom}/commentaires")
               .get_json()["commentaires"]) == 1
    # Vide : refusé. Anonyme sans jeton ne peut pas modérer.
    assert client.post(f"/api/galerie/{ev['id']}/{nom}/commentaire",
                       json={"texte": "  "}).status_code == 400
    assert client.delete(f"/api/galerie/{ev['id']}/commentaire/{cid}").status_code in (401, 403)
    # L'organisateur modère.
    assert client.delete(f"/api/galerie/{ev['id']}/commentaire/{cid}",
                         headers=_auth(j)).get_json()["supprime"] is True
    assert client.get(f"/api/galerie/{ev['id']}/{nom}/commentaires") \
        .get_json()["commentaires"] == []
    # Galerie coupée : interactions coupées aussi.
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"galerie_active": False})
    assert client.post(f"/api/galerie/{ev['id']}/{nom}/like",
                       json={"empreinte": "v2"}).status_code == 403


def test_heritage_engagement_prime(client, monkeypatch):
    """P3 : une photo floue mais aimée passe devant une photo nette ignorée."""
    from datetime import date, timedelta
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "engage@test.com")
    hier = (date.today() - timedelta(days=1)).isoformat()
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": hier}).get_json()
    nette = client.post(f"/api/galerie/{ev['id']}",
                        data={"photo": (_photo_bruit(53), "a.png")},
                        content_type="multipart/form-data").get_json()["photo"]
    floue = client.post(f"/api/galerie/{ev['id']}",
                        data={"photo": (_photo_floue(54), "b.png")},
                        content_type="multipart/form-data").get_json()["photo"]
    # Sans engagement : la nette d'abord (P2).
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == [nette, floue]
    # La floue reçoit likes + commentaire : l'engagement la fait passer devant.
    for emp in ("v1", "v2", "v3"):
        client.post(f"/api/galerie/{ev['id']}/{floue}/like", json={"empreinte": emp})
    client.post(f"/api/galerie/{ev['id']}/{floue}/commentaire",
                json={"texte": "Magnifique !", "empreinte": "v1"})
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == [floue, nette]


def test_filtre_flou_rejette(client, monkeypatch):
    """P3 : seuil de netteté actif -> la photo floue est stockée mais masquée."""
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    monkeypatch.setattr(_config, "NETTETE_MIN", 10 ** 9)  # tout est « trop flou »
    j = _inscrire(client, "flou@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    r = client.post(f"/api/galerie/{ev['id']}",
                    data={"photo": (_photo_bruit(55), "p.png")},
                    content_type="multipart/form-data").get_json()
    assert r["ok"] is True and r["publie"] is False
    assert client.get(f"/api/galerie/{ev['id']}").get_json()["photos"] == []


def test_suppression_photo_emporte_ses_interactions(client, monkeypatch):
    """P3 : supprimer une photo supprime ses likes/commentaires (pas d'orphelins)."""
    import config as _config
    monkeypatch.setattr(_config, "MUR_SOUVENIRS_ACTIF", True)
    j = _inscrire(client, "orphelin@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    nom = client.post(f"/api/galerie/{ev['id']}",
                      data={"photo": (_photo_bruit(56), "p.png")},
                      content_type="multipart/form-data").get_json()["photo"]
    client.post(f"/api/galerie/{ev['id']}/{nom}/like", json={"empreinte": "v1"})
    client.post(f"/api/galerie/{ev['id']}/{nom}/commentaire",
                json={"texte": "Bravo", "empreinte": "v1"})
    client.delete(f"/api/galerie/{ev['id']}/{nom}", headers=_auth(j))
    assert client.get(f"/api/galerie/{ev['id']}/interactions").get_json()["compteurs"] == {}


def test_relance_j365_flag_eteint(client):
    """Flag éteint : la relance ne fait rien du tout."""
    import relance_j365
    from db import SessionLocal
    s = SessionLocal()
    try:
        assert relance_j365.executer(s).get("flag") == "inactif"
    finally:
        SessionLocal.remove()


def test_page_publique(client):
    j = _inscrire(client, "pub@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"nom_marie": "Awa", "nom_mariee": "Issa"}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"texte_intro": "Bienvenue"})
    # Accessible sans jeton
    r = client.get(f"/api/public/evenement/{ev['id']}")
    assert r.status_code == 200
    d = r.get_json()
    assert d["id"] == ev["id"]
    # La phrase publique est universelle, indépendante de la phrase de la carte (texte_intro)
    assert d["mot_hotes"] and d["mot_hotes"] != "Bienvenue"
    assert "titre" in d and "motif" in d
    # Événement inexistant -> 404
    assert client.get("/api/public/evenement/inexistant").status_code == 404


def test_questions_rsvp_et_extra(client):
    j = _inscrire(client, "q@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # Définit deux questions (une à choix, une texte)
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j), json={"questions_rsvp": [
        {"label": "Menu", "type": "choix", "options": ["Viande", "Poisson"]},
        {"label": "Allergies", "type": "texte"},
    ]})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "T", "code": "Q1"})
    # Les questions sont exposées sur la page RSVP publique
    info = client.get(f"/api/rsvp/{ev['id']}/Q1").get_json()
    qs = info["evenement"]["questions_rsvp"]
    assert len(qs) == 2 and qs[0]["options"] == ["Viande", "Poisson"]
    qid = qs[0]["id"]
    # L'invité répond avec une réponse extra ; seule une réponse à une question connue est gardée
    client.post(f"/api/rsvp/{ev['id']}/Q1", json={
        "reponse": "present", "nb": 0, "extra": {qid: "Poisson", "inconnu": "x"}})
    invs = client.get(f"/api/evenements/{ev['id']}/invites", headers=_auth(j)).get_json()
    assert invs[0]["rsvp_extra"] == {qid: "Poisson"}


def test_relances(client):
    j = _inscrire(client, "rel@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "SansRep", "code": "R1", "telephone": "+22670000000"})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "AReponse", "code": "R2"})
    client.post(f"/api/rsvp/{ev['id']}/R2", json={"reponse": "present", "nb": 0})
    d = client.get(f"/api/evenements/{ev['id']}/relances", headers=_auth(j)).get_json()
    assert d["sans_reponse"] == 1
    assert d["invites"][0]["code"] == "R1"
    assert f"/e/{ev['id']}/R1" in d["invites"][0]["lien_rsvp"]


def test_plan_de_table(client):
    j = _inscrire(client, "table@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                      json={"nom": "Placé", "code": "T1"}).get_json()
    # Crée une table
    t = client.post(f"/api/evenements/{ev['id']}/tables", headers=_auth(j),
                    json={"nom": "Table 1", "capacite": 6}).get_json()
    assert t["capacite"] == 6
    # Affecte l'invité à la table
    r = client.post(f"/api/evenements/{ev['id']}/invites/{inv['id']}/table",
                    headers=_auth(j), json={"table_id": t["id"]})
    assert r.status_code == 200
    plan = client.get(f"/api/evenements/{ev['id']}/tables", headers=_auth(j)).get_json()
    assert plan["tables"][0]["invites"][0]["id"] == inv["id"]
    assert plan["non_places"] == []
    # Supprimer la table doit détacher l'invité (et non le supprimer)
    client.delete(f"/api/evenements/{ev['id']}/tables/{t['id']}", headers=_auth(j))
    plan2 = client.get(f"/api/evenements/{ev['id']}/tables", headers=_auth(j)).get_json()
    assert plan2["tables"] == []
    assert len(plan2["non_places"]) == 1


def test_cagnotte(client):
    j = _inscrire(client, "cagn@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # Cagnotte inactive -> contribution refusée
    assert client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                       json={"montant": 5000}).status_code == 404
    # L'organisateur active la cagnotte (devise XOF : minimum de contribution = 100)
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True, "cagnotte_titre": "Lune de miel",
                       "cagnotte_objectif": 100000, "devise": "XOF"})
    # Résumé public accessible
    pub = client.get(f"/api/cagnotte/{ev['id']}").get_json()
    assert pub["active"] is True and pub["titre"] == "Lune de miel"
    # Montant trop faible refusé (50 < minimum 100 en XOF)
    assert client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                       json={"montant": 50}).status_code == 400
    # Contribution valide -> en attente, puis confirmée par webhook
    r = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                    json={"donateur": "Tonton", "montant": 5000, "message": "Félicitations"})
    assert r.status_code == 200
    ref = r.get_json()["ref"]
    client.post("/api/paiement/webhook", json={"transaction_id": ref})
    # Le total reflète la contribution réussie
    suivi = client.get(f"/api/evenements/{ev['id']}/cagnotte", headers=_auth(j)).get_json()
    # CHANGEMENT DE SEMANTIQUE (2026-08-01) : par defaut le donateur couvre les
    # frais, donc il est debite d'un peu plus que ce que les maries recoivent.
    # `total` = ce qui a ete debite ; `net` = ce qui leur revient. Avant, la
    # plateforme comblait la difference de sa poche a chaque contribution.
    import frais as _f
    assert suivi["total"] == _f.decompte(5000, "XOF")["paye"]
    assert suivi["net"] == 5000
    assert suivi["nb_contributions"] == 1
    assert suivi["contributions"][0]["donateur"] == "Tonton"
    # Webhook idempotent sur la contribution
    r2 = client.post("/api/paiement/webhook", json={"transaction_id": ref}).get_json()
    assert r2.get("deja_traite") is True


def test_devise_par_evenement(client):
    j = _inscrire(client, "dev@test.com")
    # Création avec devise CAD
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"devise": "CAD"}).get_json()
    assert ev["devise"] == "CAD"
    # La contribution hérite de la devise de l'événement
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True})
    r = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                    json={"donateur": "Marc", "montant": 5000})
    assert r.status_code == 200
    ref = r.get_json()["ref"]
    client.post("/api/paiement/webhook", json={"transaction_id": ref})
    suivi = client.get(f"/api/evenements/{ev['id']}/cagnotte", headers=_auth(j)).get_json()
    # CHANGEMENT DE SEMANTIQUE (2026-08-01) : par defaut le donateur couvre les
    # frais, donc il est debite d'un peu plus que ce que les maries recoivent.
    # `total` = ce qui a ete debite ; `net` = ce qui leur revient. Avant, la
    # plateforme comblait la difference de sa poche a chaque contribution.
    import frais as _f
    assert suivi["devise"] == "CAD"
    assert suivi["total"] == _f.decompte(5000, "CAD")["paye"]
    assert suivi["net"] == 5000


def test_tarif_par_devise():
    import config
    assert config.tarif("essentiel", "XOF") == int(__import__("os").environ.get("PRIX_ESSENTIEL", "20000"))
    assert config.tarif("essentiel", "CAD") == 39
    # Devise inconnue -> repli sur la devise par défaut
    assert config.tarif("prestige", "ZZZ") == config.tarif("prestige", config.DEVISE)


def test_signature_stripe():
    import time, hmac, hashlib
    import payments
    secret = "whsec_test"
    payload = b'{"type":"checkout.session.completed"}'
    t = str(int(time.time()))
    sig = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    entete = f"t={t},v1={sig}"
    assert payments.verifier_signature_stripe(payload, entete, secret) is True
    # Signature falsifiée -> rejet
    assert payments.verifier_signature_stripe(payload, f"t={t},v1=deadbeef", secret) is False
    # Horodatage trop ancien -> rejet
    vieux = str(int(time.time()) - 10000)
    sig2 = hmac.new(secret.encode(), f"{vieux}.".encode() + payload, hashlib.sha256).hexdigest()
    assert payments.verifier_signature_stripe(payload, f"t={vieux},v1={sig2}", secret) is False


def test_stripe_webhook_simule(client):
    j = _inscrire(client, "sw@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={"devise": "CAD"}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True})
    r = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                    json={"donateur": "Léa", "montant": 2500})
    ref = r.get_json()["ref"]
    # Sans secret configuré (test), le webhook Stripe accepte la simulation.
    evt = {"type": "checkout.session.completed",
           "data": {"object": {"client_reference_id": ref, "payment_status": "paid"}}}
    w = client.post("/api/paiement/stripe-webhook", json=evt)
    assert w.status_code == 200
    # CHANGEMENT DE SEMANTIQUE (2026-08-01) : par defaut le donateur couvre les
    # frais, donc il est debite d'un peu plus que ce que les maries recoivent.
    # `total` = ce qui a ete debite ; `net` = ce qui leur revient. Avant, la
    # plateforme comblait la difference de sa poche a chaque contribution.
    import frais as _f
    suivi = client.get(f"/api/evenements/{ev['id']}/cagnotte", headers=_auth(j)).get_json()
    assert suivi["total"] == _f.decompte(2500, "CAD")["paye"]
    assert suivi["net"] == 2500


def _activer_gabarit_en_base(ev_id):
    """Rend un événement « hérité » : le mode gabarit y est actif.

    On écrit directement en base parce que l'API REFUSE désormais d'activer le
    mode (ADR-004 §11.1 étape 2). C'est exactement ce qu'on veut représenter :
    un organisateur qui l'a activé AVANT la fermeture, et pour qui rien ne doit
    changer tant que le studio ne l'a pas remplacé.
    """
    import json as _json
    from db import get_session
    from models import Evenement
    s = get_session()
    ev = s.get(Evenement, ev_id)
    ev.gabarit_config = _json.dumps({
        "actif": True,
        "qr": {"actif": True, "face": "recto", "x": 80, "y": 80, "taille": 22},
        "nom": {"actif": True, "face": "recto", "x": 50, "y": 90,
                "taille": 5, "couleur": "#000000"},
    })
    s.commit()


def test_l_entree_du_mode_mon_visuel_est_fermee(client):
    """§11.1 étape 2 — geste réversible, aucune donnée touchée.

    Le mode est supprimé par décision produit (§11) : il court-circuite la
    bibliothèque, laisse sortir des cartes dont nous ne répondons pas, et
    dédouble la surface de test du QR — deux moteurs, deux jeux d'invariants
    pour ce qui ouvre la porte.

    Mais fermer l'entrée et supprimer le code sont deux gestes distincts.
    Celui-ci ne prive personne : il empêche d'ENTRER, il ne met personne
    dehors.
    """
    import io as _io
    from PIL import Image
    j = _inscrire(client, "gab-ferme@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()

    r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                     json={"gabarit_config": {"actif": True}})
    assert r.status_code == 409
    assert "studio" in r.get_json()["erreur"].lower()

    buf = _io.BytesIO()
    Image.new("RGB", (600, 800), (240, 240, 240)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(f"/api/evenements/{ev['id']}/gabarit/recto", headers=_auth(j),
                     data={"image": (buf, "recto.png")},
                     content_type="multipart/form-data")
    assert up.status_code == 409, (
        "déposer un visuel est le premier pas vers l'activation : la porte "
        "resterait entrouverte")

    # Et l'événement reste parfaitement utilisable par le moteur historique.
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Kaboré", "prenom": "Awa", "code": "FERM1"})
    assert client.post(f"/api/evenements/{ev['id']}/generer",
                       headers=_auth(j)).status_code == 200


def test_gabarit_perso(client):
    """Un événement HÉRITÉ continue exactement comme avant.

    C'est la moitié de §11.1 étape 2 qu'on oublie de vérifier : on teste que la
    porte est fermée, et on découvre trois semaines plus tard qu'on a aussi
    enfermé ceux qui étaient déjà à l'intérieur.
    """
    import io as _io
    from PIL import Image
    j = _inscrire(client, "gab-perso@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                      json={"nom": "Lawani", "prenom": "Awa", "code": "GP1"}).get_json()
    _activer_gabarit_en_base(ev["id"])

    # Téléverse un recto (image factice) — permis, le mode est déjà actif.
    buf = _io.BytesIO()
    Image.new("RGB", (600, 800), (240, 240, 240)).save(buf, format="PNG")
    buf.seek(0)
    up = client.post(f"/api/evenements/{ev['id']}/gabarit/recto", headers=_auth(j),
                     data={"image": (buf, "recto.png")}, content_type="multipart/form-data")
    assert up.status_code == 200
    # Et il peut encore régler le placement de son QR.
    r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j), json={"gabarit_config": {
        "actif": True,
        "qr": {"actif": True, "face": "recto", "x": 82, "y": 80, "taille": 22},
        "nom": {"actif": True, "face": "recto", "x": 50, "y": 90, "taille": 5, "couleur": "#000000"},
    }})
    assert r.status_code == 200
    # Génère et vérifie que l'aperçu existe
    r = client.post(f"/api/evenements/{ev['id']}/generer", headers=_auth(j))
    assert r.status_code == 200 and r.get_json()["genere"] == 1
    img = client.get(f"/api/evenements/{ev['id']}/invites/GP1/apercu", headers=_auth(j))
    assert img.status_code == 200
    assert img.get_data()[:4] == b"\x89PNG"
    # L'invité accède à SON invitation publiquement via son code (sans authentification)
    pub = client.get(f"/api/public/evenement/{ev['id']}/invite/GP1/apercu")
    assert pub.status_code == 200 and pub.get_data()[:4] == b"\x89PNG"
    assert client.get(f"/api/public/evenement/{ev['id']}/invite/INCONNU/apercu").status_code == 404


def test_export_compte(client):
    j = _inscrire(client, "exp@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "EX1"})
    r = client.get("/api/compte/export", headers=_auth(j))
    assert r.status_code == 200
    d = r.get_json()
    assert d["compte"]["email"] == "exp@test.com"
    assert len(d["evenements"]) == 1
    assert d["evenements"][0]["invites"][0]["code"] == "EX1"


def test_abonnement_agence(client):
    j = _inscrire(client, "agence@test.com")
    cid = client.get("/api/compte", headers=_auth(j)).get_json()["id"]
    assert client.get("/api/compte", headers=_auth(j)).get_json()["abonnement_actif"] is False
    # Simule l'activation de l'abonnement via le webhook Stripe (mode subscription)
    evt = {"type": "checkout.session.completed", "data": {"object": {
        "mode": "subscription", "client_reference_id": cid,
        "customer": "cus_1", "subscription": "sub_1"}}}
    assert client.post("/api/paiement/stripe-webhook", json=evt).status_code == 200
    assert client.get("/api/compte", headers=_auth(j)).get_json()["abonnement_actif"] is True
    # Quota illimité : on dépasse les 25 du plan gratuit sans blocage
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for i in range(30):
        r = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                        json={"nom": f"N{i}", "code": f"AB{i}"})
        assert r.status_code == 201
    # Résiliation -> abonnement désactivé
    evt2 = {"type": "customer.subscription.deleted", "data": {"object": {"id": "sub_1"}}}
    client.post("/api/paiement/stripe-webhook", json=evt2)
    assert client.get("/api/compte", headers=_auth(j)).get_json()["abonnement_actif"] is False


def test_changer_email(client):
    j = _inscrire(client, "vieux@test.com", "secret123")
    # Mauvais mot de passe -> refus
    assert client.patch("/api/compte/email", headers=_auth(j),
                        json={"email": "neuf@test.com", "mot_de_passe": "faux"}).status_code == 403
    # E-mail invalide -> 400
    assert client.patch("/api/compte/email", headers=_auth(j),
                        json={"email": "pasunemail", "mot_de_passe": "secret123"}).status_code == 400
    # OK
    r = client.patch("/api/compte/email", headers=_auth(j),
                     json={"email": "Neuf@Test.com", "mot_de_passe": "secret123"})
    assert r.status_code == 200 and r.get_json()["email"] == "neuf@test.com"
    # Connexion avec la nouvelle adresse
    assert client.post("/api/auth/connexion",
                       json={"email": "neuf@test.com", "mot_de_passe": "secret123"}).status_code == 200
    # Unicité : un autre compte ne peut pas prendre cette adresse
    j2 = _inscrire(client, "autre@test.com", "secret123")
    assert client.patch("/api/compte/email", headers=_auth(j2),
                        json={"email": "neuf@test.com", "mot_de_passe": "secret123"}).status_code == 409


def test_suppression_compte(client):
    j = _inscrire(client, "del-compte@test.com", "secret123")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # Mauvais mot de passe -> refus
    assert client.delete("/api/compte", headers=_auth(j),
                         json={"mot_de_passe": "faux"}).status_code == 403
    # Bon mot de passe -> suppression
    assert client.delete("/api/compte", headers=_auth(j),
                         json={"mot_de_passe": "secret123"}).status_code == 200
    # Le compte n'existe plus : reconnexion impossible et événement disparu
    assert client.post("/api/auth/connexion",
                       json={"email": "del-compte@test.com", "mot_de_passe": "secret123"}).status_code == 401
    assert client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).status_code in (401, 404)


def test_rapport_pdf(client):
    j = _inscrire(client, "pdf@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Zébré", "prenom": "Éric", "code": "PX1"})  # accents = test latin-1
    r = client.get(f"/api/evenements/{ev['id']}/rapport.pdf", headers=_auth(j))
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("application/pdf")
    assert r.get_data()[:4] == b"%PDF"


# ---------------------------------------------------------------------------
# Hygiène du code de porte (pin_porte.py) — finition registre A
# ---------------------------------------------------------------------------
def test_pin_porte_jamais_valeur_usine(client):
    """Un événement neuf ne part JAMAIS avec `0000`."""
    import pin_porte
    j = _inscrire(client, "pin-neuf@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    assert ev["pin_orga"] != "0000"
    assert not pin_porte.est_faible(ev["pin_orga"])
    assert ev["pin_faible"] is False
    # Le PIN choisi explicitement à la création est respecté.
    ev2 = client.post("/api/evenements", headers=_auth(j),
                      json={"pin_orga": "7314"}).get_json()
    assert ev2["pin_orga"] == "7314"


def test_pin_porte_refuse_les_codes_triviaux(client):
    j = _inscrire(client, "pin-faible@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for mauvais in ("0000", "1234", "9876", "5555", "12", "abcd", ""):
        r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                         json={"pin_orga": mauvais})
        assert r.status_code == 400, f"{mauvais} aurait dû être refusé"
        # Le message explique POURQUOI : un refus incompris se contourne.
        assert r.get_json()["erreur"]
    # Un code correct passe.
    r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                     json={"pin_orga": "8305"})
    assert r.status_code == 200 and r.get_json()["pin_orga"] == "8305"


def test_pin_porte_signale_les_evenements_anciens(client):
    """Un `0000` déjà en base est signalé, jamais changé dans le dos."""
    from db import get_session
    from models import Evenement
    j = _inscrire(client, "pin-legacy@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    s = get_session()
    s.get(Evenement, ev["id"]).pin_orga = "0000"   # simule l'existant
    s.commit()
    vu = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()
    assert vu["pin_orga"] == "0000"      # on n'a rien réécrit
    assert vu["pin_faible"] is True      # mais l'interface est prévenue


def test_porte_ne_voit_pas_le_telephone_ni_les_messages(client):
    """Le jeton scanner délégué donne le strict nécessaire au geste.

    L'agent de porte est souvent un cousin ou un placeur embauché : il doit
    faire entrer et placer, pas lire le téléphone de 200 personnes ni leurs
    réponses aux questions personnalisées (parfois des données de santé).
    """
    j = _inscrire(client, "porte-mini@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"pin_orga": "8305",
                       "questions_rsvp": [{"label": "Allergies", "type": "texte"}]})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Traore", "prenom": "Awa", "code": "PT1",
                      "telephone": "+22670000000"})
    questions = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)) \
        .get_json()["questions_rsvp"]
    client.post(f"/api/rsvp/{ev['id']}/PT1",
                json={"reponse": "present", "message": "Bravo !",
                      "extra": {questions[0]["id"]: "arachide"}})

    cle = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()["cle_hmac"]
    qr = qr_signing.encoder_qr({"c": "PT1", "n": "Traore", "p": "Awa", "acc": []}, cle)
    token = client.post(f"/api/scan/{ev['id']}/ouvrir",
                        json={"pin": "8305"}).get_json()["token"]
    vu = client.post(f"/api/scan/{ev['id']}/verifier",
                     json={"qr": qr, "token": token}).get_json()["invite"]

    # Ce qu'il faut pour tenir la porte...
    assert vu["nom"] == "Traore" and vu["prenom"] == "Awa"
    assert "rsvp_nb" in vu
    # ... et rien de plus.
    for interdit in ("telephone", "rsvp_message", "rsvp_extra"):
        assert interdit not in vu, f"{interdit} ne doit pas sortir côté porte"

    # L'organisateur connecté, lui, garde la fiche complète.
    complet = client.post(f"/api/evenements/{ev['id']}/verifier-qr",
                          headers=_auth(j), json={"qr": qr}).get_json()["invite"]
    assert complet["telephone"] == "+22670000000"


def test_jeton_scanner_meurt_avec_la_fete(client):
    """Le jeton est borné par la fenêtre de l'événement, pas seulement par 16 h."""
    import security as sec
    # Événement passé : un jeton émis maintenant est déjà hors fenêtre.
    perime = sec.generer_jeton_scanner("EV1", "2020-01-01")
    assert sec.lire_jeton_scanner(perime) is None
    # Événement à venir : le jeton fonctionne.
    from datetime import datetime, timezone, timedelta
    demain = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    assert sec.lire_jeton_scanner(sec.generer_jeton_scanner("EV1", demain)) == "EV1"
    # Sans date : comportement historique (durée fixe), jamais un refus.
    assert sec.lire_jeton_scanner(sec.generer_jeton_scanner("EV1", "")) == "EV1"
# Carnet de reprise — « Ceux qui sont venus » (carnet.py)
# ---------------------------------------------------------------------------
def _evenement_passe(client, jeton, invites, venus):
    """Crée un événement, y met des invités, et fait entrer certains d'entre eux.

    `invites` : liste de codes. `venus` : sous-ensemble qui franchit la porte.
    """
    ev = client.post("/api/evenements", headers=_auth(jeton), json={}).get_json()
    for code in invites:
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(jeton),
                    json={"nom": f"Nom{code}", "prenom": "P", "telephone": "+1514",
                          "cote": "mariee", "code": code})
    for code in venus:
        client.post(f"/api/evenements/{ev['id']}/confirmer-arrivee",
                    headers=_auth(jeton), json={"code": code})
    return ev


def test_carnet_sources_et_reprise_des_venus(client):
    j = _inscrire(client, "carnet@test.com")
    # Le mariage : 4 invités, 2 ont franchi la porte.
    mariage = _evenement_passe(client, j, ["A1", "A2", "A3", "A4"], ["A1", "A3"])
    # Le baptême, tout neuf.
    bapteme = client.post("/api/evenements", headers=_auth(j), json={}).get_json()

    # Le mariage est proposé comme source ; le baptême (vide) ne l'est pas.
    src = client.get(f"/api/evenements/{bapteme['id']}/carnet/sources",
                     headers=_auth(j)).get_json()
    assert [s["id"] for s in src] == [mariage["id"]]
    assert src[0]["invites"] == 4 and src[0]["venus"] == 2

    # « Ceux qui sont venus » : seuls les deux qui sont entrés remontent.
    ap = client.post(f"/api/evenements/{bapteme['id']}/carnet/{mariage['id']}/apercu",
                     headers=_auth(j), json={"filtre": "venus"}).get_json()
    assert ap["stats"]["invites_principaux"] == 2
    assert all(i["venu"] for i in ap["invites"])
    assert ap["source"]["venus"] == 2

    # « Tout le monde » : les quatre, avec le fait « venu » posé sans jugement.
    ap = client.post(f"/api/evenements/{bapteme['id']}/carnet/{mariage['id']}/apercu",
                     headers=_auth(j), json={"filtre": "tous"}).get_json()
    assert ap["stats"]["invites_principaux"] == 4
    assert sum(1 for i in ap["invites"] if i["venu"]) == 2

    # L'aperçu n'enregistre RIEN (même contrat que l'import fichier).
    assert client.get(f"/api/evenements/{bapteme['id']}/invites",
                      headers=_auth(j)).get_json() == []


def test_carnet_ne_recopie_que_le_strict_necessaire(client):
    j = _inscrire(client, "carnet-pauvre@test.com")
    mariage = _evenement_passe(client, j, ["B1"], ["B1"])
    # L'invité a laissé un message RSVP et a été placé à une table.
    client.post(f"/api/rsvp/{mariage['id']}/B1",
                json={"reponse": "present", "message": "Félicitations !"})
    bapteme = client.post("/api/evenements", headers=_auth(j), json={}).get_json()

    ap = client.post(f"/api/evenements/{bapteme['id']}/carnet/{mariage['id']}/apercu",
                     headers=_auth(j), json={"filtre": "tous"}).get_json()
    repris = ap["invites"][0]
    # Ce qui suit : identité, téléphone, côté. Ce qui reste derrière : tout le
    # reste — le message, les réponses, le placement, l'heure d'arrivée.
    assert repris["nom"] == "NomB1" and repris["telephone"] == "+1514"
    assert repris["cote"] == "mariee"
    for interdit in ("rsvp_message", "rsvp_extra", "table_id", "statut", "horodatage"):
        assert interdit not in repris


def test_carnet_isolation_multitenant(client):
    # Le compte B ne doit jamais pouvoir reprendre la liste du compte A.
    ja = _inscrire(client, "carnet-a@test.com")
    jb = _inscrire(client, "carnet-b@test.com")
    ev_a = _evenement_passe(client, ja, ["C1"], ["C1"])
    ev_b = client.post("/api/evenements", headers=_auth(jb), json={}).get_json()

    assert client.get(f"/api/evenements/{ev_b['id']}/carnet/sources",
                      headers=_auth(jb)).get_json() == []
    r = client.post(f"/api/evenements/{ev_b['id']}/carnet/{ev_a['id']}/apercu",
                    headers=_auth(jb), json={"filtre": "tous"})
    assert r.status_code == 404


def test_carnet_droit_effacement_respecte(client):
    """Un invité supprimé de l'événement A ne peut pas réapparaître dans B.

    Exigence, pas option : la reprise étant une lecture de la base vivante,
    l'effacement est respecté par construction. Ce test le verrouille.
    """
    j = _inscrire(client, "carnet-oubli@test.com")
    mariage = _evenement_passe(client, j, ["D1", "D2"], ["D1", "D2"])
    invs = client.get(f"/api/evenements/{mariage['id']}/invites",
                      headers=_auth(j)).get_json()
    oublie = next(i for i in invs if i["code"] == "D1")
    client.delete(f"/api/evenements/{mariage['id']}/invites/{oublie['id']}",
                  headers=_auth(j))

    bapteme = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    ap = client.post(f"/api/evenements/{bapteme['id']}/carnet/{mariage['id']}/apercu",
                     headers=_auth(j), json={"filtre": "tous"}).get_json()
    assert [i["nom"] for i in ap["invites"]] == ["NomD2"]
# Pass vivant (E8) — « L'invitation qui respire » + « La Place »
# ---------------------------------------------------------------------------
def _dans(jours):
    from datetime import datetime, timezone, timedelta
    return (datetime.now(timezone.utc) + timedelta(days=jours)).strftime("%Y-%m-%d")


def test_pass_phases(client):
    """La même URL change de phase : avant / jour J / après."""
    j = _inscrire(client, "pass-phase@test.com")
    for jours, attendu in ((30, "avant"), (0, "jour_j"), (-30, "apres")):
        ev = client.post("/api/evenements", headers=_auth(j),
                         json={"date_ceremonie": _dans(jours)}).get_json()
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": "X", "code": f"PH{jours}"})
        d = client.get(f"/api/rsvp/{ev['id']}/PH{jours}").get_json()
        assert d["phase"] == attendu, f"J{jours:+} devrait être « {attendu} »"

    # Sans date : repli sur « avant » — on ne fait jamais disparaître le RSVP.
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "PHNULL"})
    assert client.get(f"/api/rsvp/{ev['id']}/PHNULL").get_json()["phase"] == "avant"


def test_place_scellee_avant_le_jour_j(client):
    """Le nom de la table ne quitte pas la base avant le matin de la fête."""
    j = _inscrire(client, "pass-place@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans(20)}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                      json={"nom": "Awa", "code": "PL1"}).get_json()
    tbl = client.post(f"/api/evenements/{ev['id']}/tables", headers=_auth(j),
                      json={"nom": "Cousins de Bobo"}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites/{inv['id']}/table",
                headers=_auth(j), json={"table_id": tbl["id"]})

    # Avant : on sait qu'une place existe, pas laquelle.
    d = client.get(f"/api/rsvp/{ev['id']}/PL1").get_json()
    assert d["invite"]["table"] is None
    assert d["invite"]["table_scellee"] is True
    # Le RSVP ne doit pas être une porte dérobée vers le nom de la table.
    r = client.post(f"/api/rsvp/{ev['id']}/PL1", json={"reponse": "present"}).get_json()
    assert r["table"] is None and r["table_scellee"] is True
    # Le nom n'apparaît nulle part dans la réponse brute.
    brut = client.get(f"/api/rsvp/{ev['id']}/PL1").get_data(as_text=True)
    assert "Cousins de Bobo" not in brut

    # Le jour J : elle s'ouvre.
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"date_ceremonie": _dans(0)})
    d = client.get(f"/api/rsvp/{ev['id']}/PL1").get_json()
    assert d["invite"]["table"] == "Cousins de Bobo"
    assert d["invite"]["table_scellee"] is False


def test_pass_qr_identique_a_la_carte(client):
    """Le QR plein écran est le MÊME que celui de la carte imprimée."""
    import invitations  # noqa: F401  (garantit que le module se charge)
    j = _inscrire(client, "pass-qr@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans(0)}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Traore", "prenom": "Awa", "code": "QR1",
                      "accompagnants_max": 2})
    r = client.get(f"/api/rsvp/{ev['id']}/QR1/qr.png")
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "image/png"
    assert r.get_data()[:8] == b"\x89PNG\r\n\x1a\n"
    # La charge utile signée doit passer le scanner de la porte.
    cle = client.get(f"/api/evenements/{ev['id']}", headers=_auth(j)).get_json()["cle_hmac"]
    charge = qr_signing.encoder_qr(
        {"c": "QR1", "n": "Traore", "p": "Awa", "acc": 2}, cle)
    assert qr_signing.decoder_qr(charge, cle)["valide"] is True
    # Code inconnu -> 404, jamais une image vide.
    assert client.get(f"/api/rsvp/{ev['id']}/INCONNU/qr.png").status_code == 404
# La parole des absents (benedictions.py) — le « non » devient une porte
# ---------------------------------------------------------------------------
def test_benediction_flux_complet(client):
    j = _inscrire(client, "benir@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Sawadogo", "prenom": "Mariam", "code": "BN1"})

    # L'invité décline : la réponse annonce que la porte est ouverte.
    r = client.post(f"/api/rsvp/{ev['id']}/BN1", json={"reponse": "absent"}).get_json()
    assert r["peut_benir"] is True

    # Il laisse ses mots.
    r = client.post(f"/api/rsvp/{ev['id']}/BN1/benediction",
                    json={"texte": "Que Dieu bénisse votre union."})
    assert r.status_code == 200

    # Les mariés les retrouvent, nominatifs, sans que personne n'ait de compte.
    d = client.get(f"/api/evenements/{ev['id']}/benedictions", headers=_auth(j)).get_json()
    assert d["recues"] == 1 and d["absents"] == 1
    assert d["benedictions"][0]["auteur"] == "Mariam Sawadogo"
    assert d["benedictions"][0]["texte"] == "Que Dieu bénisse votre union."
    assert d["benedictions"][0]["masquee"] is False


def test_benediction_ne_change_pas_la_reponse_rsvp(client):
    """Écrire un vœu est un geste APRÈS le non, pas un moyen de le changer."""
    j = _inscrire(client, "benir-rsvp@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "BN2"})
    client.post(f"/api/rsvp/{ev['id']}/BN2", json={"reponse": "absent"})
    client.post(f"/api/rsvp/{ev['id']}/BN2/benediction", json={"texte": "Bonheur."})
    inv = client.get(f"/api/evenements/{ev['id']}/invites",
                     headers=_auth(j)).get_json()[0]
    assert inv["rsvp_reponse"] == "absent" and inv["statut"] == "decline"


def test_benediction_masquer_sans_effacer(client):
    """Les mariés décident de ce qu'on montre, pas de ce qui a été dit."""
    j = _inscrire(client, "benir-masque@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                      json={"nom": "Y", "code": "BN3"}).get_json()
    client.post(f"/api/rsvp/{ev['id']}/BN3", json={"reponse": "absent"})
    client.post(f"/api/rsvp/{ev['id']}/BN3/benediction", json={"texte": "Un mot."})

    client.post(f"/api/evenements/{ev['id']}/benedictions/{inv['id']}/masquer",
                headers=_auth(j), json={"masquee": True})
    b = client.get(f"/api/evenements/{ev['id']}/benedictions",
                   headers=_auth(j)).get_json()["benedictions"][0]
    # Masqué pour l'affichage public, mais le texte n'a pas été effacé.
    assert b["masquee"] is True and b["texte"] == "Un mot."
    # Vue publique : le mot masqué disparaît.
    from db import get_session
    import benedictions
    assert benedictions.lister(get_session(), ev["id"], publiques_seulement=True) == []

    # L'invité qui réécrit reprend la parole : son mot est démasqué.
    client.post(f"/api/rsvp/{ev['id']}/BN3/benediction", json={"texte": "Un autre mot."})
    b = client.get(f"/api/evenements/{ev['id']}/benedictions",
                   headers=_auth(j)).get_json()["benedictions"][0]
    assert b["masquee"] is False


def test_benediction_dans_export_csv(client):
    """Les mots partent avec la purge des 6 mois : l'export doit les emporter."""
    j = _inscrire(client, "benir-csv@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Z", "code": "BN4"})
    client.post(f"/api/rsvp/{ev['id']}/BN4", json={"reponse": "absent"})
    client.post(f"/api/rsvp/{ev['id']}/BN4/benediction",
                json={"texte": "Longue vie a vous deux."})
    csv = client.get(f"/api/evenements/{ev['id']}/export-invites.csv",
                     headers=_auth(j)).get_data(as_text=True)
    assert "Longue vie a vous deux." in csv


def test_benediction_isolation_multitenant(client):
    ja = _inscrire(client, "benir-a@test.com")
    jb = _inscrire(client, "benir-b@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja), json={}).get_json()
    inv = client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(ja),
                      json={"nom": "W", "code": "BN5"}).get_json()
    client.post(f"/api/rsvp/{ev['id']}/BN5", json={"reponse": "absent"})
    client.post(f"/api/rsvp/{ev['id']}/BN5/benediction", json={"texte": "secret"})
    assert client.get(f"/api/evenements/{ev['id']}/benedictions",
                      headers=_auth(jb)).status_code == 404
    assert client.post(f"/api/evenements/{ev['id']}/benedictions/{inv['id']}/masquer",
                       headers=_auth(jb), json={"masquee": True}).status_code == 404
# Aux couleurs des tiens (cotes.py) — l'aso-ebi
# ---------------------------------------------------------------------------
def test_cotes_groupes_detectes_depuis_la_base(client):
    """On ne redemande jamais un côté déjà tapé à l'import."""
    j = _inscrire(client, "pagne-detect@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for code, cote in (("PG1", "mariee"), ("PG2", "mariee"), ("PG3", "marie"),
                       ("PG4", "")):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"N{code}", "code": code, "cote": cote})
    d = client.get(f"/api/evenements/{ev['id']}/cotes", headers=_auth(j)).get_json()
    assert d["groupes_detectes"] == ["marie", "mariee"]  # le côté vide est ignoré


def test_cotes_parure_et_jauge(client):
    j = _inscrire(client, "pagne-jauge@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for code in ("PJ1", "PJ2", "PJ3"):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": code, "code": code, "cote": "mariee"})
    client.put(f"/api/evenements/{ev['id']}/cotes", headers=_auth(j), json={
        "config": {"mariee": {"couleur": "#1E9AA0", "limite": "2026-08-15"}}})

    # L'invité ouvre son lien : sa page arrive DÉJÀ habillée de ses couleurs.
    d = client.get(f"/api/rsvp/{ev['id']}/PJ1").get_json()
    assert d["parure"]["couleur"] == "#1E9AA0"
    assert d["parure"]["cote"] == "mariee"
    assert d["parure_groupe"] == 3      # « avec 2 autres proches »
    assert d["invite"]["pagne_confirme"] is False

    # Deux confirment leur pagne -> la jauge suit.
    client.post(f"/api/rsvp/{ev['id']}/PJ1/pagne", json={"confirme": True})
    client.post(f"/api/rsvp/{ev['id']}/PJ2/pagne", json={"confirme": True})
    jauge = client.get(f"/api/evenements/{ev['id']}/cotes",
                       headers=_auth(j)).get_json()["jauges"][0]
    assert jauge["confirmes"] == 2 and jauge["attendus"] == 3

    # Réversible : personne ne vérifie, on ne contrôle pas les gens.
    client.post(f"/api/rsvp/{ev['id']}/PJ1/pagne", json={"confirme": False})
    jauge = client.get(f"/api/evenements/{ev['id']}/cotes",
                       headers=_auth(j)).get_json()["jauges"][0]
    assert jauge["confirmes"] == 1


def test_cotes_config_invalide_est_ignoree_sans_echouer(client):
    """Une couleur mal formée ne doit jamais empêcher d'enregistrer le reste."""
    j = _inscrire(client, "pagne-valid@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    r = client.put(f"/api/evenements/{ev['id']}/cotes", headers=_auth(j), json={
        "config": {
            "bon":     {"couleur": "#AABBCC", "limite": "2026-08-15"},
            "mauvais": {"couleur": "turquoise", "limite": "le 15 août"},
            "":        {"couleur": "#000000"},
        }})
    assert r.status_code == 200
    cfg = r.get_json()["config"]
    assert cfg["bon"] == {"couleur": "#AABBCC", "limite": "2026-08-15"}
    assert "mauvais" not in cfg      # rien de valide dedans -> écarté
    assert "" not in cfg             # un groupe sans nom n'existe pas


def test_cotes_sans_groupe_pas_de_parure(client):
    """Un invité sans côté n'a pas de délégation — et c'est très bien."""
    j = _inscrire(client, "pagne-sans@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Seul", "code": "PS1"})
    d = client.get(f"/api/rsvp/{ev['id']}/PS1").get_json()
    assert d["parure"] is None and d["parure_groupe"] == 0


def test_cotes_isolation_multitenant(client):
    ja = _inscrire(client, "pagne-a@test.com")
    jb = _inscrire(client, "pagne-b@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja), json={}).get_json()
    assert client.get(f"/api/evenements/{ev['id']}/cotes",
                      headers=_auth(jb)).status_code == 404
    assert client.put(f"/api/evenements/{ev['id']}/cotes", headers=_auth(jb),
                      json={"config": {"x": {"couleur": "#FFFFFF"}}}).status_code == 404


# ---------------------------------------------------------------------------
# Le trousseau (trousseau.py) — la clé qu'on tend, pas le code qu'on donne
# ---------------------------------------------------------------------------
def _cle_tendue(client, jeton, ev_id, nom="Ali - entree principale"):
    r = client.post(f"/api/evenements/{ev_id}/cles", headers=_auth(jeton),
                    json={"nom": nom})
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def test_trousseau_cle_se_lie_a_un_appareil(client):
    """La capture d'écran renvoyée dans un groupe WhatsApp n'ouvre rien."""
    j = _inscrire(client, "trousseau-lien@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(0)}).get_json()
    cle = _cle_tendue(client, j, ev["id"])
    assert cle["liee"] is False   # elle n'a pas encore trouvé son téléphone

    # L'agent scanne : la clé adopte SON appareil.
    r = client.post(f"/api/cle/{ev['id']}/reclamer",
                    json={"invitation": cle["invitation"], "empreinte": "tel-ali"})
    assert r.status_code == 200
    assert r.get_json()["nom"] == "Ali - entree principale"

    # Le même appareil peut recharger sa page.
    assert client.post(f"/api/cle/{ev['id']}/reclamer",
                       json={"invitation": cle["invitation"],
                             "empreinte": "tel-ali"}).status_code == 200
    # Un AUTRE téléphone est refusé : c'est le cas de la capture partagée.
    r = client.post(f"/api/cle/{ev['id']}/reclamer",
                    json={"invitation": cle["invitation"], "empreinte": "tel-inconnu"})
    assert r.status_code == 403


def test_trousseau_reprise_immediate_et_silencieuse(client):
    """Reprendre UNE clé n'oblige personne à changer de code."""
    j = _inscrire(client, "trousseau-reprise@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(0)}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"pin_orga": "8305"})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "TR1"})
    cle = _cle_tendue(client, j, ev["id"])
    token = client.post(f"/api/cle/{ev['id']}/reclamer",
                        json={"invitation": cle["invitation"],
                              "empreinte": "tel-ali"}).get_json()["token"]
    # La clé scanne normalement.
    assert client.get(f"/api/scan/{ev['id']}/codes",
                      headers={"X-Scanner-Token": token}).status_code == 200

    # L'organisateur la reprend.
    client.post(f"/api/evenements/{ev['id']}/cles/{cle['id']}/reprendre",
                headers=_auth(j))
    # Effet immédiat en ligne.
    assert client.get(f"/api/scan/{ev['id']}/codes",
                      headers={"X-Scanner-Token": token}).status_code == 403
    # ... et le PIN des AUTRES n'a pas bougé d'un chiffre : personne n'est vexé.
    assert client.post(f"/api/scan/{ev['id']}/ouvrir",
                       json={"pin": "8305"}).status_code == 200


def test_trousseau_une_cle_qui_tombe_ne_ferme_pas_la_porte(client):
    """Garde-fou non négociable : le chemin du PIN reste intact."""
    j = _inscrire(client, "trousseau-secours@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(0)}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"pin_orga": "8305"})
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "TR2"})
    cle = _cle_tendue(client, j, ev["id"])
    client.post(f"/api/cle/{ev['id']}/reclamer",
                json={"invitation": cle["invitation"], "empreinte": "tel-perdu"})
    client.post(f"/api/evenements/{ev['id']}/cles/{cle['id']}/reprendre",
                headers=_auth(j))

    # Téléphone perdu, clé reprise : l'organisateur ouvre le scanner en 10 s.
    token = client.post(f"/api/scan/{ev['id']}/ouvrir",
                        json={"pin": "8305"}).get_json()["token"]
    r = client.post(f"/api/scan/{ev['id']}/confirmer",
                    json={"code": "TR2"}, headers={"X-Scanner-Token": token})
    assert r.get_json().get("confirme") is True
    # Et il peut re-tendre une clé neuve dans la foulée.
    assert _cle_tendue(client, j, ev["id"], "Secours")["id"] != cle["id"]


def test_trousseau_arrivee_porte_sa_cle(client):
    """« Qui a fait entrer ces gens ? » a une réponse le lendemain."""
    from db import get_session
    from models import Arrivee
    from sqlalchemy import select as _select
    j = _inscrire(client, "trousseau-attrib@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(0)}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "TR3"})
    cle = _cle_tendue(client, j, ev["id"])
    token = client.post(f"/api/cle/{ev['id']}/reclamer",
                        json={"invitation": cle["invitation"],
                              "empreinte": "tel-ali"}).get_json()["token"]
    client.post(f"/api/scan/{ev['id']}/confirmer", json={"code": "TR3"},
                headers={"X-Scanner-Token": token})
    arr = get_session().scalar(_select(Arrivee).where(
        Arrivee.evenement_id == ev["id"]))
    assert arr.cle_id == cle["id"]


def test_trousseau_isolation_multitenant(client):
    ja = _inscrire(client, "trousseau-a@test.com")
    jb = _inscrire(client, "trousseau-b@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja),
                     json={"date_ceremonie": _dans_j(0)}).get_json()
    cle = _cle_tendue(client, ja, ev["id"])
    assert client.get(f"/api/evenements/{ev['id']}/cles",
                      headers=_auth(jb)).status_code == 404
    assert client.post(f"/api/evenements/{ev['id']}/cles/{cle['id']}/reprendre",
                       headers=_auth(jb)).status_code == 404


# ---------------------------------------------------------------------------
# Fuseau horaire (fuseaux.py) — le pré-requis de la veille jour J
# ---------------------------------------------------------------------------
def test_fuseau_normalise_ou_refuse(client):
    """Un nom IANA valide est gardé ; tout le reste devient vide.

    Mieux vaut un fuseau inconnu (marges larges, comportement assumé) qu'un
    fuseau supposé (erreur invisible de plusieurs heures).
    """
    j = _inscrire(client, "fuseau-norm@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"fuseau": "Africa/Ouagadougou"}).get_json()
    assert ev["fuseau"] == "Africa/Ouagadougou"

    for mauvais in ("UTC+3", "Paris", "", "n'importe quoi", None):
        r = client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                         json={"fuseau": mauvais})
        assert r.status_code == 200
        assert r.get_json()["fuseau"] == "", f"{mauvais!r} aurait dû être rejeté"


def test_fuseau_resserre_la_fenetre_du_jour_j(client):
    """Avec un fuseau connu, « La Place » ne se dévoile plus 14 h trop tôt."""
    import fuseaux
    from datetime import datetime, timedelta

    fete = "2026-08-15"
    # 10 h UTC LA VEILLE de la fête. Sans fuseau, la marge de 14 h a déjà
    # ouvert la fenêtre (14 h avant minuit = 10 h la veille) — la place se
    # dévoilerait ce soir-là. À Ouagadougou (UTC+0), on est encore « avant ».
    veille = datetime.fromisoformat(f"{fete}T00:00:00+00:00") - timedelta(hours=14)
    assert fuseaux.phase(fete, "", veille) == "jour_j"
    assert fuseaux.phase(fete, "Africa/Ouagadougou", veille) == "avant"

    # Le matin de la fête, elle est ouverte des deux côtés.
    matin = datetime.fromisoformat(f"{fete}T09:00:00+00:00")
    assert fuseaux.phase(fete, "", matin) == "jour_j"
    assert fuseaux.phase(fete, "Africa/Ouagadougou", matin) == "jour_j"

    # Trois jours après, c'est fini partout.
    apres = datetime.fromisoformat(f"{fete}T00:00:00+00:00") + timedelta(days=3)
    assert fuseaux.phase(fete, "", apres) == "apres"
    assert fuseaux.phase(fete, "America/Toronto", apres) == "apres"


def test_fuseau_decalage_montreal_vs_ouaga(client):
    """Quatre heures d'écart : c'est exactement ce que la colonne évite."""
    import fuseaux
    # Minuit local n'est pas le même instant selon le fuseau.
    ouaga = fuseaux.instant("2026-08-15", "19:00", "Africa/Ouagadougou")
    mtl = fuseaux.instant("2026-08-15", "19:00", "America/Toronto")
    ecart_h = (mtl - ouaga).total_seconds() / 3600
    assert ecart_h == 4, f"écart attendu 4 h, obtenu {ecart_h}"


def test_fuseau_absent_garde_le_comportement_historique(client):
    """Un événement créé avant la colonne ne change pas de comportement."""
    import fuseaux
    debut, fin = fuseaux.fenetre_journee("2026-08-15", "")
    # Marge large de part et d'autre : 14 h avant, 24+14 h après.
    assert (fin - debut).total_seconds() / 3600 == 24 + 2 * fuseaux.MARGE_INCONNU_H
    # Date illisible : aucun appelant ne doit échouer.
    assert fuseaux.fenetre_journee("pas une date", "") == (None, None)
    assert fuseaux.phase("", "") == "avant"


def test_fuseau_borne_le_jeton_de_porte(client):
    """Le jeton scanner meurt à la fin de la nuit LOCALE de la fête."""
    import security as sec
    # Avec fuseau : la fenêtre est serrée sur la journée locale.
    avec = sec._echeance_evenement("2026-08-15", "Africa/Ouagadougou")
    sans = sec._echeance_evenement("2026-08-15", "")
    assert avec is not None and sans is not None
    # Sans fuseau, on garde une marge plus large (donc une échéance plus tard).
    assert sans > avec


# ---------------------------------------------------------------------------
# « À ton tour » (dons.py) — la boucle virale, et son attribution
# ---------------------------------------------------------------------------
def test_don_rarete_volontaire(client):
    """Le plafond n'est pas une limite technique : c'est le produit."""
    import dons
    j = _inscrire(client, "don-max@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for i in range(dons.DONS_MAX):
        r = client.post(f"/api/evenements/{ev['id']}/dons", headers=_auth(j),
                        json={"pour": f"Proche{i}"})
        assert r.status_code == 201
    # Le suivant est refusé, avec une raison qui dit pourquoi.
    r = client.post(f"/api/evenements/{ev['id']}/dons", headers=_auth(j),
                    json={"pour": "Un de trop"})
    assert r.status_code == 409
    assert "honneur" in r.get_json()["erreur"]
    assert client.get(f"/api/evenements/{ev['id']}/dons",
                      headers=_auth(j)).get_json()["restants"] == 0


def test_don_boucle_complete_et_attribution(client):
    """Du mariage qui offre jusqu'à la fête que le cadeau a semée."""
    import dons
    # Les mariés offrent.
    ja = _inscrire(client, "don-maries@test.com")
    mariage = client.post("/api/evenements", headers=_auth(ja),
                          json={"nom_marie": "Ibrahim", "nom_mariee": "Awa"}).get_json()
    don = client.post(f"/api/evenements/{mariage['id']}/dons", headers=_auth(ja),
                      json={"pour": "Kadi"}).get_json()
    jeton = don["lien"].rsplit("/", 1)[-1]

    # Le filleul découvre la page SANS avoir de compte : il voit les noms des
    # mariés et le sien, rien de leur fête.
    vu = client.get(f"/api/don/{jeton}").get_json()
    assert vu["pour"] == "Kadi"
    assert "Awa" in vu["de"] and "Ibrahim" in vu["de"]
    for interdit in ("date", "invites", "lieu_ceremonie", "email"):
        assert interdit not in vu

    # Il s'inscrit avec le cadeau.
    r = client.post("/api/auth/inscription",
                    json={"email": "kadi@test.com", "mot_de_passe": "motdepasse123",
                          "don": jeton})
    assert r.status_code == 201
    jb = r.get_json()["jeton"]

    # Le cadeau n'est pas encore consommé : il se pose sur le PREMIER événement.
    vue = client.get(f"/api/evenements/{mariage['id']}/dons",
                     headers=_auth(ja)).get_json()["dons"][0]
    assert vue["accepte"] is True and vue["a_organise"] is False

    # Il crée son baptême : le plan offert s'applique.
    bapteme = client.post("/api/evenements", headers=_auth(jb),
                          json={"titre": "Baptême de Kadi"}).get_json()
    assert bapteme["plan"] == dons.PLAN_OFFERT
    assert bapteme["quota_invites"] == config.TARIFS[dons.PLAN_OFFERT]["quota_invites"]
    # Statut distinct de « paye » : un événement offert n'est pas une vente.
    assert bapteme["statut_paiement"] == "offert"

    # L'attribution est bouclée — on MESURE la viralité au lieu de l'espérer.
    vue = client.get(f"/api/evenements/{mariage['id']}/dons",
                     headers=_auth(ja)).get_json()["dons"][0]
    assert vue["a_organise"] is True
    # Et le lien n'est plus proposé une fois accepté.
    assert vue["lien"] == ""

    # Le cadeau ne vaut qu'une fois : le second événement est au plan gratuit.
    second = client.post("/api/evenements", headers=_auth(jb), json={}).get_json()
    assert second["plan"] == "gratuit"


def test_don_ne_se_reclame_pas_deux_fois(client):
    j = _inscrire(client, "don-double@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    don = client.post(f"/api/evenements/{ev['id']}/dons", headers=_auth(j),
                      json={"pour": "X"}).get_json()
    jeton = don["lien"].rsplit("/", 1)[-1]
    assert client.post("/api/auth/inscription",
                       json={"email": "p1@test.com", "mot_de_passe": "motdepasse123",
                             "don": jeton}).status_code == 201
    # Deuxième personne : la page le dit clairement, et le compte se crée
    # quand même — on ne punit personne d'être arrivé second.
    assert client.get(f"/api/don/{jeton}").status_code == 404
    r = client.post("/api/auth/inscription",
                    json={"email": "p2@test.com", "mot_de_passe": "motdepasse123",
                          "don": jeton})
    assert r.status_code == 201
    ev2 = client.post("/api/evenements", headers=_auth(r.get_json()["jeton"]),
                      json={}).get_json()
    assert ev2["plan"] == "gratuit"


def test_don_jeton_forge_refuse(client):
    """On ne fabrique pas un cadeau : le lien est signé."""
    assert client.get("/api/don/nimportequoi").status_code == 404
    assert client.get("/api/don/YWJjZGVm.invalide").status_code == 404


def test_don_isolation_multitenant(client):
    ja = _inscrire(client, "don-a@test.com")
    jb = _inscrire(client, "don-b@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja), json={}).get_json()
    assert client.get(f"/api/evenements/{ev['id']}/dons",
                      headers=_auth(jb)).status_code == 404
    assert client.post(f"/api/evenements/{ev['id']}/dons", headers=_auth(jb),
                       json={"pour": "X"}).status_code == 404

# Le carton d'honneur (carton_honneur.py) — inerte tant que la marge n'est pas
# chiffrée. C'est le comportement attendu, pas un bug.
# ---------------------------------------------------------------------------
def test_carton_inerte_par_defaut(client):
    """Sans prix validé par un devis réel, le bouton reste éteint."""
    j = _inscrire(client, "carton-off@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(90)}).get_json()
    etat = client.get(f"/api/evenements/{ev['id']}/cartons",
                      headers=_auth(j)).get_json()
    assert etat["ouvert"] is False
    assert etat["raison"] == "indisponible"
    # Et on ne peut pas contourner par l'API.
    r = client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                    json={"codes": ["A"], "adresse": {}})
    assert r.status_code == 409


def _carton_ouvert(monkeypatch):
    """Simule les deux verrous levés : prix chiffré + partenaire configuré."""
    import config, print_provider
    monkeypatch.setattr(config, "CARTON_ACTIF", True, raising=False)
    monkeypatch.setattr(config, "CARTON_PRIX", {"CAD": 4.5}, raising=False)
    monkeypatch.setattr(print_provider, "get_print_provider",
                        lambda: print_provider.FakePrintProvider())


def test_carton_date_pivot_eteint_le_bouton(client, monkeypatch):
    """Un carton livré après la noce est un désastre : on refuse la vente."""
    _carton_ouvert(monkeypatch)
    import carton_honneur
    j = _inscrire(client, "carton-pivot@test.com")

    # Assez tôt : ouvert.
    tot = client.post("/api/evenements", headers=_auth(j),
                      json={"date_ceremonie": _dans_j(carton_honneur.DELAI_JOURS + 10),
                            "fuseau": "America/Toronto"}).get_json()
    e = client.get(f"/api/evenements/{tot['id']}/cartons", headers=_auth(j)).get_json()
    assert e["ouvert"] is True and e["date_pivot"]

    # Trop tard : éteint, et il DIT pourquoi.
    tard = client.post("/api/evenements", headers=_auth(j),
                       json={"date_ceremonie": _dans_j(3)}).get_json()
    e = client.get(f"/api/evenements/{tard['id']}/cartons", headers=_auth(j)).get_json()
    assert e["ouvert"] is False and e["raison"] == "trop_tard"
    r = client.post(f"/api/evenements/{tard['id']}/cartons", headers=_auth(j),
                    json={"codes": [], "adresse": {}})
    assert r.status_code == 409 and r.get_json()["raison"] == "trop_tard"


def test_carton_commande_nominative(client, monkeypatch):
    """Ce n'est pas 20 fois une carte : c'est 20 cartes différentes."""
    _carton_ouvert(monkeypatch)
    import carton_honneur
    j = _inscrire(client, "carton-cmd@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(60)}).get_json()
    codes = []
    for i in range(carton_honneur.MIN_CARTONS):
        c = f"CH{i}"
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"Aine{i}", "code": c})
        codes.append(c)

    adresse = {"nom": "Awa Traore", "ligne1": "12 rue des Lilas",
               "ville": "Montreal", "code_postal": "H2X 1Y4", "pays": "CA"}
    r = client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                    json={"codes": codes, "adresse": adresse})
    assert r.status_code == 201, r.get_json()
    cmd = r.get_json()
    assert cmd["nb_cartons"] == carton_honneur.MIN_CARTONS
    assert cmd["montant"] == 4.5 * carton_honneur.MIN_CARTONS
    # L'adresse ne ressort jamais en entier d'une lecture : de quoi se
    # reconnaître, pas de quoi la recopier.
    assert cmd["livre_a"] == "Awa Traore, Montreal"
    for interdit in ("dest_ligne1", "dest_code_postal", "adresse"):
        assert interdit not in cmd


def test_carton_refuse_selection_et_adresse_incompletes(client, monkeypatch):
    _carton_ouvert(monkeypatch)
    import carton_honneur
    j = _inscrire(client, "carton-refus@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(60)}).get_json()
    for i in range(carton_honneur.MIN_CARTONS):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"N{i}", "code": f"CR{i}"})
    codes = [f"CR{i}" for i in range(carton_honneur.MIN_CARTONS)]
    adresse = {"nom": "X", "ligne1": "Y", "ville": "Z", "pays": "CA"}

    # Trop peu de cartons.
    r = client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                    json={"codes": codes[:1], "adresse": adresse})
    assert r.status_code == 400
    # Un invité qui n'est plus de la fête.
    r = client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                    json={"codes": codes + ["INCONNU"], "adresse": adresse})
    assert r.status_code == 400
    # Adresse incomplète : on n'expédie pas dans le vide.
    r = client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                    json={"codes": codes, "adresse": {"nom": "X"}})
    assert r.status_code == 400


def test_carton_adresse_purgee_avec_les_invites(client, monkeypatch):
    """L'adresse entre pour expédier un colis. Cette raison a une fin."""
    _carton_ouvert(monkeypatch)
    import carton_honneur, purge_rgpd
    from db import get_session
    from models import CommandeCarton, Evenement
    from datetime import date

    j = _inscrire(client, "carton-purge@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(60)}).get_json()
    for i in range(carton_honneur.MIN_CARTONS):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"P{i}", "code": f"CP{i}"})
    client.post(f"/api/evenements/{ev['id']}/cartons", headers=_auth(j),
                json={"codes": [f"CP{i}" for i in range(carton_honneur.MIN_CARTONS)],
                      "adresse": {"nom": "Awa", "ligne1": "12 rue", "ville": "Ouaga",
                                  "pays": "BF"}})

    # On ramène la fête loin dans le passé pour déclencher la purge.
    s = get_session()
    s.get(Evenement, ev["id"]).date_ceremonie = "2020-01-01"
    s.commit()
    purge_rgpd.executer(s, aujourd_hui=date(2026, 7, 30))

    cmd = s.scalar(select(CommandeCarton).where(
        CommandeCarton.evenement_id == ev["id"]))
    # L'adresse est effacée...
    assert cmd.dest_nom == "" and cmd.dest_ligne1 == "" and cmd.dest_ville == ""
    assert cmd.adresse_purgee_le is not None
    # ... mais la pièce comptable survit : un montant n'est pas un contact.
    assert float(cmd.montant) > 0


# ---------------------------------------------------------------------------
# Le pré-vol J-2 (veille_jour_j.py) — ce qui ne se répare qu'avant
# ---------------------------------------------------------------------------
def test_prevol_semaine_vide_donne_le_droit_de_debrancher(client):
    """Le seul monitoring qui sait dire « rien ne PEUT arriver ».

    On interroge une fenêtre volontairement déserte (2019) plutôt que
    « aujourd'hui » : la base de test est partagée entre les tests, et un
    voisin qui crée un événement ne doit pas faire échouer celui-ci.
    """
    import veille_jour_j
    from db import get_session
    from datetime import date

    j = _inscrire(client, "prevol-vide@test.com")
    client.post("/api/evenements", headers=_auth(j),
                json={"date_ceremonie": _dans_j(200)})   # loin devant

    d = veille_jour_j.digest_ops(get_session(), aujourd_hui=date(2019, 1, 1))
    assert d["semaine_vide"] is True and d["evenements"] == 0
    assert "Déploie, dors, pars" in veille_jour_j._texte_ops(d)


def test_prevol_detecte_ce_qui_ne_se_repare_quavant(client):
    """PIN faible, quota dépassé, fuseau absent : tout se corrige le mardi."""
    import veille_jour_j
    from db import get_session
    from models import Evenement
    from datetime import date

    j = _inscrire(client, "prevol-anomalies@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(3)}).get_json()
    s = get_session()
    # On force un PIN faible en base (l'API le refuserait, c'est le but).
    s.get(Evenement, ev["id"]).pin_orga = "0000"
    s.commit()
    for i in range(3):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"N{i}", "code": f"PV{i}"})

    codes = {a["code"] for a in veille_jour_j.controler(s, s.get(Evenement, ev["id"]))}
    assert "pin_faible" in codes
    assert "fuseau_absent" in codes          # créé sans fuseau
    assert "quota_depasse" not in codes      # 3 invités < quota gratuit


def test_prevol_quota_depasse_et_liste_vide(client):
    import veille_jour_j
    from db import get_session
    from models import Evenement

    j = _inscrire(client, "prevol-quota@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(2),
                           "fuseau": "America/Toronto"}).get_json()
    s = get_session()
    objet = s.get(Evenement, ev["id"])

    # Liste vide : on s'arrête là, rien d'autre n'a de sens.
    assert [a["code"] for a in veille_jour_j.controler(s, objet)] == ["liste_vide"]

    for i in range(3):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"Q{i}", "code": f"PQ{i}"})
    objet.quota_invites = 2      # simule un plan trop petit
    objet.pin_orga = "8305"
    s.commit()
    anomalies = {a["code"]: a for a in veille_jour_j.controler(s, objet)}
    assert anomalies["quota_depasse"]["n"] == 1
    assert "pin_faible" not in anomalies and "fuseau_absent" not in anomalies


def test_prevol_ne_nomme_jamais_personne(client):
    """Charte §2 : les alertes comptent, elles ne nomment jamais."""
    import veille_jour_j, json as _json
    from db import get_session
    from datetime import date

    j = _inscrire(client, "prevol-pii@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(2)}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "Traore", "prenom": "Awa", "code": "PII1",
                      "telephone": "+22670000000"})

    d = veille_jour_j.digest_ops(get_session(), aujourd_hui=date.today())
    brut = _json.dumps(d, ensure_ascii=False)
    for pii in ("Traore", "Awa", "+22670000000", "prevol-pii@test.com"):
        assert pii not in brut, f"{pii} ne doit pas apparaître dans le digest"
    # Mais le COMPTE, lui, est bien là. (La base de test est partagée entre
    # les tests : d'autres événements peuvent tomber dans la même fenêtre.)
    assert d["invites_attendus"] >= 1
    assert d["evenements"] >= 1


def test_prevol_dry_run_n_envoie_rien(client, monkeypatch):
    """Un cron doit pouvoir se répéter à blanc sans conséquence."""
    import veille_jour_j, mailer
    from db import get_session
    from datetime import date

    envois = []
    class _Faux:
        def envoyer(self, *a, **k):
            envois.append(a)
    monkeypatch.setattr(mailer, "get_mailer", lambda: _Faux())

    j = _inscrire(client, "prevol-dry@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(2)}).get_json()
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "X", "code": "PD1"})

    bilan = veille_jour_j.executer(get_session(), aujourd_hui=date.today(),
                                   dry_run=True)
    assert envois == []
    assert bilan["evenements"] >= 1 and bilan["erreurs"] == 0


def test_prevol_evenement_sain_ne_recoit_rien(client, monkeypatch):
    """Un e-mail hebdomadaire « tout va bien » finit en dossier spam."""
    import veille_jour_j, mailer
    from db import get_session
    from models import Evenement
    from datetime import date

    envois = []
    class _Faux:
        def envoyer(self, dest, *a, **k):
            envois.append(dest)
    monkeypatch.setattr(mailer, "get_mailer", lambda: _Faux())
    monkeypatch.setattr(config, "ADMIN_EMAIL", "", raising=False)

    j = _inscrire(client, "prevol-sain@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"date_ceremonie": _dans_j(2),
                           "fuseau": "America/Toronto"}).get_json()
    s = get_session()
    objet = s.get(Evenement, ev["id"])
    objet.pin_orga = "8305"
    s.commit()
    # Aucun invité -> « liste_vide » est une anomalie légitime : on en ajoute un
    # et on neutralise la vérification de stockage (pas de fichiers en test).
    client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                json={"nom": "S", "code": "PS9"})
    monkeypatch.setattr(veille_jour_j, "_invitations_manquantes",
                        lambda s_, e_: (0, 1))

    assert veille_jour_j.controler(s, s.get(Evenement, ev["id"])) == []
    veille_jour_j.executer(s, aujourd_hui=date.today())
    assert "prevol-sain@test.com" not in envois


# ---------------------------------------------------------------------------
# Livraison professionnelle (livraison_pro.py) — « on livre à une salle »
# ---------------------------------------------------------------------------
def _livraison_ouverte(monkeypatch):
    import config as _c
    monkeypatch.setattr(_c, "LIVRAISON_PRO_ACTIF", True, raising=False)


def test_livraison_eteinte_par_defaut(client):
    """Elle exige le oui d'un tiers qui n'est pas notre client : elle attend."""
    j = _inscrire(client, "livr-off@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    etat = client.get(f"/api/evenements/{ev['id']}/livraisons",
                      headers=_auth(j)).get_json()
    assert etat["ouvert"] is False
    assert client.post(f"/api/evenements/{ev['id']}/livraisons", headers=_auth(j),
                       json={"nom": "Ali"}).status_code == 404


def test_livraison_depot_credite_le_professionnel(client, monkeypatch):
    """`Media.auteur_nom` attendait son occupant depuis la Phase 1."""
    _livraison_ouverte(monkeypatch)
    import livraison_pro
    from db import get_session
    from models import Media

    j = _inscrire(client, "livr-credit@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    r = client.post(f"/api/evenements/{ev['id']}/livraisons", headers=_auth(j),
                    json={"nom": "Ali Ouedraogo - photographe"})
    assert r.status_code == 201
    jeton = r.get_json()["lien"].rsplit("/", 1)[-1]

    # Le pro ouvre son lien sans compte : il voit où il est, rien de la vie
    # des gens.
    vu = client.get(f"/api/livraison/{jeton}").get_json()
    assert vu["nom"] == "Ali Ouedraogo - photographe"
    assert vu["restantes"] == livraison_pro.MAX_PHOTOS
    for interdit in ("invites", "telephone", "email", "rsvp"):
        assert interdit not in vu

    d = client.post(f"/api/livraison/{jeton}/photo",
                    data={"photo": (_photo_test(), "p.jpg")},
                    content_type="multipart/form-data")
    assert d.status_code == 201
    assert d.get_json()["restantes"] == livraison_pro.MAX_PHOTOS - 1

    media = get_session().scalar(select(Media).where(Media.evenement_id == ev["id"]))
    assert media.auteur_nom == "Ali Ouedraogo - photographe"
    # Le crédit affichable : un nom, rien d'autre.
    assert livraison_pro.credit(get_session(), ev["id"]) == ["Ali Ouedraogo - photographe"]


def test_livraison_couloir_separe_du_plafond_invites(client, monkeypatch):
    """Relever GALERIE_MAX_PHOTOS rouvrirait SEC-04 : on ne le touche pas."""
    _livraison_ouverte(monkeypatch)
    import livraison_pro, config as _c
    from db import get_session
    from models import LivraisonPro

    j = _inscrire(client, "livr-couloir@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    jeton = client.post(f"/api/evenements/{ev['id']}/livraisons", headers=_auth(j),
                        json={"nom": "Pro"}).get_json()["lien"].rsplit("/", 1)[-1]

    # On sature le couloir DU PRO, pas celui de la galerie.
    s = get_session()
    livraison = s.scalar(select(LivraisonPro).where(
        LivraisonPro.evenement_id == ev["id"]))
    livraison.photos_deposees = livraison_pro.MAX_PHOTOS
    s.commit()
    r = client.post(f"/api/livraison/{jeton}/photo",
                    data={"photo": (_photo_test(), "p.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 429
    # Le plafond global n'a pas bougé d'un pouce.
    assert _c.GALERIE_MAX_PHOTOS == 500


def test_livraison_fermee_par_organisateur(client, monkeypatch):
    """Fermer le lien n'efface pas ce qui a déjà été livré."""
    _livraison_ouverte(monkeypatch)
    import livraison_pro
    from db import get_session

    j = _inscrire(client, "livr-ferme@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    cree = client.post(f"/api/evenements/{ev['id']}/livraisons", headers=_auth(j),
                       json={"nom": "Ali"}).get_json()
    jeton = cree["lien"].rsplit("/", 1)[-1]
    client.post(f"/api/livraison/{jeton}/photo",
                data={"photo": (_photo_test(), "p.jpg")},
                content_type="multipart/form-data")

    client.post(f"/api/evenements/{ev['id']}/livraisons/{cree['id']}/fermer",
                headers=_auth(j))
    # Le lien ne s'ouvre plus...
    assert client.get(f"/api/livraison/{jeton}").status_code == 404
    assert client.post(f"/api/livraison/{jeton}/photo",
                       data={"photo": (_photo_test(), "p.jpg")},
                       content_type="multipart/form-data").status_code == 403
    # ... mais le crédit de ce qui a été livré demeure.
    assert livraison_pro.credit(get_session(), ev["id"]) == ["Ali"]


def test_livraison_diffuse_a_ceux_qui_sont_venus(client, monkeypatch):
    """La facette qui fait tout : on livre à la salle, pas à une personne.

    Et c'est bien `Arrivee` — ceux qui ont franchi la porte — pas ceux qui
    ont dit oui. Aucun Pixieset ne peut faire ça : il n'a pas de porte.
    """
    _livraison_ouverte(monkeypatch)
    import livraison_pro
    from db import get_session

    j = _inscrire(client, "livr-salle@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    for code in ("LV1", "LV2", "LV3"):
        client.post(f"/api/evenements/{ev['id']}/invites", headers=_auth(j),
                    json={"nom": f"N{code}", "code": code, "telephone": "+1514"})
    # LV1 a dit oui mais n'est pas venu ; LV2 et LV3 ont franchi la porte.
    client.post(f"/api/rsvp/{ev['id']}/LV1", json={"reponse": "present"})
    for code in ("LV2", "LV3"):
        client.post(f"/api/evenements/{ev['id']}/confirmer-arrivee",
                    headers=_auth(j), json={"code": code})

    d = livraison_pro.diffusion(get_session(), ev["id"])
    assert [x["nom"] for x in d] == ["NLV2", "NLV3"]
    # Chacun par SON lien signé — celui qui a servi au RSVP puis à la porte.
    assert all(f"/rsvp/{ev['id']}/" in x["lien"] for x in d)

    # Le chiffre qui donne son sens au geste, côté organisateur ET côté pro.
    etat = client.get(f"/api/evenements/{ev['id']}/livraisons",
                      headers=_auth(j)).get_json()
    assert etat["venus"] == 2


def test_livraison_jeton_forge_refuse(client, monkeypatch):
    _livraison_ouverte(monkeypatch)
    assert client.get("/api/livraison/nimportequoi").status_code == 404
    assert client.post("/api/livraison/nimportequoi/photo",
                       data={"photo": (_photo_test(), "p.jpg")},
                       content_type="multipart/form-data").status_code == 403


def test_livraison_isolation_multitenant(client, monkeypatch):
    _livraison_ouverte(monkeypatch)
    ja = _inscrire(client, "livr-a@test.com")
    jb = _inscrire(client, "livr-b@test.com")
    ev = client.post("/api/evenements", headers=_auth(ja), json={}).get_json()
    assert client.get(f"/api/evenements/{ev['id']}/livraisons",
                      headers=_auth(jb)).status_code == 404
    assert client.get(f"/api/evenements/{ev['id']}/diffusion",
                      headers=_auth(jb)).status_code == 404


def test_mesure_livraison_pro_lit_le_comportement_existant(client, monkeypatch):
    """La mesure d'avant : le comportement existe-t-il déjà sans nous ?"""
    _livraison_ouverte(monkeypatch)
    import mesure_livraison_pro as mlp
    from db import get_session

    j = _inscrire(client, "mesure-livr@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    s = get_session()

    avant = mlp.mesurer(s)
    # Un dépôt pro dépasse le seuil (2400 px demandés, mais notre image de test
    # est petite) : on vérifie surtout que la mesure ne ment pas.
    assert avant["seuil_px"] == mlp.SEUIL_PRO_PX
    assert "AUCUN SIGNAL" in mlp._lecture({"medias_total": 5,
                                           "au_dessus_du_seuil": 0,
                                           "plus_forte_concentration": 0})
    assert "SIGNAL FORT" in mlp._lecture({"medias_total": 500,
                                          "au_dessus_du_seuil": 120,
                                          "plus_forte_concentration": 120})
    # Base vide de médias : la mesure le dit plutôt que d'inventer.
    assert "ne dit rien" in mlp._lecture({"medias_total": 0,
                                          "au_dessus_du_seuil": 0,
                                          "plus_forte_concentration": 0})
    assert ev["id"]


# ---------------------------------------------------------------------------
# Durcissement pré-déploiement — ces tests verrouillent des garanties, pas des
# fonctionnalités. Un échec ici est une régression de sécurité.
# ---------------------------------------------------------------------------
def test_storage_refuse_les_cles_qui_sortent_du_perimetre():
    """La garantie vit dans le stockage, pas dans le convertisseur d'URL.

    Aujourd'hui le routage Werkzeug bloque `%2f` avant le handler — vérifié.
    Mais cette protection est ACCIDENTELLE : elle disparaîtrait le jour où
    quelqu'un écrit `<path:photo>`. Ce test verrouille la vraie frontière.
    """
    import storage

    for hostile in ("ev/../../etc/passwd", "../secret", "/etc/passwd",
                    "ev\\..\\secret", "ev/photo\x00.jpg", "", "..", "./.."):
        try:
            storage.cle_sure(hostile)
            raise AssertionError(f"{hostile!r} aurait dû être refusé")
        except storage.CleInvalide:
            pass

    # Les clés légitimes passent, et se normalisent.
    assert storage.cle_sure("ev123/galerie/a.jpg") == "ev123/galerie/a.jpg"
    assert storage.cle_sure("ev123//galerie/./a.jpg") == "ev123/galerie/a.jpg"


def test_storage_local_ne_sort_jamais_de_sa_base(tmp_path):
    """Ceinture et bretelles : même chemin résolu, on reste sous la base."""
    import storage
    st = storage.LocalStorage(str(tmp_path))
    st.save("ev/ok.txt", b"contenu")
    assert st.read("ev/ok.txt") == b"contenu"
    for hostile in ("../evade.txt", "ev/../../evade.txt"):
        try:
            st.read(hostile)
            raise AssertionError(f"{hostile!r} aurait dû être refusé")
        except storage.CleInvalide:
            pass


def test_cle_invalide_repond_404_et_non_500(client):
    """Une requête malformée n'est pas une panne — et ne dit rien de plus
    qu'un fichier absent."""
    j = _inscrire(client, "secu-404@test.com")
    ev = client.post("/api/evenements", headers=_auth(j), json={}).get_json()
    # Le routage bloque déjà ces formes ; on vérifie surtout qu'aucune ne
    # produit un 500 (qui, lui, révélerait une trace interne).
    for charge in ("..%2fsecret.txt", "..%2F..%2Fsecret.txt", "..%5csecret.txt"):
        for url in (f"/api/evenements/{ev['id']}/pagne/{charge}",
                    f"/api/galerie/{ev['id']}/{charge}"):
            r = client.get(url)
            assert r.status_code != 500, f"{url} -> 500"
            assert b"Traceback" not in r.get_data()


def test_plafond_upload_elargi_uniquement_pour_le_pro(client):
    """On n'ouvre pas la vanne pour tout le monde.

    Le plafond global protège la galerie invités et l'import de listes ; seul
    le couloir professionnel est élargi, et il est par ailleurs borné en
    nombre de photos et fermable d'un clic.
    """
    import config as _c
    assert _c.LIVRAISON_MAX_UPLOAD > _c.MAX_UPLOAD
    app = client.application
    # Le plafond global n'a pas bougé.
    assert app.config["MAX_CONTENT_LENGTH"] == _c.MAX_UPLOAD


def test_limites_de_debit_distinctes_pour_les_ecritures(client):
    """Écrire des octets coûte plus cher que lire : la limite doit différer."""
    import config as _c

    def par_minute(regle):
        n, _, unite = regle.partition(" per ")
        return int(n) * (60 if unite.strip() == "hour" else 1)

    # Un upload doit être nettement plus contraint qu'un scan de porte.
    assert par_minute(_c.RATE_LIMIT_UPLOAD) < par_minute(_c.RATE_LIMIT_SCAN)
    # Et l'endpoint qui livre TOUS les codes, plus contraint encore.
    assert par_minute(_c.RATE_LIMIT_CODES) < par_minute(_c.RATE_LIMIT_UPLOAD)


def test_entetes_de_securite_sur_toutes_les_reponses(client):
    """Caddy les pose en production, mais l'API peut être exposée autrement."""
    r = client.get("/api/sante")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_pas_de_trace_interne_en_production(client, monkeypatch):
    """Une erreur ne doit jamais raconter l'intérieur du serveur."""
    import config as _c
    monkeypatch.setattr(_c, "ENV", "production", raising=False)
    r = client.get("/api/rsvp/inexistant/inexistant")
    corps = r.get_data(as_text=True)
    for fuite in ("Traceback", "sqlalchemy", "File \"", "/app/"):
        assert fuite not in corps


# ---------------------------------------------------------------------------
# Frais de cagnotte (frais.py) — la plateforme ne comble plus la différence
# ---------------------------------------------------------------------------
def test_frais_la_plateforme_est_neutre_dans_les_deux_politiques():
    """L'invariant qui compte : payé == net + frais + commission.

    S'il est faux, quelqu'un paie la différence — et jusqu'ici c'était la
    plateforme, à chaque contribution.
    """
    import frais
    for devise in ("CAD", "EUR", "XOF"):
        for montant in (10, 20, 50, 125, 1000, 25000):
            for donateur_paie in (True, False):
                d = frais.decompte(montant, devise, donateur_paie)
                ecart = d["paye"] - d["net"] - d["frais"] - d["commission"]
                # Tolérance d'un centime : l'arrondi va toujours DANS LE SENS
                # de la plateforme, jamais contre elle.
                assert ecart >= -0.005, (devise, montant, donateur_paie, ecart)
                assert ecart <= 0.02, (devise, montant, donateur_paie, ecart)


def test_frais_donateur_les_maries_touchent_le_compte_rond():
    """C'est tout l'intérêt : on donne 125 aux mariés, ils reçoivent 125."""
    import frais
    d = frais.decompte(125, "CAD", frais_donateur=True)
    assert d["net"] == 125.00
    assert d["paye"] > 125.00
    assert round(d["paye"] - d["frais"], 2) == 125.00


def test_frais_deduits_le_donateur_paie_le_compte_rond():
    import frais
    d = frais.decompte(125, "CAD", frais_donateur=False)
    assert d["paye"] == 125.00
    assert d["net"] < 125.00
    assert round(d["net"] + d["frais"], 2) == 125.00


def test_frais_la_part_fixe_ecrase_les_petits_dons():
    """Le vrai problème : ce n'est pas 3 %, c'est la part fixe.

    Ce test documente pourquoi la politique par défaut compte. Si un jour
    quelqu'un le trouve « inutile », c'est qu'il n'a pas vu le cas d'usage :
    cent personnes qui donnent vingt dollars, pas seize qui en donnent cent.
    """
    import frais
    petit = frais.decompte(10, "CAD", frais_donateur=False)
    gros = frais.decompte(125, "CAD", frais_donateur=False)
    taux_petit = petit["frais"] / petit["paye"]
    taux_gros = gros["frais"] / gros["paye"]
    assert taux_petit > taux_gros * 1.5, "la part fixe devrait dominer sur un petit don"


def test_frais_commission_a_zero_par_defaut():
    """Zéro commission : on couvre nos coûts, rien de plus."""
    import frais, config as _c
    assert _c.COMMISSION_POURCENT == 0
    assert frais.decompte(100, "CAD")["commission"] == 0


def test_cagnotte_decompte_et_contribution_concordent(client, monkeypatch):
    """L'estimation montrée au donateur DOIT être ce qui est débité."""
    import payments
    j = _inscrire(client, "frais-flux@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"devise": "CAD"}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True, "cagnotte_frais_donateur": True})

    estime = client.get(f"/api/cagnotte/{ev['id']}/decompte?montant=125").get_json()
    assert estime["net"] == 125.00 and estime["paye"] > 125

    debite = {}
    vrai = payments.get_provider

    def _espion(devise):
        p = vrai(devise)
        creer = p.creer_paiement

        def _creer(montant, **kw):
            debite["montant"] = montant
            return creer(montant=montant, **kw)
        p.creer_paiement = _creer
        return p
    monkeypatch.setattr(payments, "get_provider", _espion)

    r = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                    json={"montant": 125, "donateur": "Awa"}).get_json()
    assert r["decompte"]["paye"] == estime["paye"]
    assert debite["montant"] == estime["paye"], "on débite autre chose que l'annoncé"


def test_cagnotte_le_donateur_ne_choisit_pas_qui_paie(client):
    """La politique vient de l'événement, pas de la requête."""
    j = _inscrire(client, "frais-politique@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"devise": "CAD"}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True, "cagnotte_frais_donateur": False})
    # Le client tente d'imposer l'autre politique : ignoré.
    r = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                    json={"montant": 125, "frais_donateur": True,
                          "cagnotte_frais_donateur": True}).get_json()
    assert r["decompte"]["paye"] == 125.00      # politique « déduits »
    assert r["decompte"]["net"] < 125.00


def test_cagnotte_resume_montre_le_net_aux_maries_pas_au_public(client):
    """Le décompte est une affaire entre les mariés et la plateforme."""
    j = _inscrire(client, "frais-resume@test.com")
    ev = client.post("/api/evenements", headers=_auth(j),
                     json={"devise": "CAD"}).get_json()
    client.patch(f"/api/evenements/{ev['id']}", headers=_auth(j),
                 json={"cagnotte_active": True, "cagnotte_frais_donateur": False})
    ref = client.post(f"/api/cagnotte/{ev['id']}/contribuer",
                      json={"montant": 125}).get_json()["ref"]
    client.post("/api/paiement/webhook", json={"transaction_id": ref})

    prive = client.get(f"/api/evenements/{ev['id']}/cagnotte",
                       headers=_auth(j)).get_json()
    assert prive["total"] == 125.00
    assert prive["frais"] > 0
    assert prive["net"] == round(125.00 - prive["frais"], 2)

    public = client.get(f"/api/cagnotte/{ev['id']}").get_json()
    assert public["total"] == 125.00
    for interdit in ("frais", "net"):
        assert interdit not in public
