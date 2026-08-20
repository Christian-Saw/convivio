"""
Devis Gelato — coût réel de production d'un livre photo (E5 / ADR-003).

But : remplacer les deux hypothèses du modèle de marge (coût par page,
prix de base) par les chiffres réels de l'API Gelato, pour trancher le
go/no-go du livre sur des faits.

Sécurité : la clé est lue depuis le .env du projet et n'est JAMAIS affichée.

Usage :  cd backend && python devis_gelato.py [--pays CA --devise CAD --pages 60]
"""

import argparse
import json
import os
import sys

import requests

CATALOG_BASE = "https://product.gelatoapis.com/v3"
ORDER_BASE = "https://order.gelatoapis.com/v4"

# Adresse de test réaliste (Montréal, QC) — sert au devis d'expédition.
DESTINATAIRE_QC = {
    "country": "CA", "firstName": "Test", "lastName": "Convivio",
    "addressLine1": "275 Rue Notre-Dame Est", "city": "Montréal",
    "state": "QC", "postCode": "H2Y1C6", "email": "devis@convivio.app",
    "phone": "+15140000000",
}
# PDF factice bien formé (le devis ne rend pas le fichier, il valide l'URL).
PDF_FACTICE = "https://www.gelato.com/sample.pdf"


def lire_cle_env():
    """Lit GELATO_API_KEY depuis l'environnement ou le .env du projet."""
    cle = os.environ.get("GELATO_API_KEY", "")
    if cle:
        return cle
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    try:
        with open(env_path, encoding="utf-8") as f:
            for ligne in f:
                ligne = ligne.strip()
                if ligne.startswith("GELATO_API_KEY="):
                    return ligne.split("=", 1)[1].strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return ""


def _entetes(cle):
    return {"X-API-KEY": cle, "Content-Type": "application/json"}


def trouver_catalogue_photobook(cle):
    """Retourne l'uid du catalogue des livres photo, ou None."""
    r = requests.get(f"{CATALOG_BASE}/catalogs", headers=_entetes(cle), timeout=30)
    r.raise_for_status()
    catalogues = r.json().get("data", r.json() if isinstance(r.json(), list) else [])
    for c in catalogues:
        uid = (c.get("catalogUid") or c.get("uid") or "")
        titre = (c.get("title") or "").lower()
        if "photo" in uid.lower() and "book" in uid.lower():
            return uid
        if "photo book" in titre or "photobook" in titre:
            return uid
    # Repli : afficher tout pour diagnostic
    print("Catalogues disponibles :", [c.get("catalogUid") or c.get("uid") for c in catalogues])
    return None


def chercher_produits(cle, catalog_uid, limite=20):
    """Cherche des produits (livres reliés) dans le catalogue."""
    r = requests.post(
        f"{CATALOG_BASE}/catalogs/{catalog_uid}/products:search",
        headers=_entetes(cle), json={"limit": limite}, timeout=30)
    r.raise_for_status()
    return r.json().get("products", r.json().get("data", []))


