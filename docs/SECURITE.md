# Sécurité — état réel avant déploiement

> Ce document dit ce qui protège quoi, ce qui est **délibérément** hors
> périmètre, et ce qui reste à faire. Il est écrit pour être relu par
> quelqu'un qui n'a pas confiance — c'est le seul type de lecteur utile.

Dernière revue : 2026-07-31.

## Ce qui existait déjà, et qui tient

L'audit SEC-01 à SEC-05 a laissé une base saine. Vérifié plutôt que supposé :

| Point | État |
|---|---|
| Isolation multi-tenant | `tenant_required` sur toute route de données ; même réponse 404 pour « inexistant » et « pas à moi » |
| QR signés HMAC | Clé **unique par événement** : un QR d'une fête est rejeté par une autre |
| Révocation de session | `jeton_version` par compte (SEC-01), réutilisé pour les clés de porte |
| Mots de passe | PBKDF2 (werkzeug), minimum 8 caractères |
| Jeton scanner | En-tête `X-Scanner-Token`, jamais dans l'URL (SEC-03) |
| HTTPS + HSTS | Caddy, Let's Encrypt automatique |
| Vraie IP client | `ProxyFix` — le rate limiting ne voit pas l'IP du proxy |
| Secret en production | `APP_SECRET_KEY` obligatoire, refus de démarrer sinon |
| Rate limiting partagé | Redis obligatoire en production (échappatoire mono-worker explicite) |
| Purge RGPD | Invités 6 mois, photos 13 mois, cron + avertissement J-14 |
| Sauvegardes | `backup.sh` + Backblaze B2, cycle de vie 30 j, **restauration testée le 2026-07-07** |

**Codes d'invités** : `secrets.token_hex(4)` — 4,3 milliards de combinaisons.
À 120 requêtes/minute, énumérer un seul code prendrait des dizaines de
milliers d'années. Ce n'est pas un risque.

## Ce qui a été corrigé le 2026-07-31

### Traversée de chemin — latente, pas exploitable

`LocalStorage._chemin` faisait `os.path.join(base, *key.split("/"))` sans
aucun contrôle : une clé contenant `..` sortait du dossier de base.

**Vérifié par test avant de conclure** : aucune route n'était exploitable. Le
routage Werkzeug rejette `%2f` avant d'atteindre le handler, et le
convertisseur de segment par défaut ne laisse pas passer de `/`. Les trois
charges classiques renvoient 404 sans rien divulguer.

Mais cette protection était **accidentelle** : elle tenait au convertisseur
d'URL, pas au stockage. Le jour où quelqu'un écrit `<path:photo>` pour
autoriser des sous-dossiers, la traversée se rouvre en silence et rien dans le
code ne l'aura signalé. La garantie vit maintenant dans `storage.cle_sure()`,
appliquée aux deux backends — l'appelant n'a plus à y penser.

### Une image de n'importe où

La CSP portait `img-src ... https:` — n'importe quelle image, de n'importe
quel site. C'est le vecteur d'exfiltration le plus discret qui soit : une
balise `<img>` injectée fait sortir des données dans une URL, sans jamais
exécuter de script.

Resserré à `'self' data: blob:` (+ Contentsquare). **Vérifié avant de
resserrer** : la carte du sélecteur de lieu est une *iframe* vers
openstreetmap.org, pas des tuiles chargées en images — aucune origine externe
n'était nécessaire.

### Le plafond de 12 Mo aurait rejeté les photographes

En livrant la livraison professionnelle, j'avais laissé le plafond global
(`MAX_UPLOAD`, 12 Mo) s'appliquer. Un export JPEG de reflex pèse couramment 8
à 20 Mo : la fonction aurait renvoyé des 413 sur des fichiers parfaitement
légitimes.

Corrigé **sans ouvrir la vanne pour tout le monde** : le plafond est élargi
par un `before_request` sur le seul chemin `/api/livraison/*/photo`, qui est
par ailleurs borné en nombre de photos et fermable d'un clic. La galerie
invités et l'import de listes restent à 12 Mo.

### Écrire coûte plus cher que lire

`RATE_LIMIT_SCAN` (120/min) est taillé pour le scan à la porte — un geste de
lecture, répété vite. Il s'appliquait aussi aux **uploads**, qui consomment du
CPU de ré-encodage, du stockage et de l'egress. Un lien de livraison fuité
pouvait brûler un quota entier en trois minutes.

