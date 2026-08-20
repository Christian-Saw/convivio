"""
Carnet de reprise — « Ceux qui sont venus » (idée du 2026-07-30, angle Rétention).

Problème résolu
---------------
La durée de vie d'un client Convivio est un samedi. Or dans nos familles la
fête n'arrive jamais seule : la dot, le civil, la réception, le baptême, les
70 ans de la mère. Le produit porte six types d'événement — mais le compte
repart de zéro à chaque fois, et l'organisateur retape 200 noms dans un Excel
(UX-01 §2.1 : l'étape la plus risquée du parcours).

Ce module fournit une TROISIÈME SOURCE d'import, à côté d'Excel et du PDF :
un événement précédent du même compte. Le geste de confirmation ne change pas
— la sortie de `invites_reprises()` a exactement la forme attendue par
l'écran d'aperçu-avant-confirmation existant (`imports.valider()`).

Ce qui fait la valeur : la colonne `Arrivee`
--------------------------------------------
Tout SaaS sait dupliquer une liste. Ce que personne d'autre ne peut copier,
c'est **qui a franchi la porte** — parce que nous sommes les seuls à tenir la
porte. Zola, Joy, Paperless Post savent qui a répondu « oui » : un carnet de
bonnes intentions. Le mariage devient ici le recensement du cercle réel, et
c'est au baptême qu'il se paie.

Périmètre volontairement pauvre (discipline de registre C)
----------------------------------------------------------
Trois choses seulement suivent l'invité repris : son identité (nom, prénom,
téléphone), son `cote` (le côté, le groupe, l'association) et le fait qu'il
soit venu ou non. **Rien d'autre ne voyage** : ni message RSVP, ni réponses
aux questions personnalisées, ni horodatage d'arrivée, ni table, ni fichiers
d'invitation générés. On garde ce qu'il faut pour réinviter ; on jette ce qui
raconte la soirée.

Et surtout : **ceci n'est pas un CRM.** On affiche un fait brut (« est venu »)
et on se tait. Aucun score d'engagement, aucun tag « fiable / pas fiable »,
aucun classement de personnes. Le jour où l'écran classe les gens, on a
transformé une famille en pipeline commercial — et fait un moins bon produit.

Portée RGPD : reprise INTRA-PURGE uniquement
--------------------------------------------
On ne lit que des invités **encore présents en base**, sous le même
responsable de traitement (le même compte). Aucune donnée nouvelle, aucun
stockage nouveau, aucune base légale nouvelle : c'est un chemin de lecture.

Corollaire gratuit et essentiel — **le droit à l'effacement de l'invité est
respecté par construction** : une personne supprimée de l'événement A n'existe
plus en base, donc ne peut pas réapparaître dans l'événement B. De même, un
événement dont les invités ont été purgés (`purge_rgpd.py`, 6 mois) ne propose
plus aucun nom.

Le carnet qui SURVIVRAIT à la purge est un tout autre sujet — changement de
finalité, base légale propre, consentement distinct — et n'est pas ici.
"""

from sqlalchemy import select, func

from models import Evenement, Invite, Arrivee


# Filtres proposés à l'organisateur. « choix » n'existe pas côté serveur :
# c'est « tous » renvoyé au client, qui laisse l'humain décocher dans l'écran
# de confirmation existant. Le serveur ne décide jamais qui inviter.
FILTRES = ("venus", "tous")


def _stats_source(session, evenement_id):
    """Compte, pour un événement : invités, venus, décliné, sans réponse.

    Les quatre nombres sortent de données déjà en base. `venus` vient de la
    table `arrivees` — le seul chiffre que nos concurrents ne peuvent pas
    produire, faute de tenir la porte.
    """
    total = session.scalar(
        select(func.count()).select_from(Invite)
        .where(Invite.evenement_id == evenement_id)) or 0
    venus = session.scalar(
        select(func.count()).select_from(Arrivee)
        .where(Arrivee.evenement_id == evenement_id)) or 0
    decline = session.scalar(
        select(func.count()).select_from(Invite)
        .where(Invite.evenement_id == evenement_id,
               Invite.rsvp_reponse == "absent")) or 0
    # « Sans réponse » = ni oui ni non. On ne le déduit pas de la présence :
    # quelqu'un peut venir sans avoir répondu, et c'est très fréquent chez nous.
    sans_reponse = session.scalar(
        select(func.count()).select_from(Invite)
        .where(Invite.evenement_id == evenement_id,
               Invite.rsvp_reponse.in_(("", None)))) or 0
    return {"invites": total, "venus": venus,
            "decline": decline, "sans_reponse": sans_reponse}


def sources_reprise(session, compte_id, exclure_id=None):
    """Événements du compte dans lesquels il reste des invités à reprendre.

    Trié du plus récent au plus ancien (par date de cérémonie ; à défaut par
    date de création). Un événement purgé n'a plus d'invités : il disparaît
    naturellement de la liste, sans traitement particulier.
    """
    evs = session.scalars(
        select(Evenement).where(Evenement.compte_id == compte_id)).all()

    sources = []
    for ev in evs:
        if exclure_id and ev.id == exclure_id:
            continue
        st = _stats_source(session, ev.id)
        if st["invites"] == 0:
            continue  # rien à reprendre (événement vide, ou invités purgés)
        sources.append({
            "id": ev.id,
            "type": ev.type,
            "titre": _titre(ev),
            "date": ev.date_ceremonie or "",
            **st,
        })

    sources.sort(key=lambda s: (s["date"] or ""), reverse=True)
    return sources


def _titre(ev):
    """Titre lisible de l'événement source, sans dépendre de la locale."""
    import types_evenement
    try:
        return types_evenement.titre_evenement(ev.to_dict())
    except Exception:
        return ev.titre or ""


def invites_reprises(session, source_id, filtre="venus"):
    """Invités d'un événement source, au format attendu par `imports.valider()`.

    `filtre` :
      - "venus" : uniquement ceux dont une `Arrivee` existe — ceux qui ont
        franchi la porte. C'est le tri qui porte toute la valeur.
      - "tous"  : toute la liste, à charge pour l'humain de décocher.

    Chaque entrée porte en plus un booléen `venu`, pour que l'écran de
    confirmation puisse le montrer. C'est un fait, pas un jugement : il
    s'affiche, il ne trie pas et il ne note personne.
    """
    if filtre not in FILTRES:
        filtre = "venus"

    invs = session.scalars(
        select(Invite).where(Invite.evenement_id == source_id)
        .order_by(Invite.nom, Invite.prenom)).all()

    # Un seul aller-retour en base pour savoir qui est venu (pas de N+1 :
    # l'écran doit rester instantané même sur une liste de 300 personnes).
    venus = set(session.scalars(
        select(Arrivee.invite_id).where(Arrivee.evenement_id == source_id)).all())

    sortie = []
    for inv in invs:
        est_venu = inv.id in venus
        if filtre == "venus" and not est_venu:
            continue
        sortie.append({
            "nom": inv.nom or "",
            "prenom": inv.prenom or "",
            "telephone": inv.telephone or "",
            "cote": inv.cote or "",
            # Volontairement vide : les accompagnants d'une fête ne sont pas
            # ceux de la suivante. On ne présume pas de la vie des gens.
            "accompagnants": [],
            "venu": est_venu,
        })
    return sortie