def prix_produit(cle, product_uid, pays, devise, pages):
    """Prix de production (hors expédition) pour toutes les quantités."""
    params = {"country": pays, "currency": devise, "pageCount": pages}
    r = requests.get(f"{CATALOG_BASE}/products/{product_uid}/prices",
                     headers=_entetes(cle), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def devis_expedition(cle, product_uid, pays, devise, pages):
    """Devis complet (production + expédition) via l'endpoint order quote.

    Retourne la liste des méthodes d'expédition avec leur prix, ou lève.
    """
    corps = {
        "orderReferenceId": "devis-convivio",
        "customerReferenceId": "convivio",
        "currency": devise,
        "recipient": DESTINATAIRE_QC,
        "products": [{
            "itemReferenceId": "livre-1",
            "productUid": product_uid,
            "pageCount": pages,
            "quantity": 1,
            "files": [{"type": "default", "url": PDF_FACTICE}],
        }],
    }
    r = requests.post(f"{ORDER_BASE}/orders:quote", headers=_entetes(cle),
                      json=corps, timeout=45)
    if r.status_code >= 300:
        # Repli : certains comptes veulent "items" plutôt que "products".
        corps["items"] = corps.pop("products")
        r = requests.post(f"{ORDER_BASE}/orders:quote", headers=_entetes(cle),
                          json=corps, timeout=45)
    r.raise_for_status()
    data = r.json()
    methodes = []
    for q in data.get("quotes", data.get("data", [])):
        for m in q.get("shipmentMethods", q.get("shippingMethods", [])):
            prix = m.get("price") or (m.get("priceSummary") or {}).get("total")
            methodes.append({
                "nom": m.get("name") or m.get("shipmentMethodName") or "—",
                "prix": prix,
                "devise": m.get("currency", devise),
                "jours": m.get("minDeliveryDays"),
            })
    return methodes, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pays", default="CA")
    ap.add_argument("--devise", default="CAD")
    ap.add_argument("--pages", type=int, default=60)
    args = ap.parse_args()

    cle = lire_cle_env()
    if not cle:
        print("ERREUR : GELATO_API_KEY introuvable (ni env, ni .env).")
        sys.exit(1)
    print(f"Clé chargée (…{cle[-4:]}). Interrogation de Gelato — pays={args.pays} "
          f"devise={args.devise} pages={args.pages}\n")

    try:
        catalog_uid = trouver_catalogue_photobook(cle)
        if not catalog_uid:
            print("Catalogue livre photo introuvable automatiquement — voir la liste ci-dessus.")
            sys.exit(2)
        print(f"Catalogue : {catalog_uid}")

        produits = chercher_produits(cle, catalog_uid)
        print(f"{len(produits)} produits trouvés dans ce catalogue.\n")
        # On garde les reliés (hardcover) si l'attribut est présent ; sinon tout.
        candidats = []
        for p in produits:
            uid = p.get("productUid") or p.get("uid") or ""
            attrs = json.dumps(p.get("attributes", p), ensure_ascii=False).lower()
            relie = "hardcover" in attrs or "hard" in attrs
            candidats.append((uid, relie, attrs[:120]))
        for uid, relie, apercu in candidats[:12]:
            print(f"  [{'relié' if relie else '—    '}] {uid}")

        # On cible les formats CARRÉS reliés (20×20 et 28×28 cm) — les plus
        # proches de notre « 21×21 » (qui n'existe pas au catalogue Gelato).
        carres = [u for u, _, _ in candidats
                  if ("200x200" in u or "280x280" in u)]
        if not carres:
            carres = [candidats[0][0]] if candidats else []
        if not carres:
            print("\nAucun produit exploitable retourné.")
            sys.exit(3)

        for cible in carres:
            fmt = "20×20 cm (8×8\")" if "200x200" in cible else \
                  "28×28 cm (11×11\")" if "280x280" in cible else "?"
            print(f"\n>>> Devis {fmt} — {cible[:60]}…")
            prix = prix_produit(cle, cible, args.pays, args.devise, args.pages)
            lignes = prix if isinstance(prix, list) else prix.get("data", [])
            if not lignes:
                print("   Réponse brute :", json.dumps(prix, ensure_ascii=False)[:300])
                continue
            # Prix pour la quantité 1 (ce qui nous intéresse : 1 livre / événement).
            unite = min(lignes, key=lambda l: l.get("quantity", 999)) if lignes else None
            for l in sorted(lignes, key=lambda x: x.get("quantity", 0))[:3]:
                q = l.get("quantity")
                montant = l.get("price", l.get("amount"))
                dev = l.get("currency", args.devise)
                print(f"   Quantité {q:>3} : {montant} {dev}  ({args.pages} pages, production seule)")
        # --- Marge complète : on prend le 20×20 (8×8), format retenu ---
        cible_20 = next((u for u in carres if "200x200" in u), carres[0])
        prod = prix_produit(cle, cible_20, args.pays, args.devise, args.pages)
        lignes = prod if isinstance(prod, list) else prod.get("data", [])
        cout_prod = next((l.get("price", l.get("amount"))
                          for l in lignes if l.get("quantity") == 1), None)

        print("\n" + "=" * 58)
        print("  MARGE COMPLÈTE — livre 20×20 cm, format retenu")
        print("=" * 58)
        try:
            methodes, _ = devis_expedition(cle, cible_20, args.pays, args.devise, args.pages)
            methodes = [m for m in methodes if isinstance(m.get("prix"), (int, float))]
            expedition = min((m["prix"] for m in methodes), default=None)
            print(f"  Méthodes d'expédition trouvées : {len(methodes)}")
            for m in sorted(methodes, key=lambda x: x["prix"])[:4]:
                print(f"    - {m['nom']:<28} {m['prix']:.2f} {m['devise']}"
                      f"  (~{m['jours']} j)" if m.get("jours") else
                      f"    - {m['nom']:<28} {m['prix']:.2f} {m['devise']}")
        except requests.HTTPError as e:
            expedition = None
            corps = e.response.text[:300] if e.response is not None else str(e)
            print(f"  Expédition : devis indisponible ({e.response.status_code if e.response else '?'}) — {corps}")

        prix_vente = None
        try:
            import config as _cfg
            prix_vente = _cfg.LIVRE_PRIX.get(args.devise.upper())
        except Exception:
            pass
        prix_vente = prix_vente or 89

        print(f"\n  Prix de vente           : {prix_vente:.2f} {args.devise}")
        print(f"  Production (60 p.)      : {cout_prod:.2f} {args.devise}" if cout_prod else
              "  Production              : indisponible")
        if expedition is not None and cout_prod is not None:
            # Les frais du processeur viennent de config (source unique,
            # partagée avec frais.py), JAMAIS d'un taux écrit ici. Le 2,9 %
            # + 0,30 qui figurait en dur est le taux de la grille publique :
            # un relevé réel a donné ~3,3 %, l'écart venant des cartes
            # étrangères et de la conversion de devise — le cas normal pour
            # cette clientèle. Un devis calculé sur la grille surestime la
            # marge de plusieurs points et fait dire GO à un produit à perte.
            try:
                import config as _c
                dev = args.devise.upper()
                pct = _c.FRAIS_POURCENT.get(dev, _c.FRAIS_POURCENT["_defaut"])
                fixe = _c.FRAIS_FIXE.get(dev, _c.FRAIS_FIXE["_defaut"])
            except Exception:
                pct, fixe = 0.029, 0.30
            stripe = prix_vente * pct + fixe
            partenaire = cout_prod + expedition
            sav = partenaire * 0.04
            marge = prix_vente - partenaire - stripe - sav
            print(f"  Expédition (moins chère): {expedition:.2f} {args.devise}")
            print(f"  Frais Stripe ({pct * 100:.1f}%+{fixe:.2f}) : {stripe:.2f} {args.devise}")
            print(f"  Provision SAV (4%)      : {sav:.2f} {args.devise}")
            print("  " + "-" * 40)
            print(f"  MARGE NETTE PAR LIVRE   : {marge:.2f} {args.devise}  "
                  f"({marge / prix_vente * 100:.0f} %)")
            verdict = "GO" if (marge >= 25 and marge / prix_vente >= 0.35) else "A REVOIR"
            print(f"\n  Verdict (>=25 {args.devise} ET >=35%) : {verdict}")
        else:
            print("\n  (Marge nette non calculable tant que l'expédition n'est pas chiffrée.)")
        print("=" * 58)
        print("\nChiffres réels Gelato. Reporte-les dans Analyse_marge_livre_photo.xlsx.")
    except requests.HTTPError as e:
        corps = e.response.text[:400] if e.response is not None else str(e)
        print(f"Gelato a renvoyé une erreur HTTP {e.response.status_code if e.response else '?'} :")
        print(corps)
        print("\n(401/403 = clé invalide ou droits API insuffisants ; "
              "404 = endpoint/UID à ajuster.)")
        sys.exit(4)


if __name__ == "__main__":
    main()
