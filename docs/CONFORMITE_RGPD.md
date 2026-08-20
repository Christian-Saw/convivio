# Conformité RGPD / Loi 25 — Convivio (LEG-01, LEG-02)

> Document de travail à faire valider par un juriste qualifié dans chaque
> juridiction visée (UE, Québec, Afrique de l'Ouest). Il structure ce qui
> existe déjà dans le produit et ce qui reste à formaliser.
>
> Dernière mise à jour : 2026-07-09 (N4 : purge automatique implémentée,
> suivi DPA, clause art. 28, procédure de violation).

## 1. Rôles

- **Responsable de traitement** : l'organisateur de l'événement (il décide
  quelles données d'invités il collecte et pourquoi).
- **Sous-traitant** : Convivio (héberge et traite pour le compte de
  l'organisateur). Conséquence : un **contrat de sous-traitance (art. 28
  RGPD)** doit figurer dans les CGU — brouillon au §7, à intégrer.

## 2. Registre des traitements

| Traitement | Données | Base légale | Durée de conservation |
|---|---|---|---|
| Compte organisateur | email, nom, hash mdp | Contrat (CGU) | Vie du compte + 30 j |
| Liste d'invités | nom, prénom, téléphone, table, RSVP | Contrat organisateur (intérêt légitime vis-à-vis des invités) | **6 mois après l'événement** — purge automatique (`purge_rgpd.py`), configurable `PURGE_INVITES_MOIS` |
| Pointage jour J | heure d'arrivée, présents | Contrat organisateur | Identique liste d'invités (purgé ensemble) |
| Invitations générées (fichiers) | nom de l'invité dans l'image et le chemin | Contrat organisateur | Identique liste d'invités (purgé ensemble) |
| Cagnotte | donateur, montant, message, réf. paiement | Contrat + obligations comptables | 10 ans (pièces comptables) — **exclue de la purge** |
| Galerie live | photos déposées par les invités | Consentement (mention au dépôt — `gal.consent`, étendue à l'usage impression) | **13 mois après l'événement** (fenêtre anniversaire J+365, ADR-003), configurable `PURGE_PHOTOS_MOIS`. Suppression anticipée possible par l'organisateur (N5). Coffre opt-in : conservation prolongée sur consentement explicite |
| Interactions galerie | likes / commentaires, nom facultatif, empreinte anonyme | Consentement / intérêt légitime | Purgées avec les photos (13 mois) |
| Livre photo imprimé | photos sélectionnées, transmises à l'imprimeur ; attestation « droit à l'image » de l'organisateur horodatée (`print_orders.consentement_impression_le`) | Contrat + **attestation explicite de l'organisateur** (responsable de traitement) au moment de commander | Photos transmises à Gelato pour la seule fabrication ; commande conservée avec les pièces comptables |
| Statistiques agrégées | compteurs sans PII (`stats_archive`) | Intérêt légitime | Vie du compte |
| E-mails transactionnels | email destinataire | Contrat | Logs Brevo (voir DPA Brevo) |
| Analytics | pages vues + événements produit (Umami, sans cookies, sans PII) | Intérêt légitime | Agrégé |

**Mécanique de purge (implémentée le 2026-07-09)** : cron quotidien
`python -m purge_rgpd` (voir `GUIDE_DEPLOIEMENT.md`). E-mail d'avertissement
à l'organisateur 14 jours avant (6 langues), statistiques agrégées figées
avant suppression, purge idempotente et journalisée. Mode `--dry-run` pour
vérifier sans agir.

## 3. Sous-traitants ultérieurs — suivi des DPA

> Archiver une copie (PDF ou lien daté) de chaque DPA dans un dossier
> `docs/dpa/` (hors dépôt public si le dépôt s'ouvre un jour).
> Les URL ci-dessous sont à revérifier au moment de la signature.

| Sous-traitant | Rôle | DPA | Statut | Action |
|---|---|---|---|---|
| Brevo | E-mails transactionnels | DPA intégré aux CGU Brevo (`brevo.com/legal/dpa`) | ☐ À archiver | Télécharger le DPA, vérifier les clauses de transfert hors UE (SCC) |
| Stripe | Paiements carte | DPA standard (`stripe.com/legal/dpa`) — accepté avec les Services Agreement | ☐ À archiver | Archiver la version en vigueur ; Stripe est aussi responsable de traitement pour ses obligations propres |
| CinetPay | Mobile money (XOF) | Pas de DPA public connu | ☐ **À demander** | Contacter le support CinetPay : demander DPA ou engagement contractuel de confidentialité/sécurité |
| Hébergeur VPS | Infrastructure | Selon hébergeur | ☐ À identifier/archiver | Récupérer le DPA de l'hébergeur du VPS de production |
| Gelato | Impression + livraison du livre photo | DPA Gelato (v. 2024-11-29, `gelato.com/ca/legal/data-processing-terms`) | ☑ **Archivé le 2026-07-21** (`docs/dpa/gelato-dpa-2026-07-21.pdf` + revue) | Sous-traitant confirmé : SCC pour transferts (clause 8), notification de violation (clause 9), suppression sous 90 j (clause 11). Production probablement au Canada pour les commandes CAD |
| Cloudflare R2 | Stockage objet (si activé) | `cloudflare.com/cloudflare-customer-dpa` | ☐ À archiver | Seulement si `STORAGE_BACKEND=s3` pointe sur R2 |
| Backblaze B2 | Sauvegardes hors-site | `backblaze.com` → DPA | ☐ À archiver | Les archives contiennent la base complète : DPA indispensable |
| Sentry | Suivi d'erreurs | DPA disponible (`sentry.io/legal/dpa`) | ☐ À archiver | `send_default_pii=False` déjà configuré — le préciser au registre |
| Umami | Analytics | Auto-hébergé | ✅ N/A | Aucune donnée ne sort de l'infrastructure |
| Contentsquare | Analyse UX (pilote) | DPA Contentsquare | ☐ À archiver | Ajouté au CSP le 2026-07-09 pour les tests UX-01 — vérifier anonymisation et durée du pilote |

## 4. Droits des personnes — état

| Droit | État |
|---|---|
| Accès / portabilité (organisateur) | ✅ `GET /api/compte/export` (JSON complet) |
| Effacement (organisateur) | ✅ `DELETE /api/compte` (cascade + purge stockage) |
| Effacement (invité) | ⚠️ passe par l'organisateur — documenté dans la politique de confidentialité ; la purge automatique (6 mois) borne le risque résiduel |
| Retrait d'une photo de galerie | ✅ suppression par l'organisateur dans l'UI + interrupteur galerie (N5, 2026-07-09) |
| Limitation de conservation | ✅ purge automatique post-événement (N4, 2026-07-09) + transparence dans l'UI (onglet Statistiques) et la politique de confidentialité |

## 5. Actions restantes

1. ~~Définir et implémenter la purge automatique~~ ✅ **Fait** (2026-07-09) —
   6 mois invités / 13 mois photos, e-mail J-14, stats agrégées conservées.
2. Intégrer la clause de sous-traitance art. 28 aux CGU (brouillon au §7) —
   **validation juriste requise avant publication**.
3. Signer/archiver les DPA (§3) — les cases à cocher font office de suivi.
4. ~~Documenter la procédure de violation de données~~ ✅ Rédigée au §6 —
   à valider par juriste et à tester (exercice à blanc).
5. Base légale des envois SMS/WhatsApp aux invités : à valider par juriste.

## 6. Procédure en cas de violation de données (art. 33-34 RGPD / Loi 25)

**Définition** : accès, divulgation, altération ou perte non autorisés de
données personnelles (ex. fuite de la base, compte compromis, bucket public,
vol du poste de travail, dépendance compromise).

**Qui pilote** : le fondateur (seul opérateur à ce stade). À réviser dès la
première embauche.

**Chronologie impérative :**

| Échéance | Action |
|---|---|
| H0 — détection | Consigner date/heure de détection, nature, périmètre supposé. Ouvrir un document d'incident horodaté (même sommaire) |
| H0 + 1 h | **Contenir** : révoquer les secrets exposés (`APP_SECRET_KEY`, clés API, `jeton_version` global via déconnexion globale), couper l'accès compromis, isoler le serveur si nécessaire |
| H0 + 24 h | Évaluer : quelles données, combien de personnes, quel risque pour elles (les listes d'invités contiennent noms + téléphones). Conserver les preuves (logs, dumps) |
| **≤ 72 h** | Si risque pour les personnes : **notifier l'autorité** — CNIL (UE) : notification en ligne cnil.fr ; CAI (Québec) : formulaire cai.gouv.qc.ca ; autorités locales pertinentes en Afrique de l'Ouest selon le pays |
| Sans délai indu | Si risque élevé : **informer les organisateurs concernés** (e-mail via Brevo), avec description claire, conséquences probables, mesures prises, contact |
| J+7 à J+30 | Post-mortem écrit : cause racine, correctifs, mise à jour de ce document. Tenir le **registre des violations** (obligatoire même sans notification) |

**Registre des violations** : tenir un tableau (date, nature, données,
personnes, notifié O/N, mesures) — même pour les incidents non notifiés.

**Contacts à préremplir** : autorité(s) compétente(s) selon la résidence des
personnes concernées, juriste de référence, hébergeur (support sécurité).

## 7. Brouillon — clause de sous-traitance (art. 28 RGPD) pour les CGU

> À faire relire par un juriste avant intégration aux CGU. Version courte
> adaptée à un SaaS mono-opérateur.

**Protection des données — sous-traitance.** Dans le cadre du service,
Convivio agit comme sous-traitant au sens de l'article 28 du RGPD (et des
lois équivalentes applicables, dont la Loi 25 au Québec) pour les données
personnelles des invités que l'organisateur (responsable de traitement)
importe ou collecte via la plateforme. À ce titre, Convivio : (a) ne traite
ces données que sur instruction documentée de l'organisateur et pour fournir
le service ; (b) garantit la confidentialité des personnes autorisées à y
accéder ; (c) met en œuvre les mesures techniques et organisationnelles
appropriées (chiffrement en transit, isolation par compte, sauvegardes
chiffrées, journalisation) ; (d) ne recrute de sous-traitant ultérieur
(hébergement, e-mail, paiement — liste tenue à disposition) qu'avec des
garanties équivalentes, et informe l'organisateur de tout changement ;
(e) assiste l'organisateur dans la réponse aux demandes d'exercice de droits
des invités (export et suppression disponibles en libre-service) ;
(f) notifie l'organisateur sans délai indu de toute violation de données le
concernant ; (g) supprime automatiquement les données des invités à l'issue
des durées de conservation annoncées dans la politique de confidentialité, et
supprime ou restitue l'ensemble des données à la clôture du compte ;
(h) tient à disposition les informations nécessaires à la démonstration de la
conformité. L'organisateur, de son côté, garantit disposer d'une base légale
pour les données d'invités qu'il importe et pour les communications qu'il
leur adresse (notamment par SMS/WhatsApp).

## 8. Variables de configuration (référence)

| Variable | Défaut | Rôle |
|---|---|---|
| `PURGE_INVITES_MOIS` | 6 | Délai de purge des données invités après l'événement |
| `PURGE_PHOTOS_MOIS` | 13 | Délai de purge des photos de galerie |
| `PURGE_AVERTISSEMENT_JOURS` | 14 | Préavis e-mail avant la purge des invités |
