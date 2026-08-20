"""
Migration des donnees de l'ancien systeme mono-evenement (SQLite
data/mariage.db) vers le nouveau schema multi-tenant.

Usage :
    DATABASE_URL=postgresql://...  \
    python migrate_sqlite_to_pg.py \
        --sqlite ../data/mariage.db \
        --email proprietaire@example.com \
        --mot-de-passe "motdepasse" \
        --nom-marie YVES --nom-mariee LAURENTIA

Cree (si besoin) un compte, un evenement, et y importe les invites et
arrivees de l'ancienne base. La cle HMAC d'origine peut etre reprise
via --cle-hmac pour que les QR deja distribues restent valides.
"""

import argparse
import json
import sqlite3

from sqlalchemy import select

import config
from db import get_session, init_db
from models import Compte, Evenement, Invite, Arrivee
import security as sec


def migrer(args):
    init_db()
    s = get_session()

    compte = s.scalar(select(Compte).where(Compte.email == args.email.lower()))
    if not compte:
        compte = Compte(
            email=args.email.lower(),
            mot_de_passe_hash=sec.hacher_mot_de_passe(args.mot_de_passe),
            nom=args.nom or "",
            type="particulier",
        )
        s.add(compte)
        s.flush()
        print(f"Compte cree : {compte.email}")

    ev = Evenement(
        compte_id=compte.id,
        nom_marie=args.nom_marie,
        nom_mariee=args.nom_mariee,
        date_ceremonie=args.date or "",
        cle_hmac=args.cle_hmac or config.cle_hmac_nouvelle(),
        pin_orga=args.pin or "0000",
        plan="prestige",
        statut_paiement="paye",
        quota_invites=config.TARIFS["prestige"]["quota_invites"],
    )
    s.add(ev)
    s.flush()
    print(f"Evenement cree : {ev.id}")

    src = sqlite3.connect(args.sqlite)
    src.row_factory = sqlite3.Row

    nb_inv = 0
    code_to_id = {}
    for row in src.execute("SELECT * FROM invites"):
        acc = row["accompagnants"] if "accompagnants" in row.keys() else "[]"
        try:
            acc_list = json.loads(acc) if isinstance(acc, str) else (acc or [])
        except json.JSONDecodeError:
            acc_list = []
        inv = Invite(
            evenement_id=ev.id,
            code=row["code"],
            nom=row["nom"],
            prenom=row["prenom"] if "prenom" in row.keys() else "",
            cote=row["cote"] if "cote" in row.keys() else "",
            telephone=row["telephone"] if "telephone" in row.keys() else "",
            statut=row["statut"] if "statut" in row.keys() else "en_attente",
            accompagnants=json.dumps(acc_list, ensure_ascii=False),
        )
        s.add(inv)
        s.flush()
        code_to_id[row["code"]] = inv.id
        nb_inv += 1

    nb_arr = 0
    try:
        for row in src.execute("SELECT * FROM arrivees"):
            inv_id = code_to_id.get(row["code"])
            if inv_id:
                s.add(Arrivee(
                    evenement_id=ev.id, invite_id=inv_id,
                    heure_arrivee=row["heure_arrivee"] if "heure_arrivee" in row.keys() else "",
                ))
                nb_arr += 1
    except sqlite3.OperationalError:
        pass  # table arrivees absente

    s.commit()
    src.close()
    print(f"Migration terminee : {nb_inv} invites, {nb_arr} arrivees.")
    print(f"Cle HMAC de l'evenement : {ev.cle_hmac}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sqlite", required=True)
    ap.add_argument("--email", required=True)
    ap.add_argument("--mot-de-passe", dest="mot_de_passe", required=True)
    ap.add_argument("--nom", default="")
    ap.add_argument("--nom-marie", dest="nom_marie", default="")
    ap.add_argument("--nom-mariee", dest="nom_mariee", default="")
    ap.add_argument("--date", default="")
    ap.add_argument("--pin", default="0000")
    ap.add_argument("--cle-hmac", dest="cle_hmac", default="",
                    help="Reprendre la cle d'origine pour garder les QR deja distribues valides")
    migrer(ap.parse_args())
