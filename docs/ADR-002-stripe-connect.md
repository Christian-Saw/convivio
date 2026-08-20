# ADR-002 — Cagnotte multi-tenant via Stripe Connect (ARCH-04)

**Statut : accepté, implémentation différée.**
**Déclencheur : avant toute promotion active de la fonction cagnotte, ou dès qu'un volume mensuel > quelques centaines d'euros transite.**

## Contexte
La cagnotte encaisse aujourd'hui sur le compte Stripe de la plateforme.
Reverser manuellement expose à des risques : réglementaire (statut
d'intermédiaire en services de paiement), fiscal (revenus qui ne sont pas
à nous), et opérationnel (litiges/remboursements).

## Décision
**Stripe Connect (comptes Express)** :
- L'organisateur crée son compte Express (onboarding Stripe hébergé, KYC géré par Stripe).
- Les contributions partent en `destination charge` vers son compte, avec
  `application_fee_amount` pour notre commission.
- CinetPay : vérifier l'offre marketplace équivalente pour XOF ; sinon
  reversement contractuel documenté (à valider juridiquement, cf. LEG-01).

## Conséquences
- Nouveau parcours « Connecter mon compte de paiement » côté organisateur.
- La cagnotte reste désactivable tant que l'organisateur n'a pas terminé le KYC.
- Les fonds ne transitent plus par notre bilan : risque réglementaire éteint.
