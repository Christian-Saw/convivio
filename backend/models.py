"""
Modeles de donnees multi-tenant.

Hierarchie d'isolation :
    Compte  1---*  Evenement  1---*  Invite
                              1---*  Arrivee
                              1---*  Paiement

Toute donnee metier est rattachee a un evenement, lui-meme rattache
a un compte. Aucune requete ne doit lire de donnees sans filtrer par
le compte authentifie (voir security.tenant_required).
"""

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    String, Integer, Text, DateTime, ForeignKey, UniqueConstraint, Numeric, Index, Boolean,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _charger_json(valeur, defaut):
    """Parse une colonne JSON stockée en texte, en tolérant les valeurs vides/corrompues."""
    try:
        return json.loads(valeur) if valeur else defaut
    except (ValueError, TypeError):
        return defaut


class Compte(Base):
    __tablename__ = "comptes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nom: Mapped[str] = mapped_column(String(255), default="")
    type: Mapped[str] = mapped_column(String(20), default="particulier")  # particulier|agence
    # Abonnement « Agence » (événements illimités, au niveau du compte)
    abonnement_actif: Mapped[bool] = mapped_column(Boolean, default=False)
    stripe_customer_id: Mapped[str] = mapped_column(String(64), default="")
    stripe_subscription_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    # Révocation des jetons (SEC-01) : incrémenter ce compteur invalide
    # immédiatement tous les jetons émis avant (déconnexion globale,
    # réinitialisation de mot de passe, jeton volé...).
    jeton_version: Mapped[int] = mapped_column(Integer, default=0)
    # « À ton tour » : le cadeau reçu d'un couple, en attente d'être posé sur
    # le premier événement de ce compte. Vidé une fois consommé. Voir dons.py.
    don_recu_id: Mapped[str] = mapped_column(String(32), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    evenements: Mapped[list["Evenement"]] = relationship(
        back_populates="compte", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {"id": self.id, "email": self.email, "nom": self.nom, "type": self.type,
                "abonnement_actif": bool(self.abonnement_actif)}


class Evenement(Base):
    __tablename__ = "evenements"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    compte_id: Mapped[str] = mapped_column(
        ForeignKey("comptes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(30), default="mariage")  # type d'événement
    titre: Mapped[str] = mapped_column(String(160), default="")        # identité générique
    sous_titre: Mapped[str] = mapped_column(String(200), default="")
    nom_marie: Mapped[str] = mapped_column(String(120), default="")    # spécifique mariage
    nom_mariee: Mapped[str] = mapped_column(String(120), default="")
    date_ceremonie: Mapped[str] = mapped_column(String(20), default="")
    heure_ceremonie: Mapped[str] = mapped_column(String(10), default="")
    lieu_ceremonie: Mapped[str] = mapped_column(String(255), default="")
    heure_reception: Mapped[str] = mapped_column(String(10), default="")
    lieu_reception: Mapped[str] = mapped_column(String(255), default="")
    theme_id: Mapped[str] = mapped_column(String(50), default="classique")
    police: Mapped[str] = mapped_column(String(20), default="serif")  # serif | sans
    langue: Mapped[str] = mapped_column(String(5), default="fr")  # langue carte + e-mails
    # Fuseau IANA de l'événement (« Africa/Ouagadougou », « America/Toronto »),
    # rempli à la création depuis le navigateur. Vide = fuseau inconnu, on
    # retombe sur des marges larges. Voir fuseaux.py — pré-requis de la veille
    # jour J, du pass vivant et de l'extinction des jetons de porte.
    fuseau: Mapped[str] = mapped_column(String(64), default="")
    couleur_primaire: Mapped[str] = mapped_column(String(9), default="")   # accent, ex #C9A96E
    couleur_secondaire: Mapped[str] = mapped_column(String(9), default="") # fond, ex #23190F
    # Textes personnalisables par l'organisateur (vides = textes par défaut)
    texte_intro: Mapped[str] = mapped_column(String(200), default="")      # phrase d'invitation
    texte_familles: Mapped[str] = mapped_column(String(200), default="")   # ligne des familles
    message_verso: Mapped[str] = mapped_column(Text, default="")           # message au verso
    # Recadrage de la photo : position verticale (0-100 %) et zoom (1.0-2.5)
    photo_offset: Mapped[float] = mapped_column(Numeric(5, 1), default=0)
    photo_zoom: Mapped[float] = mapped_column(Numeric(4, 2), default=1)
    # Cle HMAC UNIQUE par evenement : garantit qu'un QR d'un evenement
    # ne peut jamais etre valide sur un autre.
    cle_hmac: Mapped[str] = mapped_column(String(64), nullable=False)
    pin_orga: Mapped[str] = mapped_column(String(10), default="0000")
    plan: Mapped[str] = mapped_column(String(20), default="gratuit")
    devise: Mapped[str] = mapped_column(String(10), default="CAD")  # devise des paiements
    # Questions RSVP personnalisées : JSON [{id, label, type:"texte"|"choix", options:[]}]
    questions_rsvp: Mapped[str] = mapped_column(Text, default="[]")
    # Galerie photo live : interrupteur organisateur (N5 / SEC-04 / LEG-02).
    # True par défaut : comportement historique conservé.
    galerie_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Cagnotte (contributions financières des invités)
    cagnotte_active: Mapped[bool] = mapped_column(Boolean, default=False)
    cagnotte_titre: Mapped[str] = mapped_column(String(120), default="")
    cagnotte_message: Mapped[str] = mapped_column(Text, default="")
    cagnotte_objectif: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    # Qui porte les frais de transaction. True (défaut) = le donateur les
    # couvre et les mariés reçoivent le compte rond ; False = déduits du don,
    # et l'écran le dit. Dans les deux cas la plateforme est neutre — elle ne
    # comble plus la différence de sa poche. Voir frais.py.
    cagnotte_frais_donateur: Mapped[bool] = mapped_column(Boolean, default=True)
    # Gabarit personnel importé par l'organisateur (recto/verso + placement QR/nom). JSON.
    gabarit_config: Mapped[str] = mapped_column(Text, default="")
    # Studio de cartes (ADR-004) : le document JSON de la carte de cet
    # événement. C'est LA vérité — ce qui sera imprimé n'existe nulle part
    # ailleurs, ni en base ni dans le stockage.
    #
    # Colonne et non fichier, pour une raison : le document se modifie au fil
    # de l'édition, et il doit changer EN MÊME TEMPS que le reste de
    # l'événement. Un fichier à côté de la transaction se serait désynchronisé
    # un jour — et le jour où ça arrive, l'organisateur valide une carte et en
    # reçoit une autre, la faute exacte que l'ADR-004 §2 existe pour empêcher.
    #
    # ⚠ ABSENT de `to_dict()`, délibérément. Un document pèse jusqu'à 256 Ko
    # (carte_document.MAX_OCTETS) et il n'a rien à faire dans la charge utile
    # d'une liste d'événements. Il se lit par sa propre route.
    carte_doc: Mapped[str] = mapped_column(Text, default="")
    # Horodatage du dernier enregistrement. Sert de garde de concurrence :
    # deux onglets ouverts sur le même studio, et le second écraserait le
    # premier sans que personne ne le voie. Voir studio.enregistrer.
    carte_maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # D'OÙ la carte est partie. SÉPARÉMENT, et c'est tout l'intérêt : un seul
    # champ « croix.or_ivoire » dirait que la combinaison plaît sans dire si
    # c'est la croix ou l'or. Deux champs permettent d'ajouter un habillage
    # plutôt qu'une structure — c'est-à-dire de faire varier le catalogue sans
    # en augmenter le coût d'entretien (STRUCTURES_ET_HABILLAGES §8).
    #
    # ⚠ PUREMENT INFORMATIF. Aucun rendu ne doit jamais lire ces colonnes. Le
    # jour où le moteur irait chercher quelque chose dans le modèle d'origine,
    # la copie cesserait d'être une copie et la garantie de MODELES_CARTE §2
    # tomberait — « améliorer un modèle ne change aucune carte existante ».
    # Un test le prouve en rendant deux fois la même carte avec des origines
    # différentes et en comparant les octets.
    carte_structure: Mapped[str] = mapped_column(String(40), default="")
    carte_habillage: Mapped[str] = mapped_column(String(40), default="")
    # « Aux couleurs des tiens » (aso-ebi) : identité visuelle par groupe.
    # JSON {cote: {couleur, pagne, limite}}. Aucune donnée personnelle —
    # une couleur de tissu n'en est pas une. Voir cotes.py.
    cotes_config: Mapped[str] = mapped_column(Text, default="")
    statut_paiement: Mapped[str] = mapped_column(String(20), default="impaye")
    quota_invites: Mapped[int] = mapped_column(Integer, default=25)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Mur de Souvenirs (ADR-003 Phase 1) : relance anniversaire J+365 envoyée.
    relance_anniversaire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # Mur de Souvenirs (Phase 2) : coffre opt-in — l'organisateur consent
    # explicitement à conserver les photos au-delà des 13 mois (LEG-01).
    conservation_etendue: Mapped[bool] = mapped_column(Boolean, default=False)
    # Purge RGPD post-événement (LEG-01 / N4) : horodatages des étapes.
    purge_avertie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    purge_invites_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    purge_photos_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # Statistiques agrégées, figées juste avant la purge des invités (JSON).
    # L'organisateur garde ses chiffres (taux RSVP, présents…) sans aucune donnée nominative.
    stats_archive: Mapped[str] = mapped_column(Text, default="")

    compte: Mapped["Compte"] = relationship(back_populates="evenements")
    invites: Mapped[list["Invite"]] = relationship(
        back_populates="evenement", cascade="all, delete-orphan"
    )
    arrivees: Mapped[list["Arrivee"]] = relationship(
        back_populates="evenement", cascade="all, delete-orphan"
    )
    paiements: Mapped[list["Paiement"]] = relationship(
        back_populates="evenement", cascade="all, delete-orphan"
    )

    def to_dict(self, avec_secrets=False):
        d = {
            "id": self.id,
            "type": self.type,
            "titre": self.titre,
            "sous_titre": self.sous_titre,
            "nom_marie": self.nom_marie,
            "nom_mariee": self.nom_mariee,
            "date_ceremonie": self.date_ceremonie,
            "heure_ceremonie": self.heure_ceremonie,
            "lieu_ceremonie": self.lieu_ceremonie,
            "heure_reception": self.heure_reception,
            "lieu_reception": self.lieu_reception,
            "theme_id": self.theme_id,
            "police": self.police or "serif",
            "langue": self.langue or "fr",
            "fuseau": self.fuseau or "",
            "couleur_primaire": self.couleur_primaire,
            "couleur_secondaire": self.couleur_secondaire,
            "texte_intro": self.texte_intro,
            "texte_familles": self.texte_familles,
            "message_verso": self.message_verso,
            "photo_offset": float(self.photo_offset or 0),
            "photo_zoom": float(self.photo_zoom or 1),
            "questions_rsvp": _charger_json(self.questions_rsvp, []),
            "galerie_active": bool(self.galerie_active) if self.galerie_active is not None else True,
            "cagnotte_active": bool(self.cagnotte_active),
            "cagnotte_titre": self.cagnotte_titre,
            "cagnotte_message": self.cagnotte_message,
            "cagnotte_objectif": float(self.cagnotte_objectif or 0),
            "gabarit": _charger_json(self.gabarit_config, {}),
            # Studio (ADR-004) : l'EXISTENCE de la carte, jamais son contenu.
            # Le tableau de bord a besoin de savoir s'il faut afficher
            # « composer ma carte » ou « reprendre ma carte » ; il n'a pas
            # besoin des 200 objets qui la composent.
            "carte": {"existe": bool(self.carte_doc),
                      "maj_le": self.carte_maj_le.isoformat() if self.carte_maj_le else None,
                      # D'où elle est partie, si elle est partie d'un modèle.
                      # Une carte composée à la main n'a pas d'origine, et le
                      # dire vaut mieux que d'en inventer une.
                      "structure": self.carte_structure or None,
                      "habillage": self.carte_habillage or None},
            "cotes": _charger_json(self.cotes_config, {}),
            "plan": self.plan,
            "devise": self.devise or "XOF",
            "statut_paiement": self.statut_paiement,
            "quota_invites": self.quota_invites,
            # Purge RGPD (N4) : transparence — dates effectives et prévues.
            "conservation_etendue": bool(self.conservation_etendue),
            "purge_invites_le": self.purge_invites_le.isoformat() if self.purge_invites_le else None,
            "purge_photos_le": self.purge_photos_le.isoformat() if self.purge_photos_le else None,
            "purge_invites_prevue": self.purge_prevue("invites"),
            "purge_photos_prevue": self.purge_prevue("photos"),
            "stats_archive": _charger_json(self.stats_archive, None),
        }
        if avec_secrets:
            d["pin_orga"] = self.pin_orga
            d["cle_hmac"] = self.cle_hmac
            # Événements créés avant l'hygiène de porte : ils peuvent encore
            # porter la valeur d'usine `0000`. On ne change RIEN dans leur dos
            # (l'organisateur l'a peut-être noté quelque part) — on le signale,
            # et l'interface insiste. Voir pin_porte.py.
            import pin_porte
            d["pin_faible"] = pin_porte.est_faible(self.pin_orga)
        return d

    def purge_prevue(self, quoi="invites"):
        """Date prévue de purge ("YYYY-MM-DD") selon la date de l'événement, ou None."""
        import config
        if not self.date_ceremonie:
            return None
        try:
            annee, mois, jour = (int(x) for x in self.date_ceremonie.split("-"))
        except (ValueError, AttributeError):
            return None
        delta = config.PURGE_INVITES_MOIS if quoi == "invites" else config.PURGE_PHOTOS_MOIS
        mois_total = mois - 1 + delta
        annee, mois = annee + mois_total // 12, mois_total % 12 + 1
        # Jour borné à la fin du mois cible (ex. 31 janv. + 1 mois -> 28/29 févr.).
        import calendar
        jour = min(jour, calendar.monthrange(annee, mois)[1])
        return f"{annee:04d}-{mois:02d}-{jour:02d}"


class Invite(Base):
    __tablename__ = "invites"
    __table_args__ = (
        UniqueConstraint("evenement_id", "code", name="uq_invite_event_code"),
        Index("ix_invites_evenement", "evenement_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)  # unique PAR evenement
    nom: Mapped[str] = mapped_column(String(120), nullable=False)
    prenom: Mapped[str] = mapped_column(String(120), default="")
    cote: Mapped[str] = mapped_column(String(20), default="")
    accompagnants: Mapped[str] = mapped_column(Text, default="[]")  # JSON : noms (optionnel)
    # Allocation : nombre d'accompagnants AUTORISÉS par l'organisateur (modèle A).
    # Source unique : la carte l'affiche, le RSVP le plafonne, la porte s'y conforme.
    accompagnants_max: Mapped[int] = mapped_column(Integer, default=0)
    telephone: Mapped[str] = mapped_column(String(40), default="")
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")
    # Plan de table : table à laquelle l'invité est affecté (ou None = non placé)
    table_id: Mapped[str] = mapped_column(
        ForeignKey("tables.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # RSVP en ligne (réponse de l'invité via son lien personnel)
    rsvp_reponse: Mapped[str] = mapped_column(String(10), default="")   # "present" | "absent" | ""
    rsvp_nb: Mapped[int] = mapped_column(Integer, default=0)            # accompagnants confirmés
    rsvp_message: Mapped[str] = mapped_column(Text, default="")
    rsvp_extra: Mapped[str] = mapped_column(Text, default="{}")  # réponses aux questions perso (JSON)
    rsvp_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # « La parole des absents » : le vœu / la bénédiction laissée par celui qui
    # a répondu NON, à l'instant exact où il vient de le dire. Distinct de
    # `rsvp_message` (mot générique de celui qui vient) : ce texte-ci est
    # destiné à être lu, rassemblé, parfois dit à voix haute pendant la
    # cérémonie. Voir benedictions.py.
    benediction: Mapped[str] = mapped_column(Text, default="")
    # Les mariés peuvent retirer un mot déplacé de la page sans l'effacer —
    # même geste que la modération de la galerie.
    benediction_masquee: Mapped[bool] = mapped_column(Boolean, default=False)
    # Aso-ebi : l'invité déclare avoir son pagne. Alimente la jauge du groupe
    # (« 40 confirmés / 55 ») et remplace la relance manuelle sur WhatsApp.
    pagne_confirme: Mapped[bool] = mapped_column(Boolean, default=False)

    evenement: Mapped["Evenement"] = relationship(back_populates="invites")

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "nom": self.nom,
            "prenom": self.prenom,
            "cote": self.cote,
            "accompagnants": json.loads(self.accompagnants or "[]"),
            # Allocation effective : valeur explicite, sinon longueur de la liste de noms.
            "accompagnants_max": self.accompagnants_max or len(json.loads(self.accompagnants or "[]")),
            "telephone": self.telephone,
            "statut": self.statut,
            "rsvp_reponse": self.rsvp_reponse,
            "rsvp_nb": self.rsvp_nb,
            "rsvp_message": self.rsvp_message,
            "rsvp_extra": _charger_json(self.rsvp_extra, {}),
            "table_id": self.table_id,
            "pagne_confirme": bool(self.pagne_confirme),
        }

    def to_dict_porte(self):
        """Vue MINIMALE pour l'agent à la porte (jeton scanner délégué).

        Le porteur du code de porte n'est pas l'organisateur : c'est souvent un
        cousin ou un placeur embauché pour la soirée. Il a besoin de savoir qui
        entre et où l'asseoir — pas de lire le téléphone de 200 personnes, ni
        le mot qu'elles ont laissé aux mariés, ni leurs réponses aux questions
        personnalisées (allergies, régime : parfois des données de santé).

        Principe de minimisation (RGPD art. 5(1)(c)) appliqué à un rôle, pas
        seulement à un stockage. Ce qui n'est pas nécessaire au geste ne sort
        pas de la base.
        """
        return {
            "id": self.id,
            "code": self.code,
            "nom": self.nom,
            "prenom": self.prenom,
            "cote": self.cote,
            # Combien de personnes sont attendues sous ce QR : l'agent doit
            # pouvoir compter ceux qui se présentent.
            "accompagnants_max": self.accompagnants_max or len(
                json.loads(self.accompagnants or "[]")),
            "rsvp_reponse": self.rsvp_reponse,
            "rsvp_nb": self.rsvp_nb,
        }


class Table(Base):
    __tablename__ = "tables"
    __table_args__ = (Index("ix_tables_evenement", "evenement_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    nom: Mapped[str] = mapped_column(String(80), nullable=False)
    capacite: Mapped[int] = mapped_column(Integer, default=8)
    ordre: Mapped[int] = mapped_column(Integer, default=0)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self):
        return {"id": self.id, "nom": self.nom, "capacite": self.capacite, "ordre": self.ordre}


class Contribution(Base):
    """Don d'un invité à la cagnotte de l'événement (via mobile money)."""
    __tablename__ = "contributions"
    __table_args__ = (Index("ix_contributions_evenement", "evenement_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    donateur: Mapped[str] = mapped_column(String(120), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    # Ce qui est DÉBITÉ au donateur.
    montant: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    # Ce que le fournisseur a prélevé sur cette contribution. Sans cette
    # colonne, impossible de rapprocher un versement d'un relevé Stripe.
    # 0 pour l'historique — et c'est exact : la plateforme absorbait alors les
    # frais et reversait le brut, donc les mariés recevaient bien `montant`.
    frais: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    # La politique EN VIGUEUR au moment du don. On ne la déduit pas de
    # l'événement : elle peut changer entre deux contributions, et une trace
    # comptable ne se recalcule pas après coup.
    frais_donateur: Mapped[bool] = mapped_column(Boolean, default=False)
    devise: Mapped[str] = mapped_column(String(10), default="XOF")
    ref_externe: Mapped[str] = mapped_column(String(120), default="", index=True)
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    @property
    def net(self):
        """Ce qui revient réellement aux mariés."""
        return float(self.montant or 0) - float(self.frais or 0)

    def to_dict(self, public=False):
        d = {
            "id": self.id,
            "donateur": self.donateur or "Anonyme",
            "message": self.message,
            # `montant` reste ce que le donateur a donné — c'est le geste, et
            # c'est ce qu'on montre publiquement. Le décompte détaillé est une
            # affaire entre les mariés et la plateforme.
            "montant": float(self.montant or 0),
            "devise": self.devise,
            "statut": self.statut,
        }
        if not public:
            d["cree_le"] = self.cree_le.isoformat() if self.cree_le else None
            d["frais"] = float(self.frais or 0)
            d["net"] = self.net
        return d


class Media(Base):
    """Photo de la galerie (Mur de Souvenirs, ADR-003 Phase 1).

    Une ligne par fichier stocké sous `<evenement>/galerie/`. Le dédoublonnage
    regroupe les photos quasi identiques (`groupe_rafale`) ; seule la plus
    nette (`meilleure=True`) est montrée en tête. Rien n'est supprimé.
    """
    __tablename__ = "medias"
    __table_args__ = (
        UniqueConstraint("evenement_id", "nom_fichier", name="uq_media_event_fichier"),
        Index("ix_medias_evenement", "evenement_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    nom_fichier: Mapped[str] = mapped_column(String(80), nullable=False)  # ex. "abc.jpg"
    auteur_nom: Mapped[str] = mapped_column(String(120), default="")
    dhash: Mapped[str] = mapped_column(String(16), default="", index=True)
    groupe_rafale: Mapped[str] = mapped_column(String(32), default="")  # id du média tête de groupe
    meilleure: Mapped[bool] = mapped_column(Boolean, default=True)
    nettete: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    largeur: Mapped[int] = mapped_column(Integer, default=0)
    hauteur: Mapped[int] = mapped_column(Integer, default=0)
    # 'publie' | 'rejete' (filtres qualité/NSFW) | 'signale' (invités)
    #
    # Les deux causes de retrait sont DISTINCTES à dessein. « rejeté » dit
    # « la machine a écarté » — souvent un faux positif à revoir. « signalé »
    # dit « des humains présents ont trouvé ça déplacé », ce qui n'appelle ni
    # le même arbitrage ni la même urgence.
    statut: Mapped[str] = mapped_column(String(15), default="publie")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    def to_dict(self):
        return {
            "id": self.id, "nom": self.nom_fichier, "auteur": self.auteur_nom,
            "groupe_rafale": self.groupe_rafale, "meilleure": bool(self.meilleure),
            "largeur": self.largeur, "hauteur": self.hauteur,
            "cree_le": self.cree_le.isoformat() if self.cree_le else None,
        }


class Interaction(Base):
    """Like ou commentaire d'un invité sur une photo (Mur de Souvenirs P3).

    Les invités n'ont pas de compte : `empreinte` est un jeton anonyme généré
    côté navigateur (localStorage, par événement). Un like par (photo,
    empreinte) — vérifié applicativement. Cascade : la suppression d'un média
    emporte ses interactions.
    """
    __tablename__ = "interactions"
    __table_args__ = (
        Index("ix_interactions_media", "media_id"),
        Index("ix_interactions_evenement", "evenement_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    media_id: Mapped[str] = mapped_column(
        ForeignKey("medias.id", ondelete="CASCADE"), nullable=False
    )
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(15), default="like")  # 'like' | 'commentaire'
    auteur_nom: Mapped[str] = mapped_column(String(60), default="")
    texte: Mapped[str] = mapped_column(Text, default="")
    empreinte: Mapped[str] = mapped_column(String(40), default="", index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self):
        return {
            "id": self.id, "type": self.type, "auteur": self.auteur_nom,
            "texte": self.texte,
            "cree_le": self.cree_le.isoformat() if self.cree_le else None,
        }


class Signalement(Base):
    """Un invité signale une photo déplacée.

    Pourquoi une table à part, et pas un `type` de plus dans `interactions`
    ---------------------------------------------------------------------
    Un signalement n'est pas une interaction. Un like et un commentaire sont
    faits pour être VUS ; un signalement ne doit l'être par personne, sauf
    l'organisateur. Rangé dans `interactions`, il aurait fallu penser à
    l'exclure du listage public, du compteur du « pouls » live (qui fait
    vibrer la galerie à chaque nouvelle ligne), et de tout affichage futur.
    Chaque oubli aurait produit exactement la scène qu'on veut éviter : un
    invité qui apprend qu'une photo a été signalée, ou pire, son auteur.

    Une table séparée rend la fuite impossible plutôt qu'improbable.

    Ce que ce dispositif est vraiment
    ---------------------------------
    L'organisateur est à son propre mariage. Si quelque chose d'ignoble
    apparaît à 21 h pendant la réception, personne ne surveille l'écran. Cent
    invités le voient, eux. On leur donne le seul geste utile.

    `empreinte` est le même jeton anonyme de navigateur que les likes. Un
    signalement par (photo, empreinte). **Ce n'est pas une protection forte** :
    vider son stockage local suffit à en émettre plusieurs. C'est assumé — le
    masquage est RÉVERSIBLE et l'organisateur est prévenu, donc le coût d'un
    abus reste borné, alors que le coût d'une photo ignoble laissée en place
    pendant une noce ne l'est pas.
    """
    __tablename__ = "signalements"
    __table_args__ = (
        Index("ix_signalements_media", "media_id"),
        Index("ix_signalements_evenement", "evenement_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    media_id: Mapped[str] = mapped_column(
        ForeignKey("medias.id", ondelete="CASCADE"), nullable=False
    )
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    empreinte: Mapped[str] = mapped_column(String(40), default="", index=True)
    # Motif libre et court, facultatif. Sert à l'organisateur pour arbitrer,
    # jamais affiché publiquement.
    motif: Mapped[str] = mapped_column(String(40), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PrintOrder(Base):
    """Commande de livre photo (Mur de Souvenirs Phase 2 / E5).

    Cycle : brouillon (PDF prêt, proposé à J+7) → paye (checkout confirmé par
    webhook) → envoye_partenaire (commande transmise au print-on-demand).
    """
    __tablename__ = "print_orders"
    __table_args__ = (
        Index("ix_print_orders_evenement", "evenement_id"),
        Index("ix_print_orders_ref", "ref_paiement"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    statut: Mapped[str] = mapped_column(String(20), default="brouillon")
    media_noms: Mapped[str] = mapped_column(Text, default="[]")   # JSON des fichiers retenus
    pdf_cle: Mapped[str] = mapped_column(String(120), default="")  # clé storage du PDF
    montant: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    devise: Mapped[str] = mapped_column(String(10), default="CAD")
    partenaire: Mapped[str] = mapped_column(String(20), default="")
    ref_partenaire: Mapped[str] = mapped_column(String(120), default="")
    ref_paiement: Mapped[str] = mapped_column(String(120), default="")
    # Attestation de l'organisateur au moment de commander : il confirme
    # détenir le droit de reproduction des images (droit à l'image des
    # personnes visibles). Horodatage = trace de conformité (RGPD art. 5(2),
    # « accountability ») — on doit pouvoir démontrer le consentement.
    consentement_impression_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True)
    # --- Destination, collectée AVANT le paiement ---
    #
    # Pourquoi avant et pas après (via les shipping_details de Stripe, comme le
    # prévoyait le premier squelette) : après paiement, si la destination n'est
    # pas desservie, l'argent est déjà pris et on ne peut plus honorer. Or la
    # clientèle visée, ce sont des Québécois qui offrent à une famille à
    # Ouagadougou ou Abidjan — la destination lointaine est le cas courant, pas
    # le cas limite. On demande l'adresse, on obtient un devis d'expédition
    # réel pour CE pays, et on n'encaisse que si un transporteur répond.
    #
    # Données personnelles : purgées avec l'événement (CASCADE) et par la purge
    # photos à 13 mois. Ne jamais renvoyer l'adresse complète dans to_dict().
    dest_nom: Mapped[str] = mapped_column(String(120), default="")
    dest_ligne1: Mapped[str] = mapped_column(String(160), default="")
    dest_ligne2: Mapped[str] = mapped_column(String(160), default="")
    dest_ville: Mapped[str] = mapped_column(String(80), default="")
    dest_region: Mapped[str] = mapped_column(String(80), default="")
    dest_code_postal: Mapped[str] = mapped_column(String(20), default="")
    dest_pays: Mapped[str] = mapped_column(String(2), default="")      # ISO 3166-1 alpha-2
    dest_email: Mapped[str] = mapped_column(String(160), default="")
    dest_telephone: Mapped[str] = mapped_column(String(40), default="")
    # Méthode retenue au devis, figée au moment du checkout : le prix affiché
    # au client doit être celui qu'on a réellement obtenu, pas un autre plus
    # tard.
    expedition_uid: Mapped[str] = mapped_column(String(120), default="")
    expedition_nom: Mapped[str] = mapped_column(String(80), default="")
    expedition_cout: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    # Trace d'un échec APRÈS encaissement : le client a payé, l'imprimeur a
    # refusé. Cette colonne existe pour que l'incident soit visible en base et
    # pas seulement dans un fichier de log que personne ne lit.
    echec_partenaire: Mapped[str] = mapped_column(Text, default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self):
        return {
            "id": self.id, "statut": self.statut,
            "nb_photos": len(_charger_json(self.media_noms, [])),
            "montant": float(self.montant or 0), "devise": self.devise,
            "consentement": self.consentement_impression_le.isoformat()
            if self.consentement_impression_le else None,
            # Rappel de destination volontairement partiel : de quoi se
            # rassurer sur le pays d'envoi, jamais l'adresse en clair.
            "destination": (f"{self.dest_ville}, {self.dest_pays}"
                            if self.dest_pays else ""),
            "expedition": self.expedition_nom or "",
            "cree_le": self.cree_le.isoformat() if self.cree_le else None,
        }


class ClePorte(Base):
    """Une clé de porte confiée à quelqu'un (« Le trousseau », 2026-07-29 volet b).

    Remplace « le code qu'on donne » par « la clé qu'on tend ». L'organisateur
    nomme une clé, un QR s'affiche sur SON écran, l'agent le scanne avec son
    téléphone — et la clé se lie à cet appareil au premier scan.

    Ce que ça change, et qui n'est pas technique : **la révocation sans
    humiliation.** Retirer un PIN partagé oblige à le changer pour tout le
    monde et à dire tout haut qu'on ne fait plus confiance à quelqu'un.
    Retirer UNE clé est silencieux, personnel, et ne vexe personne. Convivio
    ne sécurise pas seulement une porte : il permet de faire confiance à un
    cousin, et de la retirer, sans scène.

    Limites à dire franchement, jamais à survendre :
      - L'empreinte d'appareil **n'est pas une serrure**, c'est un
        ralentisseur : elle arrête la capture d'écran transférée, pas un
        adversaire décidé.
      - En mode hors-ligne, une clé révoquée déjà partie avec son cache de
        codes continue de scanner jusqu'à sa reconnexion. C'est inhérent à
        l'hors-ligne-d'abord — écrit noir sur blanc plutôt qu'ignoré.
    """
    __tablename__ = "cles_porte"
    __table_args__ = (Index("ix_cles_porte_evenement", "evenement_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    # Donnée personnelle. Base légale : intérêt légitime de l'organisateur
    # (responsable de traitement). Finalité écrite : ATTRIBUTION, jamais
    # surveillance — aucun écran de « productivité par agent ».
    nom: Mapped[str] = mapped_column(String(80), default="")
    empreinte: Mapped[str] = mapped_column(String(64), default="")
    cle_version: Mapped[int] = mapped_column(Integer, default=0)
    revoquee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    derniere_vue_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self):
        return {
            "id": self.id,
            "nom": self.nom,
            "liee": bool(self.empreinte),      # a-t-elle trouvé son téléphone ?
            "revoquee": self.revoquee_le is not None,
            "derniere_vue_le": self.derniere_vue_le.isoformat()
            if self.derniere_vue_le else None,
            "cree_le": self.cree_le.isoformat() if self.cree_le else None,
        }


class Don(Base):
    """Un premier événement offert par un couple à un proche (« À ton tour »).

    Ce n'est pas un code promo : c'est la version numérique d'un rituel — à
    chaque célébration, les mariés bénissent les célibataires, « toi aussi
    bientôt, à ton tour ». La rareté (dons.DONS_MAX par événement) fait
    l'honneur ; sans elle, ce serait du spam.

    La ligne porte tout le chaînage d'attribution : quel événement a semé quel
    nouvel organisateur. C'est ce qui permet de MESURER la viralité au lieu de
    l'espérer — et c'est la moitié la plus importante de l'idée.
    """
    __tablename__ = "dons"
    __table_args__ = (Index("ix_dons_source", "evenement_source_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_source_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    # Le prénom tel que les mariés l'écrivent (« Pour Kadi »). Facultatif.
    pour: Mapped[str] = mapped_column(String(80), default="")
    reclame_par: Mapped[str] = mapped_column(String(32), default="")
    reclame_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    # Pas de ForeignKey : un don doit survivre à la suppression de l'événement
    # qu'il a semé, sinon on perd la trace de la viralité au moment précis où
    # elle devient intéressante.
    evenement_filleul_id: Mapped[str] = mapped_column(String(32), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

class CommandeCarton(Base):
    """Commande de cartons nominatifs imprimés (« Le carton d'honneur »).

    Table distincte de `print_orders` alors que la chaîne technique est la
    même : le livre encaisse APRÈS la fête, le carton AVANT. Un livre en
    retard est un agacement ; un carton en retard abîme une noce. Deux cycles
    de vie, deux tables — les mélanger aurait fini par mélanger les délais.

    L'adresse postale est la seule vraie donnée nouvelle du produit. Base
    légale : exécution du contrat de vente. Finalité : expédier CE colis.
    Durée : effacée à livraison + 90 j (`adresse_purgee_le`), et au plus tard
    avec la purge des invités.
    """
    __tablename__ = "commandes_carton"
    __table_args__ = (
        Index("ix_cartons_evenement", "evenement_id"),
        Index("ix_cartons_ref", "ref_paiement"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    statut: Mapped[str] = mapped_column(String(20), default="brouillon")
    codes: Mapped[str] = mapped_column(Text, default="[]")   # JSON des invités retenus
    montant: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    devise: Mapped[str] = mapped_column(String(10), default="CAD")
    dest_nom: Mapped[str] = mapped_column(String(120), default="")
    dest_ligne1: Mapped[str] = mapped_column(String(200), default="")
    dest_ligne2: Mapped[str] = mapped_column(String(200), default="")
    dest_ville: Mapped[str] = mapped_column(String(120), default="")
    dest_code_postal: Mapped[str] = mapped_column(String(20), default="")
    dest_pays: Mapped[str] = mapped_column(String(2), default="")
    adresse_purgee_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True)
    ref_paiement: Mapped[str] = mapped_column(String(120), default="")
    ref_partenaire: Mapped[str] = mapped_column(String(120), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def to_dict(self):
        # L'adresse ne ressort JAMAIS en entier d'une lecture d'API : on en
        # renvoie de quoi se reconnaître, pas de quoi la recopier.
        return {
            "id": self.id, "statut": self.statut,
            "nb_cartons": len(_charger_json(self.codes, [])),
            "montant": float(self.montant or 0), "devise": self.devise,
            "livre_a": f"{self.dest_nom}, {self.dest_ville}".strip(", ")
            if self.dest_nom else "",
            "adresse_purgee": self.adresse_purgee_le is not None,
            "cree_le": self.cree_le.isoformat() if self.cree_le else None,
        }


class LivraisonPro(Base):
    """Le lien de livraison confié à un professionnel (photographe, vidéaste).

    Troisième usage du même patron : un lien signé tendu à quelqu'un qui n'a
    pas de compte (après le lien d'invité et la clé de porte). La mécanique ne
    change pas d'un iota — c'est ce qui rend l'idée peu coûteuse.

    Le professionnel n'est ni le responsable de traitement (c'est
    l'organisateur) ni notre sous-traitant : sa position est écrite dans
    `docs/POSITION_PRESTATAIRE.md`, avant le premier dépôt et non après.
    """
    __tablename__ = "livraisons_pro"
    __table_args__ = (Index("ix_livraisons_evenement", "evenement_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    nom: Mapped[str] = mapped_column(String(120), default="")
    jeton_version: Mapped[int] = mapped_column(Integer, default=0)
    revoquee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    premier_depot_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True)
    # Plafond porté par la livraison, pas par la galerie : le coût marginal
    # d'un dépôt pro doit rester lisible ligne par ligne (c'est la première
    # idée du vivier qui en a un).
    photos_deposees: Mapped[int] = mapped_column(Integer, default=0)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Arrivee(Base):
    __tablename__ = "arrivees"
    __table_args__ = (
        Index("ix_arrivees_evenement", "evenement_id"),
        # Une seule arrivée par invité : empêche le double-pointage (race au scan)
        # ET indexe invite_id (lookup O(log n) au lieu d'un balayage à chaque scan).
        UniqueConstraint("invite_id", name="uq_arrivee_invite"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    invite_id: Mapped[str] = mapped_column(
        ForeignKey("invites.id", ondelete="CASCADE"), nullable=False
    )
    # La clé qui a laissé entrer cette personne. Le lendemain, « qui a fait
    # entrer les 14 personnes hors liste ? » a une réponse. Vide si le
    # pointage vient de l'organisateur lui-même ou d'un PIN historique.
    # Pas de ForeignKey : une arrivée doit survivre à la suppression de sa clé.
    cle_id: Mapped[str] = mapped_column(String(32), default="")
    heure_arrivee: Mapped[str] = mapped_column(String(10), default="")
    # Comment l'identité a été établie à la porte (SCAN-01, migration 0032) :
    #   'scanne' — payload signé, signature vérifiée par le serveur ;
    #   'saisi'  — code tapé par l'agent, le QR étant illisible ;
    #   ''       — arrivées antérieures à la mesure : on ne sait pas, et on
    #              préfère l'écrire que de le supposer.
    # Le produit vend un QR infalsifiable : la distinction doit donc survivre
    # à la soirée. Finalité écrite, comme pour `cle_id` — attribution, JAMAIS
    # surveillance. Aucun écran de « taux de scan par agent » ne doit naître
    # de cette colonne.
    mode_admission: Mapped[str] = mapped_column(String(10), default="")
    # Nombre de personnes réellement entrées sous ce QR (invité principal inclus).
    # Permet à l'agent de porte de confirmer combien d'accompagnants sont vraiment là.
    nb_presents: Mapped[int] = mapped_column(Integer, default=1)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    evenement: Mapped["Evenement"] = relationship(back_populates="arrivees")


class Paiement(Base):
    __tablename__ = "paiements"
    __table_args__ = (Index("ix_paiements_evenement", "evenement_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evenement_id: Mapped[str] = mapped_column(
        ForeignKey("evenements.id", ondelete="CASCADE"), nullable=False
    )
    montant: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    devise: Mapped[str] = mapped_column(String(10), default="XOF")
    moyen: Mapped[str] = mapped_column(String(30), default="mobile_money")
    plan: Mapped[str] = mapped_column(String(20), default="")  # plan acheté
    ref_externe: Mapped[str] = mapped_column(String(120), default="", index=True)
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")  # en_attente|reussi|echoue
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    evenement: Mapped["Evenement"] = relationship(back_populates="paiements")

    def to_dict(self):
        return {
            "id": self.id,
            "evenement_id": self.evenement_id,
            "montant": float(self.montant),
            "devise": self.devise,
            "moyen": self.moyen,
            "plan": self.plan,
            "ref_externe": self.ref_externe,
            "statut": self.statut,
        }
