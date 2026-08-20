"""
Import de listes d'invites depuis Excel (.xlsx), CSV ou PDF.

Principe : on NE sauvegarde jamais directement. On analyse le fichier,
on normalise les lignes, et on renvoie un APERCU + un rapport de
validation (doublons, lignes incompletes). L'organisateur confirme,
puis seules les lignes validees sont enregistrees.

Sortie d'un invite normalise :
    {"nom","prenom","telephone","cote","accompagnants":[noms]}
"""

import csv
import io
import re
import unicodedata


def _norm(s):
    """minuscule sans accents, pour comparer les en-tetes."""
    if s is None:
        return ""
    s = str(s).strip().lower()
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


# Synonymes d'en-tetes -> champ canonique
_ENTETES = {
    "nom": ["nom", "name", "nom de famille"],
    "prenom": ["prenom", "prenoms", "first name", "firstname"],
    "telephone": ["telephone", "tel", "phone", "numero", "contact", "gsm", "mobile"],
    "cote": ["cote", "cote famille", "cote de famille", "famille", "side"],
    "type": ["type", "role"],
    "code_principal": ["code principal", "principal", "rattache a", "groupe"],
    "code": ["code", "code unique", "id invitation"],
}


def _mapper_entetes(entetes):
    """Retourne {index_colonne: champ_canonique}."""
    mapping = {}
    for i, e in enumerate(entetes):
        ne = _norm(e)
        for champ, syns in _ENTETES.items():
            if ne in syns:
                mapping[i] = champ
                break
    return mapping


def _ligne_vers_dict(ligne, mapping):
    d = {"nom": "", "prenom": "", "telephone": "", "cote": "",
         "type": "", "code_principal": "", "code": ""}
    for i, val in enumerate(ligne):
        champ = mapping.get(i)
        if champ and val is not None:
            d[champ] = str(val).strip()
    return d


def _depuis_lignes(entetes, lignes):
    """
    Construit la liste d'invites depuis des lignes tabulaires.
    Gere le format 'principal/accompagnant' relie par code_principal,
    sinon traite chaque ligne comme un invite principal.
    """
    mapping = _mapper_entetes(entetes)
    # Si aucune colonne reconnue : suppose [nom, prenom, telephone]
    if not mapping:
        mapping = {0: "nom", 1: "prenom", 2: "telephone"}

    bruts = [_ligne_vers_dict(l, mapping) for l in lignes]
    a_type = any(b["type"] for b in bruts)

    if a_type:
        principaux = {}
        ordre = []
        orphelins = []
        for b in bruts:
            if not (b["nom"] or b["prenom"]):
                continue
            t = _norm(b["type"])
            if t.startswith("accompagn"):
                orphelins.append(b)
            else:
                key = b["code"] or f"_{len(ordre)}"
                principaux[key] = {
                    "nom": b["nom"], "prenom": b["prenom"],
                    "telephone": b["telephone"], "cote": b["cote"],
                    "accompagnants": [],
                }
                ordre.append(key)
        for b in orphelins:
            cible = principaux.get(b["code_principal"])
            nom_complet = f"{b['prenom']} {b['nom']}".strip()
            if cible:
                cible["accompagnants"].append(nom_complet)
            elif ordre:
                principaux[ordre[-1]]["accompagnants"].append(nom_complet)
        return [principaux[k] for k in ordre]

    # Format simple : une ligne = un invite
    invites = []
    for b in bruts:
        if b["nom"] or b["prenom"]:
            invites.append({
                "nom": b["nom"], "prenom": b["prenom"],
                "telephone": b["telephone"], "cote": b["cote"],
                "accompagnants": [],
            })
    return invites


def parse_excel(donnees: bytes):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(donnees), read_only=True, data_only=True)
    ws = wb.active
    lignes = list(ws.iter_rows(values_only=True))
    if not lignes:
        return []
    entetes = list(lignes[0])
    return _depuis_lignes(entetes, lignes[1:])


