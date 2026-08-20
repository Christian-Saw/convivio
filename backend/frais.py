"""
Frais de transaction — qui les paie, et combien exactement.

Le problème réel
----------------
La cagnotte encaissait sur le compte Stripe de la plateforme, et l'interface
annonçait aux mariés le montant BRUT. Stripe prélevait ses frais avant que
l'argent n'arrive, mais le reversement se faisait sur le brut : la plateforme
comblait la différence de sa poche, à chaque contribution.

Ce n'est pas anecdotique, parce que les frais ont une **part fixe** qui écrase
les petits dons. Sur 2 000 $ collectés :

    16 dons de 125 $  ->  ~63 $ de frais  (3,1 %)
    40 dons de  50 $  ->  ~70 $           (3,5 %)
   100 dons de  20 $  ->  ~88 $           (4,4 %)
   200 dons de  10 $  -> ~118 $           (5,9 %)

Or dans nos mariages, ce sont rarement seize personnes qui donnent 125 $ —
c'est cent personnes qui donnent vingt. **Le cas où la plateforme perdait le
plus était le cas d'usage principal.**

Deux politiques, au choix de l'organisateur
--------------------------------------------
`frais_donateur=True` (défaut) — le donateur couvre les frais. Il saisit ce que
    les mariés reçoivent (125 $), il paie 129,04 $. Les mariés touchent le
    compte rond. C'est ce que font Leetchi et GoFundMe, et c'est cohérent avec
    le geste : on donne une somme aux mariés, pas à un prestataire.

`frais_donateur=False` — les frais sont déduits. Le donateur paie 125 $, les
    mariés reçoivent 121,08 $, et l'écran le DIT. Moins agréable, mais
    parfaitement honnête.

Dans les deux cas la plateforme est **neutre** : elle ne gagne ni ne perd rien.

Zéro commission — pour l'instant
---------------------------------
`COMMISSION_POURCENT` existe et vaut 0. L'architecture sait la porter, mais on
ne prélève rien : c'est un argument de vente face aux cagnottes qui se servent,
et on ne justifie pas une commission avant d'avoir des preuves d'usage. Le jour
où elle passe au-dessus de zéro, elle doit apparaître **en toutes lettres** dans
l'écran du donateur — une commission cachée finit toujours par se découvrir.

⚠ Les taux ne sont PAS une vérité universelle
----------------------------------------------
Ils dépendent du contrat, du pays, du type de carte (une carte internationale
coûte plus cher qu'une carte domestique) et du fournisseur. Les valeurs par
défaut ci-dessous sont celles du tarif Stripe canadien standard — **à vérifier
sur un vrai relevé avant de s'y fier.** Elles sont toutes surchargeables par
variable d'environnement, précisément pour qu'on n'ait jamais à toucher au code
pour corriger un chiffre.

Et une limite à dire franchement : on ne peut pas connaître à l'avance le type
de carte du donateur. Une carte étrangère coûtera plus que le taux configuré,
et la différence restera à la charge de la plateforme. C'est borné et petit,
mais ce n'est pas zéro.
"""

import math

import config


def taux(devise=None):
    """(pourcentage, part fixe) pour une devise. Jamais en dur dans le code."""
    dev = (devise or config.DEVISE).upper()
    pct = config.FRAIS_POURCENT.get(dev, config.FRAIS_POURCENT.get("_defaut", 0.0))
    fixe = config.FRAIS_FIXE.get(dev, config.FRAIS_FIXE.get("_defaut", 0.0))
    return float(pct), float(fixe)


def _arrondir(valeur, devise):
    """Arrondi AU SUPÉRIEUR, à la précision de la devise.

    Toujours vers le haut : un arrondi vers le bas ferait perdre des centimes
    à la plateforme sur chaque transaction, ce qui est exactement le problème
    qu'on répare. Un centime de trop pour le donateur ne se voit pas ; un
    centime manquant, multiplié par des milliers, se voit très bien.
    """
    if devise.upper() in config.DEVISES_ZERO_DECIMALE:
        return float(math.ceil(valeur))
    return math.ceil(valeur * 100) / 100.0


def decompte(montant_saisi, devise=None, frais_donateur=True):
    """Le décompte complet d'une contribution. Calculé CÔTÉ SERVEUR, toujours.

    `montant_saisi` a un sens différent selon la politique :
      - frais_donateur=True  : ce que les mariés doivent RECEVOIR ;
      - frais_donateur=False : ce que le donateur PAIE.

    Retourne un dict :
      {"paye": ce qui est débité, "net": ce qui revient aux mariés,
       "frais": la différence, "commission": notre part (0 aujourd'hui),
       "devise": ..., "frais_donateur": ...}

    Invariant vérifié par les tests : `paye == net + frais + commission`
    (à l'arrondi de la devise près).
    """
    dev = (devise or config.DEVISE).upper()
    pct, fixe = taux(dev)
    commission_pct = float(getattr(config, "COMMISSION_POURCENT", 0.0) or 0.0)
    saisi = float(montant_saisi or 0)

    if frais_donateur:
        # On cherche le montant à débiter C tel qu'après frais il reste
        # exactement `saisi` aux mariés :
        #     C - (C*pct + fixe) - C*commission = saisi
        #     C * (1 - pct - commission) = saisi + fixe
        diviseur = 1.0 - pct - commission_pct
        if diviseur <= 0:
            # Configuration absurde (frais >= 100 %) : on refuse de calculer
            # plutôt que de produire un montant négatif ou infini.
            raise ValueError("Taux de frais invalide : la somme dépasse 100 %.")
        paye = _arrondir((saisi + fixe) / diviseur, dev)
        net = saisi
    else:
        paye = _arrondir(saisi, dev)
        net = None  # calculé ci-dessous, après les frais réels

    frais = _arrondir(paye * pct + fixe, dev)
    commission = _arrondir(paye * commission_pct, dev) if commission_pct else 0.0

    if net is None:
        net = round(paye - frais - commission, 2)
        if dev in config.DEVISES_ZERO_DECIMALE:
            # On arrondit le NET vers le bas ici : le reliquat reste du côté
            # des frais, jamais à la charge de la plateforme.
            net = float(math.floor(net))

    return {
        "paye": paye,
        "net": max(0.0, net),
        "frais": frais,
        "commission": commission,
        "devise": dev,
        "frais_donateur": bool(frais_donateur),
    }


def minimum(devise=None, frais_donateur=True):
    """Montant minimal acceptable, pour que le net reste positif et sensé.

    Sans ce garde-fou, un don de 1 $ avec frais déduits laisserait 0,67 $ aux
    mariés — un décompte que personne n'a envie de lire, et une transaction qui
    coûte plus cher qu'elle ne rapporte à qui que ce soit.
    """
    dev = (devise or config.DEVISE).upper()
    plancher = 1000 if dev in config.DEVISES_ZERO_DECIMALE else 5
    if frais_donateur:
        return plancher
    # Frais déduits : il faut au moins de quoi couvrir la part fixe, plus une
    # marge pour que le net ne soit pas ridicule.
    _, fixe = taux(dev)
    return max(plancher, _arrondir(fixe * 5, dev))
