"""
L'expédition — savoir si on peut livrer AVANT d'encaisser.

Le défaut que ce module répare
-------------------------------
Le squelette d'origine envoyait à Gelato une commande sans adresse : un nom,
rien d'autre. Un commentaire disait « champ à compléter au branchement réel ».
Tant qu'aucune clé API n'existait, le verrou de `get_print_provider()` rendait
la chose inoffensive — la caisse refusait avant le paiement.

Le jour où la clé est arrivée, ce verrou est tombé et le chemin incomplet s'est
retrouvé exposé : le client payait, la commande partait sans adresse, Gelato la
refusait, l'exception était avalée, le statut restait « payé ». Argent encaissé,
rien d'imprimé, personne prévenu.

Le principe
-----------
**On n'encaisse jamais ce qu'on ne sait pas livrer.** Concrètement : l'adresse
est demandée d'abord, un devis d'expédition réel est obtenu pour CE pays, et le
paiement n'est initié que si un transporteur a répondu. Si personne ne dessert
la destination, on le dit avant de débiter, pas après.

Ce n'est pas de la prudence excessive. La clientèle de Convivio, ce sont des
familles de la diaspora qui offrent à des proches restés au pays : Ouagadougou,
Abidjan, Dakar. La destination lointaine est le cas COURANT. Un produit
physique conçu pour le Canada uniquement se serait cassé sur son usage
principal, en silence, une commande à la fois.

Ce que ce module ne fait pas
-----------------------------
Il ne choisit pas à la place du client entre rapide et économique — il retient
la méthode la moins chère, parce que c'est celle sur laquelle la marge a été
calculée. Proposer le choix supposerait de facturer le surcoût, donc un prix
variable : un autre produit, une autre décision.
"""

import logging

import config

log = logging.getLogger(__name__)

# Champs sans lesquels aucun transporteur ne peut rien faire. `dest_region`
# (état/province) n'en fait pas partie : beaucoup de pays n'en ont pas, et
# l'exiger bloquerait des adresses parfaitement valides.
OBLIGATOIRES = ("dest_nom", "dest_ligne1", "dest_ville", "dest_pays")


class AdresseIncomplete(ValueError):
    """L'adresse fournie ne permet pas de tenter une expédition."""


class DestinationNonDesservie(RuntimeError):
    """Aucun transporteur ne dessert cette destination pour ce produit."""


def normaliser(brut):
    """Nettoie l'adresse reçue du client. Lève AdresseIncomplete si inutilisable.

    On ne « corrige » rien et on ne devine rien : un code postal absent reste
    absent. Deviner une adresse, c'est fabriquer un colis perdu dont personne
    ne comprendra la cause.
    """
    brut = brut or {}
    # Le pays se valide AVANT toute troncature, et c'est loin d'être un détail.
    # Tronquer d'abord à deux lettres transforme silencieusement un code à
    # trois lettres en un code à deux lettres valide mais FAUX : « AUT »
    # (Autriche) devient « AU » (Australie), « CAN » reste « CA » par chance,
    # « BFA » devient « BF » par chance aussi. Un colis parti sur le mauvais
    # continent, sans le moindre message d'erreur. On exige exactement deux
    # lettres, et on refuse le reste.
    pays = str(brut.get("pays") or "").strip().upper()
    if not pays.isalpha() or len(pays) != 2:
        raise AdresseIncomplete("pays (code ISO à 2 lettres attendu)")

    adr = {
        "dest_nom": str(brut.get("nom") or "").strip()[:120],
        "dest_ligne1": str(brut.get("ligne1") or "").strip()[:160],
        "dest_ligne2": str(brut.get("ligne2") or "").strip()[:160],
        "dest_ville": str(brut.get("ville") or "").strip()[:80],
        "dest_region": str(brut.get("region") or "").strip()[:80],
        "dest_code_postal": str(brut.get("code_postal") or "").strip()[:20],
        "dest_pays": pays,
        "dest_email": str(brut.get("email") or "").strip()[:160],
        "dest_telephone": str(brut.get("telephone") or "").strip()[:40],
    }
    manquants = [c for c in OBLIGATOIRES if not adr[c]]
    if manquants:
        raise AdresseIncomplete(", ".join(c.replace("dest_", "") for c in manquants))
    return adr


