"""
« Celui qui revient samedi prochain » (idée du 2026-07-31, angle Effet viral).

Le défaut arithmétique qu'on répare
------------------------------------
Le vivier n'avait qu'un moteur viral : « À ton tour » (2026-07-23), la
bénédiction des mariés à un proche. Il est beau, et il a un défaut qu'il fallait
oser nommer : **son porteur ne tire qu'une fois par décennie.** Un invité
organise un mariage tous les dix ans ; une boucle dont chaque maillon s'active
une fois par génération ne compose pas, elle s'éteint.

Or dans la même salle, trois à six personnes seront dans **une autre salle
samedi prochain** : le photographe, le DJ, le traiteur, la décoratrice. Des
professionnels de notre cas d'usage exact, qui rencontrent les futurs mariés
trois à six mois avant la noce — précisément quand Convivio se décide ou pas.
Le produit n'avait aucune surface pour eux ; le photographe y était un intrus.

La seule facette qui compte
----------------------------
Un lien d'upload à jeton, tout le monde en a un. Monté comme « Convivio héberge
aussi vos photos », on devient **un mauvais Pixieset** sur un marché encombré de
produits meilleurs, faits par des gens dont c'est le seul métier.

Le diamant tient à une facette, une seule : **on ne livre pas à une personne,
on livre à une salle.** Les invités qui ont franchi la porte, chacun par son
propre lien signé, en six langues. Cette chose n'existe que parce qu'on tient la
porte — et personne ne peut la copier sans en tenir une.

Et le moteur suit : on ne demande pas au professionnel de nous recommander, **on
le rend beau devant cent quarante-deux personnes**, et il revient de lui-même.

Correction apportée à l'idée d'origine
---------------------------------------
L'idée supposait qu'on puisse prévenir les invités par e-mail. **`Invite` n'a
pas d'adresse e-mail** — seulement un téléphone : les invitations partent
aujourd'hui par WhatsApp, à la main, depuis le tableau de l'organisateur.

On ne collecte donc pas des e-mails pour l'occasion (ce serait une nouvelle
donnée personnelle sur des centaines de personnes, pour un confort d'envoi).
`diffusion()` produit exactement ce que produit déjà l'envoi groupé des
invitations : la liste des invités venus, avec leur lien signé et un message
prêt à partir. Le geste reste celui que l'organisateur connaît.

Trois vérités désagréables, écrites plutôt que découvertes
------------------------------------------------------------
1. **C'est la première idée du vivier qui a un vrai coût marginal.** Toutes les
   autres étaient gratuites. D'où `COTE_MAX_PX` et `MAX_PHOTOS` ci-dessous :
   on ne stocke pas des fichiers bruts de 12 Mo, on stocke une version bornée,
   assez bonne pour un livre photo et dont le coût est calculable à l'avance.
2. **On introduit un tiers dans le triangle de confiance.** Le prestataire n'est
   ni responsable de traitement (c'est l'organisateur) ni notre sous-traitant.
   Sa position est écrite dans `docs/POSITION_PRESTATAIRE.md` — et
   `disponible()` reste faux tant que ce document n'est pas validé.
3. **Le professionnel peut nous voir en concurrent.** Certains vendent leurs
   propres tirages ; notre livre photo mord alors sur leur gagne-pain. À dire
   dès le premier appel, sinon c'est lui qui le découvrira, et mal. C'est aussi
   pourquoi la jonction avec E5 (impression) est **explicitement bloquée** ici :
   imprimer l'image d'un photographe exige une licence écrite, pas une case.

Discipline de registre B
-------------------------
**Le crédit est un remerciement, pas un encart publicitaire.** Une ligne sobre,
le nom, rien d'autre. Pas de logo, pas de bouton « Réserver », pas de note sur
cinq étoiles. Le jour où l'écran porte ça, on a transformé le souvenir d'une
famille en support publicitaire — et fait un moins bon produit.
"""

from datetime import datetime, timezone

from itsdangerous import URLSafeSerializer, BadSignature
from sqlalchemy import select

import config
from models import Arrivee, Invite, LivraisonPro


# --- Bornes du chemin professionnel ---------------------------------------
# Volontairement SÉPARÉES de GALERIE_MAX_PHOTOS / MAX_UPLOAD : relever le
# plafond global rouvrirait SEC-04 pour tous les endpoints publics. Un dépôt
# pro a son propre couloir, borné, et compté sur sa propre ligne.
MAX_PHOTOS = int(config.__dict__.get("LIVRAISON_MAX_PHOTOS", 0) or 300)

# Le compromis de coût, assumé : 2400 px suffit largement pour un livre photo
# 21×21 (E5) et pèse ~4× moins qu'un fichier brut d'appareil. On ne stocke pas
# des originaux — ce n'est pas un service d'archivage, et l'egress R2 se paie.
COTE_MAX_PX = 2400
QUALITE_JPEG = 88

# Pas d'expiration sur le lien : un photographe livre parfois six semaines
# après la noce. La révocation est explicite (l'organisateur reprend le lien),
# pas subie. D'où URLSafeSerializer, signé et non horodaté.
_serializer = URLSafeSerializer(config.SECRET_KEY, salt="livraison-pro")