- `RATE_LIMIT_UPLOAD` (30/min) sur les dépôts de photos
- `RATE_LIMIT_CODES` (10/min) sur `/api/scan/<ev>/codes`, **le seul endpoint
  qui livre un jeu de données complet** (tous les codes d'invités, nécessaire
  au mode hors-ligne). L'agent l'appelle une fois en début de soirée, pas
  cent : une limite basse ne gêne personne.

### Isolation d'origine et divulgation

- `Cross-Origin-Resource-Policy: same-site` — les photos des mariés ne peuvent
  plus être embarquées par un site tiers. C'est la protection du **contenu**,
  pas seulement du code.
- `Cross-Origin-Opener-Policy`, `form-action 'self'`,
  `upgrade-insecure-requests`.
- Le sous-domaine `analytics.` porte enfin **sa propre** politique, plus
  stricte (`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`). Un
  sous-domaine sans en-têtes propres est le maillon faible classique d'un
  `includeSubDomains`.
- `/.well-known/security.txt` (RFC 9116) : sans canal de divulgation, un
  chercheur qui trouve une faille publie ou vend.

### Chaîne d'approvisionnement

`requirements.txt` n'utilisait que des `>=`, sans lockfile, et la CI faisait
`npm install` (qui peut **modifier** le lockfile et installer des versions que
personne n'a revues).

- `backend/requirements.lock` : versions figées, utilisées par le Dockerfile
  et la CI. Un build de production est désormais reproductible.
- `npm ci` au lieu de `npm install`.
- Un job `securite` : `pip-audit` + `npm audit`, à chaque commit **et tous les
  lundis** — une dépendance devient vulnérable sans qu'on y touche.

## Ce qui est délibérément hors périmètre

**Le mode hors-ligne du scanner.** Une clé de porte révoquée qui est déjà
partie hors-ligne avec son cache de codes continue de fonctionner jusqu'à sa
reconnexion. C'est inhérent à l'hors-ligne-d'abord. Écrit noir sur blanc
plutôt qu'ignoré — le geste à la porte prime sur le verrou.

**L'empreinte d'appareil du trousseau n'est pas une serrure**, c'est un
ralentisseur : elle arrête la capture d'écran transférée dans un groupe
WhatsApp, pas un adversaire décidé. À dire tel quel, jamais à survendre.

**La supervision de l'infrastructure** (le VPS est-il vivant ? le certificat ?
le disque ?) exige une sonde **externe** — une machine ne peut pas signaler sa
propre mort. Le pré-vol J-2 surveille le métier, pas la machine.

**Pas de WAF, pas de protection DDoS applicative.** À l'échelle actuelle (un
VPS, une dizaine d'événements), Caddy et le rate limiting suffisent. Le jour
où une agence tient trois portes le même samedi, la question se repose.

## Ce qui reste à faire avant de déployer

1. **Compléter `requirements.lock`** — deux paquets (`arabic-reshaper`,
   `python-bidi`) ne sont pas installés en local et je n'ai pas inventé leurs
   versions. La commande exacte est dans le fichier.
   *Conséquence à noter : la suite de tests locale passe sans eux, donc le
   rendu de la carte en arabe n'est jamais exercé hors Docker.*
2. **Faire tourner les 28 migrations sur une copie de la base réelle.** Elles
   n'ont jamais été exécutées ailleurs qu'en SQLite de test. Sept ajoutent des
   colonnes `NOT NULL` avec `server_default` sur des tables qui contiennent
   des données.
3. **⚠ Valider le Caddyfile avant de redémarrer le reverse-proxy.** Je l'ai
   modifié (CSP, COOP/CORP, bloc `security.txt`, en-têtes du sous-domaine
   analytics) **sans pouvoir le valider** : Docker n'était pas disponible dans
   mon environnement. Une erreur de syntaxe ici empêche le site de démarrer.
   À lancer avant tout `docker compose up` :

   ```bash
   docker run --rm -v "$PWD:/w" -w /w caddy:2-alpine caddy validate --config Caddyfile
   ```

   Le point le plus fragile est le bloc `respond` multiligne entre accents
   graves du `security.txt` — si Caddy le refuse, remplacer par un fichier
   statique servi par nginx.

4. **Vérifier les en-têtes en conditions réelles** après déploiement :
   `curl -I https://<domaine>` et un passage sur securityheaders.com.
   Une CSP se valide dans un navigateur, pas dans un fichier — et un
   `img-src` trop strict casse silencieusement des images.