def _destinataire_gelato(adr):
    """Traduit notre adresse vers le format attendu par Gelato."""
    nom = adr["dest_nom"].split()
    return {
        "firstName": nom[0] if nom else adr["dest_nom"],
        "lastName": " ".join(nom[1:]) or (nom[0] if nom else ""),
        "addressLine1": adr["dest_ligne1"],
        "addressLine2": adr["dest_ligne2"],
        "city": adr["dest_ville"],
        "state": adr["dest_region"],
        "postCode": adr["dest_code_postal"],
        "country": adr["dest_pays"],
        "email": adr["dest_email"] or config.ADMIN_EMAIL,
        "phone": adr["dest_telephone"],
    }


def devis(adr, produit_uid, devise, nb_pages, pdf_url):
    """Interroge l'imprimeur : peut-on livrer là, et à quel prix ?

    Retourne {"uid", "nom", "cout", "devise"} pour la méthode la MOINS CHÈRE,
    celle sur laquelle la marge a été calculée.

    Lève DestinationNonDesservie si aucune méthode ne revient — c'est le cas
    qu'on veut attraper AVANT le paiement.
    """
    import requests

    if not config.GELATO_API_KEY:
        raise DestinationNonDesservie("aucun imprimeur configuré")

    corps = {
        "orderReferenceId": "devis-checkout",
        "customerReferenceId": "convivio",
        "currency": devise,
        "recipient": _destinataire_gelato(adr),
        "products": [{
            "itemReferenceId": "livre-1",
            "productUid": produit_uid,
            "pageCount": nb_pages,
            "quantity": 1,
            "files": [{"type": "default", "url": pdf_url}],
        }],
    }
    entetes = {"X-API-KEY": config.GELATO_API_KEY,
               "Content-Type": "application/json"}
    url = "https://order.gelatoapis.com/v4/orders:quote"
    r = requests.post(url, json=corps, headers=entetes, timeout=45)
    if r.status_code >= 300:
        # Certains comptes attendent "items" plutôt que "products" (même repli
        # que devis_gelato.py, constaté sur le compte réel).
        corps["items"] = corps.pop("products")
        r = requests.post(url, json=corps, headers=entetes, timeout=45)
    if r.status_code >= 300:
        raise DestinationNonDesservie(
            f"l'imprimeur a refusé le devis ({r.status_code})")

    data = r.json()
    methodes = []
    for q in data.get("quotes", data.get("data", [])):
        for m in q.get("shipmentMethods", q.get("shippingMethods", [])):
            prix = m.get("price") or (m.get("priceSummary") or {}).get("total")
            uid = m.get("shipmentMethodUid") or m.get("uid") or ""
            if isinstance(prix, (int, float)):
                methodes.append({
                    "uid": uid,
                    "nom": (m.get("name") or m.get("shipmentMethodName") or "—")[:80],
                    "cout": float(prix),
                    "devise": m.get("currency", devise),
                })
    if not methodes:
        raise DestinationNonDesservie(
            f"aucun transporteur ne dessert {adr['dest_pays']}")
    return min(methodes, key=lambda m: m["cout"])


def marge_restante(prix_vente, cout_production, cout_expedition, devise):
    """Ce qui reste après avoir tout payé. Négatif = on vend à perte.

    Les frais du processeur viennent de config (source unique, partagée avec
    frais.py et devis_gelato.py) : un taux recopié ici deviendrait faux sans
    que rien ne le signale.
    """
    dev = (devise or "").upper()
    pct = config.FRAIS_POURCENT.get(dev, config.FRAIS_POURCENT["_defaut"])
    fixe = config.FRAIS_FIXE.get(dev, config.FRAIS_FIXE["_defaut"])
    frais = prix_vente * pct + fixe
    sav = (cout_production + cout_expedition) * 0.04
    return prix_vente - cout_production - cout_expedition - frais - sav
