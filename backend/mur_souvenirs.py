"""
Mur de Souvenirs — Phase 1 : dédoublonnage de la galerie (ADR-003).

Actif seulement si config.MUR_SOUVENIRS_ACTIF (feature flag, défaut éteint).

Principe : chaque photo déposée reçoit un dHash 64 bits. Si elle est à une
distance de Hamming ≤ PHASH_SEUIL_HAMMING d'une photo existante du même
événement, elle rejoint son « groupe de rafale » ; seule la plus nette du
groupe est montrée en tête de galerie. Aucune photo n'est supprimée.

Backfill des photos déposées avant l'activation du flag :
    python -m mur_souvenirs          # crée les lignes `medias` manquantes
"""

import io
import logging
from datetime import datetime, timezone

from sqlalchemy import select

import config
import perception
import storage
from models import Evenement, Media

log = logging.getLogger("mur_souvenirs")


def enregistrer_media(s, evenement_id, nom_fichier, img, auteur_nom=""):
    """Crée la ligne `media` d'une photo et l'affecte à un groupe de rafale.

    `img` : image PIL déjà décodée/ré-encodée par l'upload (garde-fous existants).
    Retourne le Media créé. Ne commit pas (l'appelant décide).
    """
    dh = perception.dhash_image(img)
    nettete = perception.score_nettete(img)
    media = Media(
        evenement_id=evenement_id, nom_fichier=nom_fichier,
        auteur_nom=(auteur_nom or "")[:120], dhash=dh,
        nettete=nettete, largeur=img.size[0], hauteur=img.size[1],
    )

    # Cherche une photo proche dans le même événement (rafale/doublon).
    existants = s.scalars(select(Media).where(
        Media.evenement_id == evenement_id, Media.statut == "publie")).all()
    proche = next((m for m in existants
                   if perception.distance_hamming(dh, m.dhash) <= config.PHASH_SEUIL_HAMMING),
                  None)
    if proche:
        groupe = proche.groupe_rafale or proche.id
        if not proche.groupe_rafale:
            proche.groupe_rafale = groupe
        media.groupe_rafale = groupe
        # La plus nette du groupe porte le drapeau `meilleure`.
        tete = next((m for m in existants
                     if m.groupe_rafale == groupe and m.meilleure), proche)
        if float(nettete) > float(tete.nettete or 0):
            tete.meilleure = False
            media.meilleure = True
        else:
            media.meilleure = False
    s.add(media)
    return media


def carte_engagement(s, evenement_id):
    """{media_id: engagement pondéré} — un commentaire « vaut » deux likes."""
    from models import Interaction
    carte = {}
    for i in s.scalars(select(Interaction).where(
            Interaction.evenement_id == evenement_id)).all():
        carte[i.media_id] = carte.get(i.media_id, 0) + (2 if i.type == "commentaire" else 1)
    return carte


def ordonner_heritage(medias, engagement):
    """Tri « Héritage » (Phase 3) : engagement et qualité, normalisés.

    score = w * engagement_norm + (1-w) * netteté_norm,
    w = config.HERITAGE_POIDS_ENGAGEMENT (0.5 par défaut).
    """
    if not medias:
        return []
    max_e = max((engagement.get(m.id, 0) for m in medias), default=0) or 1
    max_q = max((float(m.nettete or 0) for m in medias), default=0) or 1
    w = config.HERITAGE_POIDS_ENGAGEMENT
    return sorted(
        medias,
        key=lambda m: (w * engagement.get(m.id, 0) / max_e
                       + (1 - w) * float(m.nettete or 0) / max_q),
        reverse=True)


def noms_visibles(s, evenement_id, heritage=False):
    """Noms de fichiers à montrer : têtes de groupe + photos sans groupe.

    `heritage=True` (événement passé) : tri par score engagement + qualité —
    la grille « capsule souvenir ». Sinon : chronologique inversé (fil live).
    Retourne None si aucun média n'est indexé (l'appelant retombe alors sur
    le listage fichiers historique — sécurité tant que le backfill n'a pas
    tourné).
    """
    medias = s.scalars(select(Media).where(
        Media.evenement_id == evenement_id)
        .order_by(Media.cree_le.desc())).all()
    if not medias:
        return None  # rien d'indexé : repli fichiers (pré-backfill) chez l'appelant
    # Des lignes existent : l'index fait foi — les rejetées (flou/NSFW) restent
    # masquées même si le fichier est stocké. Pas de repli fichiers ici.
    visibles = [m for m in medias
                if m.statut == "publie" and (m.meilleure or not m.groupe_rafale)]
    if heritage:
        visibles = ordonner_heritage(visibles, carte_engagement(s, evenement_id))
    return [m.nom_fichier for m in visibles]


def retirer_media(s, evenement_id, nom_fichier):
    """Supprime la ligne `media` d'une photo et promeut la suivante du groupe.

    Ses interactions partent avec elle (suppression explicite : les cascades
    FK ne sont pas garanties sur SQLite).
    """
    from models import Interaction
    media = s.scalar(select(Media).where(
        Media.evenement_id == evenement_id, Media.nom_fichier == nom_fichier))
    if not media:
        return
    groupe, etait_meilleure = media.groupe_rafale, media.meilleure
    s.query(Interaction).filter(Interaction.media_id == media.id).delete()
    s.delete(media)
    if groupe and etait_meilleure:
        s.flush()
        restants = s.scalars(select(Media).where(
            Media.evenement_id == evenement_id,
            Media.groupe_rafale == groupe, Media.statut == "publie")).all()
        if restants:
            max(restants, key=lambda m: float(m.nettete or 0)).meilleure = True


def backfill(s, evenement_id=None):
    """Indexe les photos déjà stockées qui n'ont pas encore de ligne `media`.

    Idempotent : les fichiers déjà indexés sont ignorés. Retourne un bilan.
    """
    from PIL import Image
    bilan = {"indexees": 0, "ignorees": 0, "illisibles": 0}
    evenements = ([s.get(Evenement, evenement_id)] if evenement_id
                  else s.scalars(select(Evenement)).all())
    st = storage.get_storage()
    for ev in evenements:
        if not ev:
            continue
        connus = {m.nom_fichier for m in s.scalars(
            select(Media).where(Media.evenement_id == ev.id)).all()}
        cles = st.lister_prefix(f"{ev.id}/galerie/")
        for cle in sorted(cles):
            nom = cle.rsplit("/", 1)[-1]
            if not nom.lower().endswith(".jpg") or nom in connus:
                bilan["ignorees"] += 1
                continue
            data = st.read(cle)
            if not data:
                bilan["illisibles"] += 1
                continue
            try:
                img = Image.open(io.BytesIO(data)).convert("RGB")
            except Exception:
                bilan["illisibles"] += 1
                continue
            media = enregistrer_media(s, ev.id, nom, img)
            # Conserve un ordre chronologique plausible (ordre des noms).
            media.cree_le = media.cree_le or datetime.now(timezone.utc)
            s.commit()
            bilan["indexees"] += 1
    return bilan


def main():
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s")
    from db import SessionLocal
    s = SessionLocal()
    try:
        bilan = backfill(s)
        log.info("Backfill medias : %s", bilan)
    finally:
        SessionLocal.remove()


if __name__ == "__main__":
    main()