5. **Installer les crons** : `purge_rgpd` (déjà documenté) et le pré-vol J-2
   du mardi.
6. **Décider du sort de Contentsquare.** Il est autorisé dans la CSP en
   `script-src` et `connect-src` : c'est un tiers qui voit le parcours de vos
   utilisateurs. Si l'outil n'est plus utilisé, le retirer de la CSP **et**
   de `index.html` — une autorisation qui traîne est une porte ouverte.

## Les trois flags qui doivent rester à zéro

Une fonctionnalité livrée mais éteinte devient dangereuse le jour où
quelqu'un allume le flag sans relire pourquoi il était éteint.

| Flag | Pourquoi il est à zéro |
|---|---|
| `CARTON_ACTIF` | Marge non chiffrée — voir `CHIFFRAGE_CARTON.md` |
| `LIVRAISON_PRO_ACTIF` | Position juridique du prestataire — voir `POSITION_PRESTATAIRE.md` |
| `MUR_SOUVENIRS_ACTIF` | Antérieur à cette revue |

Et une variable sans valeur par défaut : `ADMIN_EMAIL` (vide = pas de digest
de pré-vol).

---

## Modération des photos déposées

### Ce qui était cassé (corrigé le 2026-08-05)

Le filtre marquait le média `statut="rejete"` et le listage l'excluait. Mais
`GET /api/galerie/<ev>/<photo>` servait n'importe quel fichier par son nom,
**sans jamais regarder son statut**. Pire, la réponse au dépôt rendait le nom
du fichier refusé, c'est-à-dire son URL.

Séquence complète : on dépose une image interdite sur la galerie d'un mariage,
le serveur la refuse, et la même réponse indique où elle est désormais hébergée
sur le domaine des mariés. Invisible dans la galerie — ce qui la rend plus utile
encore à qui cherche un hébergement discret et déniable.

**Le refus n'était qu'un masquage.** Activer une IA de modération sans corriger
ça aurait aggravé la situation : l'illusion d'une protection, plus l'adresse du
fichier.

Corrigé : la route de service vérifie le statut, l'organisateur seul peut
consulter ce qui a été écarté, et le nom n'est rendu que si la photo est publiée.

### Pourquoi le classificateur automatique n'est PAS la priorité

Un modèle NSFW générique appliqué à des photos de mariage de la diaspora
ouest-africaine se trompera sur exactement ce qui fait ces mariages :

- tenues traditionnelles (pagne, boubou) — épaules et poitrines drapées ;
- cérémonies de plage ou en extérieur ;
- mères qui allaitent, ce qui est banal et public dans ces célébrations ;
- enfants portés, changés, peu vêtus par forte chaleur ;
- danses et contacts physiques rapprochés.

Ces modèles sont entraînés majoritairement sur des données occidentales et
sur-signalent les peaux foncées et les vêtements non occidentaux. **Le faux
positif n'est pas un incident technique : c'est dire à une famille que la photo
de sa grand-mère est pornographique, en silence, le jour de son mariage.**

Règle retenue : **un filtre automatique peut SIGNALER, jamais SUPPRIMER.**
L'arbitrage revient à l'organisateur, responsable de traitement.

### Ce qui protège réellement, par ordre d'efficacité

1. **Le refus est réel** (fait). Ce qui est écarté n'est plus servi.
2. **Le plafond et la limite de débit** (fait) : `GALERIE_MAX_PHOTOS` et
   `RATE_LIMIT_UPLOAD` bornent ce qu'un tiers peut déverser.
3. **Le retrait par l'organisateur** (fait) et l'interrupteur `galerie_active`
   qui coupe tout dépôt.
4. **Un signalement par les invités** (À FAIRE — le manque le plus sérieux).
   L'organisateur est à son propre mariage : si quelque chose d'ignoble
   apparaît à 21 h pendant la réception, personne ne regarde. Cent invités
   regardent, eux. Un bouton « signaler » qui masque au bout de N
   signalements vaut plus que n'importe quel modèle.
5. **Le classificateur** — en dernier, en mode signalement seul.

### Ce qui reste hors périmètre

Le contenu manifestement illégal (CSAM) relève d'un régime juridique distinct :
obligation de signalement aux autorités, conservation de preuve, et non simple
retrait. Voir `docs/POSITION_PRESTATAIRE.md` — question ouverte, à traiter avec
un avis juridique et non dans le code.