def parse_csv(donnees: bytes):
    texte = donnees.decode("utf-8-sig", errors="replace")
    # Detection simple du separateur
    sep = ";" if texte.count(";") > texte.count(",") else ","
    lecteur = list(csv.reader(io.StringIO(texte), delimiter=sep))
    if not lecteur:
        return []
    return _depuis_lignes(lecteur[0], lecteur[1:])


def parse_pdf(donnees: bytes):
    """
    Extraction approximative : chaque ligne de texte non vide devient un
    invite. Le decoupage nom/prenom est heuristique -> a confirmer par
    l'organisateur (c'est tout l'interet de l'etape de validation).
    """
    import pdfplumber
    invites = []
    with pdfplumber.open(io.BytesIO(donnees)) as pdf:
        for page in pdf.pages:
            texte = page.extract_text() or ""
            for ligne in texte.splitlines():
                ligne = ligne.strip()
                # Ignore les lignes manifestement non nominatives
                if len(ligne) < 2 or _norm(ligne) in ("nom", "prenom", "liste des invites"):
                    continue
                tel = ""
                m = re.search(r"(\+?\d[\d\s]{6,})", ligne)
                if m:
                    tel = m.group(1).strip()
                    ligne = ligne.replace(m.group(1), "").strip(" -\t")
                # Retire numerotation en debut (1. , 2) ...)
                ligne = re.sub(r"^\s*\d+[\.\)\-]\s*", "", ligne)
                mots = ligne.split()
                if not mots:
                    continue
                if len(mots) == 1:
                    nom, prenom = mots[0], ""
                else:
                    prenom = mots[-1]
                    nom = " ".join(mots[:-1])
                invites.append({"nom": nom, "prenom": prenom,
                                "telephone": tel, "cote": "", "accompagnants": []})
    return invites


def parser_fichier(nom_fichier: str, donnees: bytes):
    ext = (nom_fichier.rsplit(".", 1)[-1] if "." in nom_fichier else "").lower()
    if ext in ("xlsx", "xlsm"):
        return parse_excel(donnees)
    if ext in ("csv", "tsv", "txt"):
        return parse_csv(donnees)
    if ext == "pdf":
        return parse_pdf(donnees)
    raise ValueError(f"Format non supporte : .{ext} (formats acceptes : xlsx, csv, pdf)")


def valider(invites):
    """Retourne un rapport : invites nettoyes, avertissements, stats."""
    avert = []
    vus = set()
    propres = []
    for idx, inv in enumerate(invites, start=1):
        nom = (inv.get("nom") or "").strip()
        prenom = (inv.get("prenom") or "").strip()
        if not (nom or prenom):
            avert.append(f"Ligne {idx} ignoree : nom et prenom vides.")
            continue
        cle = _norm(nom) + "|" + _norm(prenom)
        if cle in vus:
            avert.append(f"Doublon possible : {prenom} {nom}.")
        vus.add(cle)
        propre = {
            "nom": nom, "prenom": prenom,
            "telephone": (inv.get("telephone") or "").strip(),
            "cote": (inv.get("cote") or "").strip(),
            "accompagnants": inv.get("accompagnants") or [],
        }
        # Source « carnet » (reprise d'un événement précédent, cf. carnet.py) :
        # on laisse passer le seul fait qui vaille — l'invité a-t-il franchi la
        # porte ? L'écran de confirmation l'affiche ; il ne note personne.
        # Absent des imports fichier : un Excel ne sait pas qui est venu.
        if "venu" in inv:
            propre["venu"] = bool(inv["venu"])
        propres.append(propre)
    total_personnes = sum(1 + len(i["accompagnants"]) for i in propres)
    stats = {
        "invites_principaux": len(propres),
        "total_personnes": total_personnes,
        "lignes_ignorees": len(invites) - len(propres),
    }
    return {"invites": propres, "avertissements": avert, "stats": stats}
