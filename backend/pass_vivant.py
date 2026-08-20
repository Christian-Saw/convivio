"""
Pass vivant — « L'invitation qui respire » (idée du 2026-07-22, angle Rétention · E8).

Le manque
---------
Toute notre rétention regarde l'organisateur : relance J+365, grille Héritage,
livre photo, coffre. Côté INVITÉ, rien : son lien `/rsvp/:id/:code` est un
formulaire à usage unique. Or l'invité *a besoin* de revenir plusieurs fois —
l'adresse la veille, sa table le matin même, son QR à la porte, les photos le
lendemain. Ces morceaux existent déjà mais sont éparpillés, et aucun ne le fait
revenir. C'est 100 à 300 impressions de marque par événement laissées sur la
table.

Le principe
-----------
Pas de nouvelle page, pas de nouvelle route, pas de compte : **la même URL
signée change de contenu selon le moment**. Une machine à états à trois phases,
et rien de plus.

    avant    → compte à rebours, lieu, calendrier, statut RSVP, place SCELLÉE
    jour J   → le QR signé plein écran + l'essentiel logistique + la place RÉVÉLÉE
    après    → la galerie, un mot, « revivez la soirée »

« La Place » — la touche qui fait revenir
------------------------------------------
Avant le jour J, le pass annonce une place *scellée* : « Votre place vous
attend. » Le matin de l'événement, elle s'ouvre : « Vous êtes à la table des
Cousins de Bobo. » Dans une culture où le placement à table est un honneur, ce
dévoilement touche juste — et c'est précisément le moment « je veux le même
pour mon mariage ».

Le scellement est fait **côté serveur** : avant le jour J, le nom de la table
ne quitte pas la base. Un dévoilement qu'on peut lire dans la réponse réseau
n'est pas un dévoilement, c'est une animation.

Fuseau horaire
--------------
La phase est calculée par `fuseaux.py`, source unique de vérité depuis que
`Evenement.fuseau` existe (migration 0025). Avec un fuseau connu, la fenêtre
du jour J est serrée sur la journée locale réelle : « La Place » se dévoile le
matin de la fête, pas quatorze heures avant.

Pour un événement créé avant cette colonne (fuseau vide), on retombe sur les
marges larges d'origine. Conséquence assumée : la place peut se dévoiler
quelques heures trop tôt. Se dévoiler trop tôt est un petit défaut ; se
dévoiler trop tard, le matin où l'invité cherche sa table, serait une faute.
"""

import fuseaux


def phase(date_ceremonie, fuseau="", maintenant=None):
    """Retourne 'avant', 'jour_j', 'apres' — ou 'avant' si la date est absente.

    Repli volontaire sur 'avant' : sans date, le pass reste un formulaire
    d'invitation classique. On ne fait jamais disparaître le RSVP par accident.
    """
    return fuseaux.phase(date_ceremonie, fuseau, maintenant)


def place_devoilee(date_ceremonie, fuseau="", maintenant=None):
    """La place est-elle dévoilée ? Le jour J et après — jamais avant.

    C'est tout le sel de « La Place » : avant, on sait qu'une place existe ;
    on ne sait pas laquelle.
    """
    return phase(date_ceremonie, fuseau, maintenant) in ("jour_j", "apres")