def disponible():
    """La fonction est-elle ouverte ? Faux tant que les verrous tiennent.

    Deux conditions, toutes deux hors du code :
      - le flag, qui attend le verdict BIZ-01 ET un signal venu des
        professionnels eux-mêmes (cette idée exige le oui d'un tiers qui n'est
        pas notre client — aucune autre du vivier n'a cette particularité) ;
      - la galerie active, sans laquelle il n'y a nulle part où déposer.
    """
    return bool(getattr(config, "LIVRAISON_PRO_ACTIF", False))


def creer(session, evenement_id, nom):
    livraison = LivraisonPro(evenement_id=evenement_id,
                             nom=str(nom or "").strip()[:120])
    session.add(livraison)
    session.commit()
    return livraison


def lien(livraison):
    jeton = _serializer.dumps({"l": livraison.id,
                               "v": int(livraison.jeton_version or 0)})
    return f"{config.PUBLIC_BASE_URL}/livraison/{jeton}"


def lire(session, jeton):
    """Retourne (livraison, erreur). Messages destinés au professionnel."""
    try:
        data = _serializer.loads(str(jeton or ""))
    except (BadSignature, TypeError):
        return None, "Ce lien de livraison n'est pas valide."

    livraison = session.get(LivraisonPro, data.get("l"))
    if not livraison:
        return None, "Ce lien de livraison n'existe plus."
    if livraison.revoquee_le is not None:
        return None, "Ce lien a été fermé par l'organisateur."
    if int(data.get("v", 0)) != int(livraison.jeton_version or 0):
        return None, "Ce lien n'est plus valide. Demandez-en un nouveau."
    return livraison, None


def place_restante(livraison):
    return max(0, MAX_PHOTOS - int(livraison.photos_deposees or 0))


def enregistrer_depot(session, livraison, nb=1):
    """Incrémente le compteur. Retourne False si le couloir est plein."""
    if place_restante(livraison) < nb:
        return False
    if livraison.premier_depot_le is None:
        livraison.premier_depot_le = datetime.now(timezone.utc)
    livraison.photos_deposees = int(livraison.photos_deposees or 0) + nb
    session.commit()
    return True


def reprendre(session, livraison):
    """L'organisateur ferme le lien. Les photos déjà déposées restent.

    On ne supprime pas la ligne : le crédit porté par les médias déjà déposés
    doit rester intelligible, et l'attribution virale aussi.
    """
    livraison.jeton_version = int(livraison.jeton_version or 0) + 1
    livraison.revoquee_le = datetime.now(timezone.utc)
    session.commit()


def lister(session, evenement_id):
    livraisons = session.scalars(
        select(LivraisonPro).where(LivraisonPro.evenement_id == evenement_id)
        .order_by(LivraisonPro.cree_le)).all()
    return [{
        "id": l.id,
        "nom": l.nom,
        "lien": lien(l) if l.revoquee_le is None else "",
        "photos": int(l.photos_deposees or 0),
        "plafond": MAX_PHOTOS,
        "fermee": l.revoquee_le is not None,
        "a_livre": l.premier_depot_le is not None,
        "cree_le": l.cree_le.isoformat() if l.cree_le else None,
    } for l in livraisons]


def diffusion(session, evenement_id):
    """« Livrer à une salle » : les invités VENUS, avec leur lien signé.

    Pas d'envoi automatique — `Invite` n'a pas d'e-mail, et on ne va pas en
    collecter des centaines pour un confort d'expédition. On produit ce que
    l'organisateur sait déjà faire : une liste prête à partir sur WhatsApp,
    exactement comme pour les invitations.

    **Ceux qui sont venus, pas ceux qui ont dit oui.** C'est la colonne
    `Arrivee` — la seule chose au monde qu'un Pixieset ne peut pas avoir,
    parce qu'il ne tient pas la porte.
    """
    venus = set(session.scalars(
        select(Arrivee.invite_id).where(Arrivee.evenement_id == evenement_id)).all())
    if not venus:
        return []

    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == evenement_id)
        .order_by(Invite.nom, Invite.prenom)).all()
    return [{
        "nom": f"{i.prenom} {i.nom}".strip(),
        "telephone": i.telephone or "",
        # Le pass vivant bascule tout seul en phase « après » : le même lien
        # qui a servi à répondre, puis à entrer, ouvre maintenant les photos.
        # Aucune URL nouvelle à apprendre, aucune page à construire.
        "lien": f"{config.PUBLIC_BASE_URL}/rsvp/{evenement_id}/{i.code}",
    } for i in invs if i.id in venus]


def credit(session, evenement_id):
    """Les noms à afficher au bas de la galerie. Sobre, sans rien d'autre.

    Retourne la liste des professionnels ayant réellement déposé. Un
    remerciement, pas un encart : le rendu ne doit jamais porter de logo, de
    lien de réservation ni de note.
    """
    livraisons = session.scalars(
        select(LivraisonPro).where(
            LivraisonPro.evenement_id == evenement_id,
            LivraisonPro.premier_depot_le.isnot(None))).all()
    return [l.nom for l in livraisons if (l.nom or "").strip()]
