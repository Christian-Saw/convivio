"""
Localisation des textes FIXES de la carte d'invitation (le « chrome » : labels,
phrases par défaut) et des phrases d'introduction par type d'événement.

Rendu image : le moteur (invitations.py) charge une police adaptée à l'alphabet
— DejaVu (latin), Noto Naskh Arabic (arabe) ou Noto Sans CJK (chinois) — et met
en forme l'arabe (arabic-reshaper + python-bidi). Les 6 langues sont donc rendues
nativement sur la carte. Une langue inconnue retombe sur l'anglais.
"""

# Langues prises en charge nativement sur la carte (police dédiée disponible).
CARD_LANGS = ("fr", "en", "es", "pt", "ar", "zh")


def card_langue(langue):
    """Langue effective du texte de la carte (repli anglais si inconnue)."""
    return langue if langue in CARD_LANGS else "en"


# Textes fixes de la carte. Les valeurs en minuscules sont espacées/majusculées
# à l'affichage par _espacer() (style « lettres espacées »).
CHROME = {
    "fr": {
        "ceremonie": "cérémonie",
        "reception": "réception",
        "invitation_pour": "invitation pour",
        "presentez_qr": "Présentez ce QR code à l'entrée",
        "programme": "programme",
        "avec_joie": "avec joie",
        "vos_accompagnants": "vos accompagnants",
        "et_famille": "& famille",
        "avec_n": "avec {n} accompagnant(s)",
        "msg_verso": ("Votre présence est le plus beau des cadeaux. "
                      "Nous serons honorés de partager ce jour avec vous."),
        "titre_defaut": "Notre événement",
    },
    "en": {
        "ceremonie": "ceremony",
        "reception": "reception",
        "invitation_pour": "invitation for",
        "presentez_qr": "Show this QR code at the entrance",
        "programme": "programme",
        "avec_joie": "with joy",
        "vos_accompagnants": "your companions",
        "et_famille": "& family",
        "avec_n": "with {n} companion(s)",
        "msg_verso": ("Your presence is the greatest gift. "
                      "We would be honored to share this day with you."),
        "titre_defaut": "Our event",
    },
    "es": {
        "ceremonie": "ceremonia",
        "reception": "recepción",
        "invitation_pour": "invitación para",
        "presentez_qr": "Muestra este código QR en la entrada",
        "programme": "programa",
        "avec_joie": "con alegría",
        "vos_accompagnants": "tus acompañantes",
        "et_famille": "y familia",
        "avec_n": "con {n} acompañante(s)",
        "msg_verso": ("Tu presencia es el mejor de los regalos. "
                      "Será un honor compartir este día contigo."),
        "titre_defaut": "Nuestro evento",
    },
    "pt": {
        "ceremonie": "cerimónia",
        "reception": "receção",
        "invitation_pour": "convite para",
        "presentez_qr": "Mostre este código QR à entrada",
        "programme": "programa",
        "avec_joie": "com alegria",
        "vos_accompagnants": "os seus acompanhantes",
        "et_famille": "e família",
        "avec_n": "com {n} acompanhante(s)",
        "msg_verso": ("A sua presença é o maior dos presentes. "
                      "Será uma honra partilhar este dia consigo."),
        "titre_defaut": "O nosso evento",
    },
    "ar": {
        "ceremonie": "المراسم",
        "reception": "الاستقبال",
        "invitation_pour": "دعوة لـ",
        "presentez_qr": "اعرض رمز QR عند المدخل",
        "programme": "البرنامج",
        "avec_joie": "بكل سرور",
        "vos_accompagnants": "مرافقوك",
        "et_famille": "والعائلة",
        "avec_n": "مع {n} مرافق",
        "msg_verso": "حضوركم أجمل هدية. يشرّفنا أن نتقاسم معكم هذا اليوم.",
        "titre_defaut": "مناسبتنا",
    },
    "zh": {
        "ceremonie": "典礼",
        "reception": "宴会",
        "invitation_pour": "邀请",
        "presentez_qr": "请在入口出示此二维码",
        "programme": "流程",
        "avec_joie": "诚挚相邀",
        "vos_accompagnants": "您的同行者",
        "et_famille": "及家人",
        "avec_n": "携 {n} 位同行者",
        "msg_verso": "您的光临是最好的礼物。我们很荣幸与您共度这一天。",
        "titre_defaut": "我们的活动",
    },
}

# Phrase d'introduction par défaut, par type d'événement, par langue.
INTRO = {
    "fr": {
        "mariage": "Vous etes convie au mariage de",
        "anniversaire": "Vous etes convie a l'anniversaire de",
        "bapteme": "Vous etes convie au bapteme de",
        "gala": "Vous etes convie a",
        "conference": "Invitation a",
        "concert": "Vous etes convie a",
    },
    "en": {
        "mariage": "You are invited to the wedding of",
        "anniversaire": "You are invited to the birthday of",
        "bapteme": "You are invited to the christening of",
        "gala": "You are invited to",
        "conference": "Invitation to",
        "concert": "You are invited to",
    },
    "es": {
        "mariage": "Estás invitado a la boda de",
        "anniversaire": "Estás invitado al cumpleaños de",
        "bapteme": "Estás invitado al bautizo de",
        "gala": "Estás invitado a",
        "conference": "Invitación a",
        "concert": "Estás invitado a",
    },
    "pt": {
        "mariage": "Está convidado para o casamento de",
        "anniversaire": "Está convidado para o aniversário de",
        "bapteme": "Está convidado para o batizado de",
        "gala": "Está convidado para",
        "conference": "Convite para",
        "concert": "Está convidado para",
    },
    "ar": {
        "mariage": "أنتم مدعوون إلى حفل زفاف",
        "anniversaire": "أنتم مدعوون إلى عيد ميلاد",
        "bapteme": "أنتم مدعوون إلى تعميد",
        "gala": "أنتم مدعوون إلى",
        "conference": "دعوة إلى",
        "concert": "أنتم مدعوون إلى",
    },
    "zh": {
        "mariage": "诚邀您参加以下婚礼",
        "anniversaire": "诚邀您参加以下生日庆典",
        "bapteme": "诚邀您参加以下洗礼",
        "gala": "诚邀您参加",
        "conference": "邀请您参加",
        "concert": "诚邀您参加",
    },
}

_DEFAUT_INTRO = {"fr": "Vous etes convie a", "en": "You are invited to",
                 "es": "Estás invitado a", "pt": "Está convidado para",
                 "ar": "أنتم مدعوون إلى", "zh": "诚邀您参加"}


def chrome(langue, cle):
    lg = card_langue(langue)
    return CHROME.get(lg, CHROME["en"]).get(cle, CHROME["en"].get(cle, ""))


def intro(langue, type_id):
    lg = card_langue(langue)
    table = INTRO.get(lg, INTRO["en"])
    return table.get(type_id) or _DEFAUT_INTRO.get(lg, _DEFAUT_INTRO["en"])
