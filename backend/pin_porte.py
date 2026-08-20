"""
Hygiène du code de porte — finition registre A (idée du 2026-07-29, « Le trousseau », volet a).

Le constat, sans détour
-----------------------
Toute la cryptographie du produit garde le côté INVITÉ : le QR est signé par
événement (HMAC), une invitation ne peut être ni falsifiée ni rejouée ailleurs.
Retournons la porte. Côté PERSONNEL, déléguer le pointage consiste à donner un
code à quatre chiffres dont la valeur d'usine est `0000` — l'interface invite à
le changer, rien ne l'oblige. Ce code s'échange contre un jeton scanner qui
ouvre la liste des codes d'invités, la fiche de n'importe quel invité et le
pouvoir de marquer les arrivées.

Quatre chiffres, c'est 10 000 combinaisons. À dix essais la minute, **moins
qu'une journée d'événement**. Personne n'attaque un VPS de onze événements —
mais la première agence qui tient trois portes le même samedi avec des placeurs
embauchés change l'arithmétique, et là on doit quelque chose à quelqu'un.

Ce module ne construit PAS le trousseau (les clés nominatives liées à un
appareil, révocables une par une : c'est le volet b, et il attend la preuve
que la porte est réellement déléguée). Il fait la chose ennuyeuse qui ne
dépend d'aucun verdict : **empêcher qu'une noce parte avec la valeur d'usine.**

Le garde-fou non négociable
---------------------------
Une clé qui tombe ne doit jamais fermer la porte. Rien ici ne peut bloquer un
invité : on durcit le code AVANT l'événement (à la création, à la
modification), jamais le geste du scan à 19h15 avec soixante personnes dans le
hall. Un dispositif de sécurité qui bloque une noce est pire que le risque
qu'il prévient.
"""

import secrets


# Codes qu'on refuse : la valeur d'usine, les suites, les répétitions et les
# quelques classiques. Liste courte et assumée — l'objectif n'est pas de
# résister à un dictionnaire, c'est d'empêcher le réflexe.
_INTERDITS = {
    "0000", "1111", "2222", "3333", "4444", "5555", "6666", "7777", "8888",
    "9999", "1234", "4321", "0123", "3210", "1212", "2121", "1122",
    "0001", "1000", "1230", "2580",  # 2580 = colonne du milieu d'un clavier
}


def est_faible(pin) -> bool:
    """Un PIN est faible s'il est vide, trop court, non numérique ou trivial.

    Utilisé à deux endroits : pour refuser à l'écriture, et pour signaler à
    l'organisateur qu'un événement déjà créé porte encore un code faible.
    """
    p = str(pin or "").strip()
    if len(p) < 4 or not p.isdigit():
        return True
    if p in _INTERDITS:
        return True
    # Tous les chiffres identiques (couvre les PIN de plus de 4 chiffres).
    if len(set(p)) == 1:
        return True
    # Suite strictement croissante ou décroissante (1234, 3456, 9876…).
    ecarts = {int(p[i + 1]) - int(p[i]) for i in range(len(p) - 1)}
    if ecarts in ({1}, {-1}):
        return True
    return False


def generer() -> str:
    """Un code à quatre chiffres tiré au sort, jamais faible.

    C'est le vrai correctif : plutôt que d'espérer que l'organisateur change
    `0000`, on ne le lui donne jamais. `secrets` et non `random` — c'est un
    secret d'accès, même modeste.
    """
    while True:
        pin = f"{secrets.randbelow(10000):04d}"
        if not est_faible(pin):
            return pin


def valider(pin):
    """Retourne (ok, message). Message en clair, prêt à être affiché.

    Le message ne dit pas « invalide » — il dit pourquoi, parce qu'un
    organisateur qui ne comprend pas le refus choisira le contournement.
    """
    p = str(pin or "").strip()
    if not p.isdigit() or len(p) < 4:
        return False, "Le code de porte doit comporter au moins 4 chiffres."
    if est_faible(p):
        return False, ("Ce code est trop facile à deviner (suite, répétition "
                       "ou code d'usine). Choisissez-en un autre : c'est lui "
                       "qui protège la liste de vos invités le jour J.")
    return True, ""
