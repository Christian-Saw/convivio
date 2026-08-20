"""
Le trousseau — « le portier passe la porte, lui aussi » (2026-07-29, volet b).

La symétrie, qui EST l'idée
----------------------------
Tout le produit repose sur une primitive : un QR signé qui atteste *cette
personne est attendue ici, sur cet événement, et nulle part ailleurs*. On ne
l'a jamais utilisée que vers l'extérieur, sur les invités.

Retournée vers l'intérieur, la même primitive dit : *ce téléphone est attendu
à cette porte, sur cet événement, et nulle part ailleurs.* Aucun concept
nouveau à apprendre, aucune dépendance de plus, le même geste (l'un scanne
l'écran de l'autre), la même crypto.

Le geste
--------
1. L'organisateur ouvre *Confier la porte* et nomme une clé (« Ali — entrée
   principale »). Un QR s'affiche sur SON écran.
2. L'agent, debout en face de lui, le scanne avec son téléphone. Le scanner
   s'ouvre, déjà nommé.
3. **La clé se lie à cet appareil au premier scan.** Une capture d'écran
   renvoyée plus tard dans un groupe WhatsApp n'ouvre rien.
4. L'organisateur garde un trousseau : qui tient quelle clé, laquelle scanne
   en ce moment, et un bouton *Reprendre la clé*.
5. Toutes les clés s'éteignent d'elles-mêmes à la fin de l'événement.

Le garde-fou non négociable
----------------------------
**Une clé qui tombe ne doit jamais fermer la porte.** Téléphone à plat, clé
perdue, réseau de la salle absent → l'organisateur doit pouvoir re-tendre une
clé en dix secondes depuis son propre téléphone. C'est pourquoi :
  - le PIN historique continue de fonctionner (`scan_ouvrir` est intact) ;
  - créer une clé ne coûte qu'un appel et n'exige aucune configuration ;
  - le geste du scan à la porte ne bouge pas d'un millimètre.

Un dispositif de sécurité qui bloque une noce est pire que le risque qu'il
prévient. Le critère de succès n'est pas « aucun scan non autorisé » — c'est
**« zéro invité bloqué, et aucun code qui traîne dans un groupe WhatsApp »**.

Ce que ce module N'EST PAS
---------------------------
L7 de la roadmap (comptes, rôles, équipe d'agence sur plusieurs événements)
reste en horizon 3, intouché. Le trousseau en est le précurseur pauvre, à
l'échelle d'UN SEUL événement, sans système de comptes : il rend L7 plus
facile plus tard au lieu de le préempter. Monté en « rôles et permissions »,
ce serait de la plomberie d'entreprise à la mauvaise échelle.
"""

import hashlib
from datetime import datetime, timezone

from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import select

import config
import security as sec
from models import ClePorte


# Sel distinct : une clé de porte n'est ni un jeton de compte, ni un jeton
# scanner classique. Les confondre serait rendre l'un échangeable contre
# l'autre.
_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="cle-porte")

# Le QR tendu de la main à la main est à usage court : il sert dans les
# secondes qui suivent, en face à face. Cinq minutes est déjà généreux.
TTL_INVITATION = 300


def empreinte_appareil(brut):
    """Hache l'identifiant d'appareil envoyé par le navigateur.

    On ne stocke jamais la valeur brute : un identifiant de navigateur est un
    quasi-identifiant, et le hacher suffit largement à notre usage (comparer
    « est-ce le même téléphone ? »).
    """
    valeur = str(brut or "").strip()
    if not valeur:
        return ""
    return hashlib.sha256(valeur.encode("utf-8")).hexdigest()[:64]


def creer(session, evenement_id, nom):
    cle = ClePorte(evenement_id=evenement_id, nom=str(nom or "").strip()[:80])
    session.add(cle)
    session.commit()
    return cle


