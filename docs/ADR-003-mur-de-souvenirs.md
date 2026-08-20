# ADR-003 — Mur de Souvenirs Permanent (Permanent Memory Wall)

**Statut : proposé — vision long terme (V2/V3).** Pas d'implémentation avant les données du pilote BIZ-01 (usage réel de la galerie sur les 10 pilotes).
**Auteur : revue architecte, 2026-07-07.**

## 1. Intention

Faire évoluer la galerie live existante en deux expériences successives pilotées par `event_status` :
- **Live Feed** (pendant l'événement) : fil chronologique inversé, apparition des photos en direct, likes/commentaires.
- **Héritage** (après l'événement) : grille masonry triée par score d'engagement + qualité, capsule temporelle monétisable (livre photo) et boucle de rétention (relance anniversaire).

Objectif business : rétention (revenir sur la galerie) + revenu additionnel (print-on-demand) sans coût d'acquisition.

## 2. Principe directeur : réutiliser la stack, ne pas en importer une nouvelle

Le brief d'origine cite Socket.io, Supabase Realtime, BullMQ, AWS EventBridge. **On ne les adopte pas.** Convivio est Flask + Postgres + Docker + Caddy + Redis, avec R2, Stripe et Brevo déjà branchés. Correspondance :

| Besoin du brief | Brique déjà présente chez Convivio |
|---|---|
| Queue / worker asynchrone | **RQ + Redis** (déjà décidé, ADR-001) |
| Scheduler / CRON (J+7, J+365) | **RQ Scheduler** (même infra) — pas d'AWS EventBridge |
| Temps réel (nouvelles photos) | **SSE (Server-Sent Events)** natif Flask — pas de WebSockets/Socket.io |
| Stockage originaux peu coûteux | **Cloudflare R2** (déjà dans `config.py`, `STORAGE_BACKEND=s3`) |
| E-mail transactionnel/campagne | **Brevo** (déjà branché) — pas de SendGrid/Resend |
| Paiement checkout | **Stripe** (flux déjà durci : PAY-01/02/03) |

Justification SSE plutôt que WebSockets : un fil de photos est un flux **unidirectionnel** (serveur → clients). SSE est plus simple à opérer derrière Caddy (HTTP/1.1 long-lived), reconnexion automatique native, aucune dépendance nouvelle. Les likes/commentaires partent en POST classiques. On ne prend WebSockets que si un vrai besoin bidirectionnel temps réel apparaît (chat live), ce qui n'est pas le cas.

## 3. Schéma de données (extension du modèle existant)

Nouvelles tables, dans l'esprit des modèles actuels (SQLAlchemy 2.0 typé, `ondelete=CASCADE`, index sur FK chaudes, migrations idempotentes) :

```
media
  id            (pk)
  evenement_id  (fk evenements, cascade, index)
  auteur_nom    (str, optionnel — invité anonyme)
  cle_raw       (str)  -- clé R2 de l'original
  phash         (str, index)  -- hash perceptuel (dédoublonnage)
  groupe_rafale (str, nullable)  -- id de cluster de photos quasi identiques
  score_qualite (float, default 0)  -- 0..1, rempli par le pipeline IA
  statut        (str)  -- 'en_traitement' | 'publie' | 'rejete' (flou/sombre/NSFW)
  largeur, hauteur (int)
  cree_le       (datetime, index)  -- tri chronologique inversé
  UNIQUE(evenement_id, phash)  -- anti-doublon strict par événement

interaction
  id, media_id (fk media, cascade, index)
  evenement_id (fk, index)
  type         (str)  -- 'like' | 'commentaire'
  auteur_nom   (str, optionnel)
  texte        (text, pour les commentaires)
  cree_le      (datetime)
  -- like : au plus 1 par (media, empreinte_visiteur) pour limiter le spam

print_order
  id, evenement_id (fk, index)
  statut        (str)  -- 'brouillon' | 'paye' | 'envoye_partenaire' | 'expedie'
  media_ids     (json)  -- les ~50 sélectionnés
  pdf_cle       (str)   -- clé R2 du PDF de mise en page
  partenaire    (str)   -- 'gelato' | 'prodigi'
  ref_partenaire(str)
  ref_paiement  (str)   -- lie au flux Paiement/Stripe existant
  cree_le, maj_le
```

Le champ `score_engagement` (likes + commentaires pondérés) est calculé à la volée ou matérialisé par un compteur sur `media` si le volume l'exige. Le tri « Héritage » = `w1 * score_engagement_normalisé + w2 * score_qualite`.

## 4. Pipeline de traitement (asynchrone, RQ)

À chaque upload, le raw part direct en R2, une ligne `media` est créée en `en_traitement`, et un job RQ est enfilé :

1. **Décodage + garde-fous** : réutilise le ré-encodage Pillow existant (déjà en place, neutralise les fichiers polyglotes/EXIF).
2. **Filtre qualité** : flou (variance du Laplacien, OpenCV, gratuit), sous-exposition (histogramme). NSFW : commencer par une **API tierce** (simple, payé à l'appel) plutôt qu'un modèle auto-hébergé ; réévaluer selon le volume.
3. **Dédoublonnage** : hash perceptuel (`imagehash`, quasi gratuit). Si distance de Hamming < seuil avec un média existant du même événement → même `groupe_rafale`, on ne garde que la meilleure en tête d'affichage.
4. **Dérivés d'image** : ne PAS stocker 3 copies. Générer `thumbnail` / `web` / `print` **à la volée via le CDN** (Cloudflare Images ou un resize-on-the-fly devant R2). On ne persiste que le raw → coût de stockage minimal.
5. **Publication** : `statut = publie`, push SSE vers les clients connectés à l'événement.

## 5. Monétisation — livre photo (J+7)

Job planifié à `event_date + 7j` :
1. Sélectionner les ~50 médias au meilleur score combiné (qualité IA + engagement).
2. Générer un **PDF de mise en page** (réutiliser la compétence Pillow/génération existante, ou `fpdf2` déjà dans `requirements.txt`), stocké sur R2.
3. Préparer le **payload partenaire** (Gelato ou Prodigi) — un seul partenaire pour la V1.
4. Notifier l'organisateur (Brevo) : « Votre livre souvenir est prêt à commander ».
5. **Checkout en un clic** : nouvelle route qui réutilise le flux Stripe déjà durci (montants côté serveur, webhook source de vérité). À la confirmation du paiement → envoi de la commande au partenaire.

⚠️ **À valider avant de s'engager** : la marge. Prix de vente ≥ coût partenaire + commission + SAV (livres abîmés, litiges, réexpéditions). Ne pas lancer sans ce chiffrage.

## 6. Rétention — relance anniversaire (J+365)

Job planifié à `event_date + 365j` : webhook interne → Brevo, campagne « Joyeux anniversaire d'événement » avec CTA de réengagement (revoir la galerie, créer un nouvel événement, commander le livre s'il ne l'a pas fait). C'est le pilier **le moins cher et le plus rentable** — candidat n°1 si on démarre quoi que ce soit.

## 7. Séquencement recommandé (par preuves, pas d'un bloc)

- **Phase 0 — mesurer d'abord (pré-requis) :** sur les 10 pilotes, instrumenter le taux de dépôt de photos et de retour sur la galerie. Sans usage réel, on ne construit rien de ce qui suit.
- **Phase 1 — cheap & rétention :** relance J+365 (Brevo) + dédoublonnage phash dans la galerie existante. Faible risque, forte valeur.
- **Phase 2 — capsule + revenu :** grille « Héritage » (tri par score) + livre photo J+7 + checkout Stripe, un seul partenaire print, après validation de la marge.
- **Phase 3 — live augmenté :** SSE (fil temps réel) + likes/commentaires + filtre qualité IA.
- **Phase 4 — sous réserve juridique uniquement :** face clustering (voir §8).

## 8. Risques et points durs

- **Face clustering = données biométriques.** Regrouper les visages relève des **catégories spéciales RGPD / Loi 25** (cf. `docs/CONFORMITE_RGPD.md`) : consentement explicite et distinct, base légale, analyse d'impact (AIPD). **Ce n'est pas « optionnel V1 » — c'est un chantier juridique bloquant.** Exclu de la V1/V2 ; V3 seulement avec avis juridique écrit.
- **Modération NSFW = enjeu de responsabilité.** Galerie publique + contenu déposé par des tiers : prévoir modération (auto + interrupteur organisateur + retrait). Prolonge SEC-04 et LEG-02.
- **Coûts variables** : modération IA par image, egress R2, marge print. Chiffrer avant chaque phase.
- **Volumétrie** : pousse ARCH-01 (génération asynchrone) du « souhaitable » au « nécessaire ». À faire avant la Phase 3.
- **Rétention des données** : la capsule « permanente » entre en tension avec la purge post-événement prévue (LEG-01). Trancher : durée de conservation explicite + consentement à la conservation longue.

## 9. Décision

Vision validée sur le fond, **séquencée par preuves**. Rien ne se construit avant la Phase 0 (données pilote). Le premier incrément candidat, si le signal est bon, est la Phase 1 (relance J+365 + dédoublonnage), qui réutilise entièrement l'infra existante sans nouveau fournisseur.
