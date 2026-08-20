"""
Les garde-fous du livre photo : ne jamais encaisser ce qu'on ne sait pas livrer.

Ce que ces tests protègent
---------------------------
Le 2026-08-04, l'arrivée de la clé Gelato a levé le verrou qui rendait un
chemin incomplet inoffensif. `creer_commande` envoyait un destinataire réduit
à un nom, sans adresse. Séquence complète : le client paie, l'imprimeur refuse,
l'exception est avalée par un `except Exception`, le statut reste « payé ».
Argent encaissé, rien d'imprimé, aucune alerte. Aucune commande n'a été
touchée — la table était vide — mais la conception le permettait.

Chaque test ci-dessous correspond à une marche de cet escalier.
"""

import pytest

import config
import expedition


# ---------------------------------------------------------------------------
# Le code pays : le défaut le plus discret de toute cette série
# ---------------------------------------------------------------------------
def test_code_pays_a_trois_lettres_est_refuse():
    """« AUT » ne doit JAMAIS devenir « AU ».

    La première version tronquait à deux caractères AVANT de valider. Un code
    ISO à trois lettres devenait donc un code à deux lettres syntaxiquement
    valide mais faux : « AUT » (Autriche) → « AU » (Australie). Le colis part
    sur le mauvais continent et rien, nulle part, ne signale l'erreur — ni au
    client, ni à l'imprimeur, ni dans les journaux.

    C'est le pire genre de défaut : celui qui produit une valeur plausible.
    """
    with pytest.raises(expedition.AdresseIncomplete):
        expedition.normaliser({"nom": "Hans Muller", "ligne1": "Ringstrasse 1",
                               "ville": "Vienne", "pays": "AUT"})


@pytest.mark.parametrize("pays", ["BFA", "F", "1A", "", "CANADA", "c"])
def test_codes_pays_invalides_refuses(pays):
    with pytest.raises(expedition.AdresseIncomplete):
        expedition.normaliser({"nom": "X", "ligne1": "Y", "ville": "Z", "pays": pays})


@pytest.mark.parametrize("saisi,attendu", [("bf", "BF"), ("CA", "CA"), (" fr ", "FR")])
def test_codes_pays_valides_normalises(saisi, attendu):
    adr = expedition.normaliser({"nom": "Awa Traore", "ligne1": "Secteur 15",
                                 "ville": "Ouagadougou", "pays": saisi})
    assert adr["dest_pays"] == attendu


# ---------------------------------------------------------------------------
# Ce qui est obligatoire, et ce qui ne doit surtout pas l'être
# ---------------------------------------------------------------------------
def test_adresse_sans_code_postal_est_acceptee():
    """Beaucoup d'adresses en Afrique de l'Ouest n'ont pas de code postal.

    Exiger un code postal — réflexe nord-américain — reviendrait à rendre le
    produit incommandable pour une partie de la clientèle visée. Ce serait un
    défaut de conception déguisé en validation rigoureuse.
    """
    adr = expedition.normaliser({
        "nom": "Awa Traore", "ligne1": "Secteur 15, rue 12.34",
        "ville": "Ouagadougou", "pays": "BF", "telephone": "+22670000000"})
    assert adr["dest_code_postal"] == ""
    assert adr["dest_region"] == ""


@pytest.mark.parametrize("absent", ["nom", "ligne1", "ville"])
def test_champs_indispensables(absent):
    base = {"nom": "Awa", "ligne1": "rue 12", "ville": "Ouaga", "pays": "BF"}
    base.pop(absent)
    with pytest.raises(expedition.AdresseIncomplete) as e:
        expedition.normaliser(base)
    assert absent in str(e.value)


def test_rien_n_est_devine():
    """On ne complète jamais une adresse partielle.

    Deviner, c'est fabriquer un colis perdu dont personne ne comprendra la
    cause six semaines plus tard.
    """
    adr = expedition.normaliser({"nom": "Awa Traore", "ligne1": "rue 12",
                                 "ville": "Ouaga", "pays": "BF"})
    assert adr["dest_ligne2"] == ""
    assert adr["dest_email"] == ""


# ---------------------------------------------------------------------------
# La marge : refuser une commande vaut mieux que la subir
# ---------------------------------------------------------------------------
def test_marge_positive_sur_la_destination_de_reference():
    """Canada, la destination du devis réel : 89 $ − 24,31 − 9,23 − frais − SAV."""
    reste = expedition.marge_restante(89.0, 24.31, 9.23, "CAD")
    assert reste > 25, f"marge tombée à {reste:.2f} — le produit n'est plus viable"


def test_marge_negative_quand_l_expedition_devore_tout():
    """Une expédition lointaine peut coûter plus que le bénéfice.

    Le checkout doit refuser AVANT d'encaisser. Vendre à perte par accident,
    une commande à la fois, ne se voit dans aucun tableau de bord.
    """
    assert expedition.marge_restante(89.0, 24.31, 60.0, "CAD") < 0


def test_les_frais_viennent_de_config_pas_d_un_taux_recopie():
    """Un taux écrit en dur ici deviendrait faux sans que rien ne le signale.

    C'est exactement ce qui s'était produit dans devis_gelato.py, qui calculait
    la marge sur la grille publique Stripe (2,9 %) alors que le relevé réel
    donne ~3,3 %.
    """
    avant = config.FRAIS_POURCENT["CAD"]
    try:
        config.FRAIS_POURCENT["CAD"] = 0.50   # taux absurde, volontairement
        reste = expedition.marge_restante(89.0, 24.31, 9.23, "CAD")
        assert reste < 20, "la fonction ignore config.FRAIS_POURCENT"
    finally:
        config.FRAIS_POURCENT["CAD"] = avant


# ---------------------------------------------------------------------------
# Le dernier rempart, côté imprimeur
# ---------------------------------------------------------------------------
def test_creer_commande_refuse_une_commande_sans_adresse():
    """Le refus doit venir de NOUS, avec un message vrai.

    À ce stade le client est déjà débité. Laisser Gelato refuser produirait
    une erreur opaque ; refuser ici nomme la cause exacte.
    """
    import print_provider
    fournisseur = print_provider.GelatoPrintProvider(api_key="factice")
    with pytest.raises(RuntimeError) as e:
        fournisseur.creer_commande({
            "ref": "LIV-TEST", "devise": "CAD", "pdf_url": "https://x/pdf",
            "destinataire": {"firstName": "Awa"},   # ni rue ni pays
        })
    assert "adresse" in str(e.value).lower()


def test_devis_sans_cle_ne_pretend_pas_desservir():
    """Sans imprimeur configuré, la réponse est « non desservi », pas un prix."""
    avant = config.GELATO_API_KEY
    try:
        config.GELATO_API_KEY = ""
        with pytest.raises(expedition.DestinationNonDesservie):
            expedition.devis({"dest_nom": "A", "dest_ligne1": "B",
                              "dest_ville": "C", "dest_region": "",
                              "dest_code_postal": "", "dest_pays": "CA",
                              "dest_email": "", "dest_telephone": ""},
                             "uid", "CAD", 51, "https://x/pdf")
    finally:
        config.GELATO_API_KEY = avant