def invitation(cle, date_ceremonie="", fuseau=""):
    """La charge du QR que l'organisateur affiche sur son écran.

    Elle ne contient qu'un identifiant de clé et sa version : rien de secret
    au sens fort, et rien qui vaille quoi que ce soit passé cinq minutes ou
    une fois la clé liée à un appareil.
    """
    charge = {"ev": cle.evenement_id, "cle": cle.id, "v": int(cle.cle_version or 0)}
    fin = sec._echeance_evenement(date_ceremonie, fuseau)
    if fin is not None:
        charge["fin"] = int(fin)
    return _serializer.dumps(charge)


def _lire_invitation(jeton):
    try:
        return _serializer.loads(jeton, max_age=TTL_INVITATION)
    except (BadSignature, SignatureExpired):
        return None


def reclamer(session, jeton, empreinte_brute):
    """L'agent scanne le QR : la clé se lie à SON téléphone. Retourne (cle, erreur).

    Premier scan → la clé adopte cet appareil.
    Scan suivant depuis le même appareil → accepté (il a rechargé sa page).
    Scan depuis un AUTRE appareil → refusé : c'est exactement le cas de la
    capture d'écran transférée.
    """
    data = _lire_invitation(jeton)
    if not data:
        return None, "Cette clé n'est plus valide. Demandez-en une nouvelle."

    cle = session.get(ClePorte, data.get("cle"))
    if not cle or cle.evenement_id != data.get("ev"):
        return None, "Clé introuvable."
    if cle.revoquee_le is not None:
        return None, "Cette clé a été reprise."
    if int(data.get("v", 0)) != int(cle.cle_version or 0):
        return None, "Cette clé n'est plus valide. Demandez-en une nouvelle."

    empreinte = empreinte_appareil(empreinte_brute)
    if not empreinte:
        return None, "Appareil non identifié."
    if cle.empreinte and cle.empreinte != empreinte:
        return None, "Cette clé est déjà utilisée sur un autre téléphone."

    if not cle.empreinte:
        cle.empreinte = empreinte
    cle.derniere_vue_le = datetime.now(timezone.utc)
    session.commit()
    return cle, None


def jeton_scanner(cle, date_ceremonie="", fuseau=""):
    """Le jeton de travail de l'agent, une fois sa clé reconnue.

    On réutilise TEL QUEL le jeton scanner existant (avec sa double borne :
    durée d'émission et fenêtre de l'événement) en lui ajoutant l'identité de
    la clé. Aucune mécanique nouvelle à maintenir.
    """
    return sec.generer_jeton_scanner(cle.evenement_id, date_ceremonie,
                                     cle_id=cle.id, cle_version=cle.cle_version,
                                     fuseau=fuseau)


def valider_porteur(session, cle_id, cle_version):
    """La clé d'un jeton scanner est-elle toujours valable ? Retourne la clé ou None.

    Appelée à CHAQUE requête du scanner : c'est ce qui rend la révocation
    immédiate en ligne (patron `jeton_version` de SEC-01, à l'échelle d'une
    clé). En hors-ligne, la révocation ne prend effet qu'à la reconnexion —
    limite inhérente, assumée, écrite.
    """
    if not cle_id:
        return None
    cle = session.get(ClePorte, cle_id)
    if not cle or cle.revoquee_le is not None:
        return None
    if int(cle_version or 0) != int(cle.cle_version or 0):
        return None
    return cle


def reprendre(session, cle):
    """« Reprendre la clé » — silencieux, personnel, et sans scène.

    On ne supprime pas la ligne : les arrivées déjà pointées gardent la trace
    de qui a ouvert la porte. On incrémente la version (le jeton en circulation
    meurt) et on horodate la reprise.
    """
    cle.cle_version = int(cle.cle_version or 0) + 1
    cle.revoquee_le = datetime.now(timezone.utc)
    session.commit()


def lister(session, evenement_id):
    cles = session.scalars(
        select(ClePorte).where(ClePorte.evenement_id == evenement_id)
        .order_by(ClePorte.cree_le)).all()
    return [c.to_dict() for c in cles]
