// Client API minimal : ajoute le jeton, gère les erreurs JSON.
// En Docker, l'API est servie sur la même origine (nginx relaie /api) -> base vide.
// En dev (npm run dev), VITE_API_URL pointe vers http://localhost:5000.
// On utilise ?? pour qu'une valeur vide ("") reste vide et ne retombe pas sur le défaut.
const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:5000";

let _token = localStorage.getItem("jeton") || null;

export function setToken(t) {
  _token = t;
  if (t) localStorage.setItem("jeton", t);
  else localStorage.removeItem("jeton");
  _viderCache(); // un changement de compte ne doit jamais réutiliser le cache précédent
}
export function getToken() {
  return _token;
}

// --- Cache mémoire des lectures (stale-while-revalidate) ---
// Navigation « instantanée » : un GET déjà vu récemment est rendu depuis le cache
// (O(1)), puis rafraîchi en silence. Toute écriture (POST/PATCH/DELETE) vide le
// cache pour éviter d'afficher des données périmées.
const _cache = new Map(); // path -> { data, ts }
const CACHE_TTL = 20000;  // 20 s

function _viderCache() { _cache.clear(); }

async function _fetchJson(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.erreur || `Erreur ${res.status}`);
  }
  return data;
}

async function req(method, path, body) {
  if (method !== "GET") {
    // Une mutation peut changer n'importe quelle vue → on invalide tout le cache.
    const data = await _fetchJson(method, path, body);
    _viderCache();
    return data;
  }
  const hit = _cache.get(path);
  if (hit && Date.now() - hit.ts < CACHE_TTL) {
    // Rafraîchissement silencieux pour la prochaine visite (ne bloque pas le rendu).
    _fetchJson("GET", path).then((d) => _cache.set(path, { data: d, ts: Date.now() }))
      .catch(() => {});
    return hit.data;
  }
  const data = await _fetchJson("GET", path);
  _cache.set(path, { data, ts: Date.now() });
  return data;
}

// Permet d'invalider explicitement le cache (ex. après déconnexion).
export function viderCacheApi() { _viderCache(); }

export const api = {
  // Auth
  inscription: (p) => req("POST", "/api/auth/inscription", p),
  connexion: (p) => req("POST", "/api/auth/connexion", p),
  motDePasseOublie: (email) => req("POST", "/api/auth/mot-de-passe-oublie", { email }),
  reinitialiser: (token, mot_de_passe) => req("POST", "/api/auth/reinitialiser", { token, mot_de_passe }),
  // Événements
  listerEvenements: () => req("GET", "/api/evenements"),
  creerEvenement: (p) => req("POST", "/api/evenements", p),
  voirEvenement: (id) => req("GET", `/api/evenements/${id}`),
  modifierEvenement: (id, p) => req("PATCH", `/api/evenements/${id}`, p),
  supprimerEvenement: (id) => req("DELETE", `/api/evenements/${id}`),
  // Invités
  listerInvites: (id) => req("GET", `/api/evenements/${id}/invites`),
  ajouterInvite: (id, p) => req("POST", `/api/evenements/${id}/invites`, p),
  // Génération des invitations
  genererInvitations: (id, offset = 0, limite = 12) =>
    req("POST", `/api/evenements/${id}/generer?offset=${offset}&limite=${limite}`),
  // Stats & paiement
  statistiques: (id) => req("GET", `/api/evenements/${id}/statistiques`),
  payer: (id, p) => req("POST", `/api/evenements/${id}/payer`, p),
  statutPaiement: (ref) => reqPublic("GET", `/api/paiement/statut/${encodeURIComponent(ref)}`),
};

// URL de base (pour construire les liens images)
export const API_BASE = BASE;

// Récupère une image protégée (avec jeton) et renvoie une URL objet affichable.
export async function fetchImageObjectURL(path) {
  const headers = {};
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}${path}`, { headers });
  if (!res.ok) throw new Error(`Image indisponible (${res.status})`);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

// --- Envois multipart (photo, import de fichier) ---
async function postForm(path, formData) {
  const headers = {};
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}${path}`, { method: "POST", headers, body: formData });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.erreur || `Erreur ${res.status}`);
  return data;
}

export function televerserPhoto(eventId, file) {
  const fd = new FormData();
  fd.append("photo", file);
  return postForm(`/api/evenements/${eventId}/photo`, fd);
}

export function televerserGabarit(eventId, face, file) {
  const fd = new FormData();
  fd.append("image", file);
  return postForm(`/api/evenements/${eventId}/gabarit/${face}`, fd);
}

export function importerApercu(eventId, file) {
  const fd = new FormData();
  fd.append("fichier", file);
  return postForm(`/api/evenements/${eventId}/invites/importer`, fd);
}

export function importerConfirmer(eventId, invites) {
  return req("POST", `/api/evenements/${eventId}/invites/importer/confirmer`, { invites });
}

// --- Carnet de reprise (« Ceux qui sont venus ») ---
// Troisième source d'import, à côté d'Excel et du PDF : un événement
// précédent du même compte, qualifié par qui a franchi la porte.
export function carnetSources(eventId) {
  return req("GET", `/api/evenements/${eventId}/carnet/sources`);
}

export function carnetApercu(eventId, sourceId, filtre = "venus") {
  // « Je choisis » est un affinage d'interface : le serveur renvoie tout le
  // monde, et c'est l'organisateur qui décoche dans l'écran de confirmation.
  // Le serveur ne décide jamais qui inviter.
  const cote_serveur = filtre === "tous_choix" ? "tous" : filtre;
  return req("POST", `/api/evenements/${eventId}/carnet/${sourceId}/apercu`,
    { filtre: cote_serveur });
}

// --- Scanner jour J (organisateur connecté) ---
export function verifierQr(eventId, qr) {
  return req("POST", `/api/evenements/${eventId}/verifier-qr`, { qr });
}
// `qr` (facultatif) : la chaîne d'origine du scan. Le serveur en DÉDUIT le
// mode d'admission — seul un payload correctement signé vaut « scanné »
// (SCAN-01). On ne déclare jamais le mode, on le prouve.
export function confirmerArrivee(eventId, code, heure, presents = 1, qr) {
  return req("POST", `/api/evenements/${eventId}/confirmer-arrivee`, { code, heure, presents, qr });
}

// --- Scanner délégué (accès par PIN, sans compte) ---
// SEC-03 : le jeton de scanner passe par l'en-tête X-Scanner-Token, jamais
// dans l'URL (une URL finit dans les logs serveur et l'historique navigateur).
async function reqPublic(method, path, body, scannerToken) {
  const headers = { "Content-Type": "application/json" };
  if (scannerToken) headers["X-Scanner-Token"] = scannerToken;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.erreur || `Erreur ${res.status}`);
  return data;
}
// --- Le trousseau : confier la porte sans donner un code partagé ---
export function listerCles(eventId) {
  return req("GET", `/api/evenements/${eventId}/cles`);
}

export function creerCle(eventId, nom) {
  return req("POST", `/api/evenements/${eventId}/cles`, { nom });
}

export function reprendreCle(eventId, cleId) {
  return req("POST", `/api/evenements/${eventId}/cles/${cleId}/reprendre`);
}

// L'agent n'a pas de compte : appel public. Ce qui protège, c'est la
// signature du QR, ses 5 minutes de validité, et la liaison à l'appareil.
export function reclamerCle(eventId, invitation, empreinte) {
  return reqPublic("POST", `/api/cle/${eventId}/reclamer`, { invitation, empreinte });
}

// Identifiant d'appareil, stable et local. Jamais envoyé en clair au serveur :
// il y est haché (voir trousseau.empreinte_appareil).
export function empreinteAppareil() {
  const CLE = "convivio_appareil";
  let v = localStorage.getItem(CLE);
  if (!v) {
    v = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2))
      + "-" + Date.now();
    localStorage.setItem(CLE, v);
  }
  return v;
}

export function scanOuvrir(eventId, pin) {
  return reqPublic("POST", `/api/scan/${eventId}/ouvrir`, { pin });
}
export function scanCodes(eventId, token) {
  return reqPublic("GET", `/api/scan/${eventId}/codes`, undefined, token);
}
export function scanVerifier(eventId, qr, token) {
  return reqPublic("POST", `/api/scan/${eventId}/verifier`, { qr }, token);
}
export function scanConfirmer(eventId, code, heure, token, presents = 1, qr) {
  return reqPublic("POST", `/api/scan/${eventId}/confirmer`, { code, heure, presents, qr }, token);
}

// --- Design / personnalisation ---
export function listerThemes() {
  return req("GET", "/api/themes");
}
export function paletteAuto(eventId) {
  return req("POST", `/api/evenements/${eventId}/palette`);
}
export function listerTypes() {
  return req("GET", "/api/types");
}

// --- Export CSV (téléchargement authentifié) ---
export async function exporterInvitesCsv(eventId) {
  const headers = {};
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}/api/evenements/${eventId}/export-invites.csv`, { headers });
  if (!res.ok) throw new Error("Export impossible");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = `invites_${eventId}.csv`;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

export async function telechargerRapportPdf(eventId) {
  const headers = {};
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}/api/evenements/${eventId}/rapport.pdf`, { headers });
  if (!res.ok) throw new Error("Rapport indisponible");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = `rapport_${eventId}.pdf`;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

// --- Page publique de l'événement (vitrine partageable) ---
export function publicEvenement(eventId) {
  return req("GET", `/api/public/evenement/${eventId}`);
}
export function publicInviteApercuUrl(eventId, code) {
  return `${BASE}/api/public/evenement/${eventId}/invite/${encodeURIComponent(code)}/apercu`;
}

// --- Galerie photo live ---
export function galerieListe(eventId) {
  return req("GET", `/api/galerie/${eventId}`);
}
// Battement quasi-live : compteurs légers sondés toutes les ~3 s.
export function galeriePouls(eventId) {
  return req("GET", `/api/galerie/${eventId}/pouls`);
}
export function galerieUpload(eventId, file) {
  const fd = new FormData();
  fd.append("photo", file);
  return postForm(`/api/galerie/${eventId}`, fd);
}
export function galerieImageUrl(eventId, nom) {
  return `${BASE}/api/galerie/${eventId}/${nom}`;
}
// N5 : suppression d'une photo par l'organisateur (jeton requis).
export function galerieSupprimer(eventId, nom) {
  return req("DELETE", `/api/galerie/${eventId}/${nom}`);
}
// Mur de Souvenirs P3 : likes + commentaires (invités anonymes par empreinte).
export function galerieInteractions(eventId, empreinte) {
  return req("GET", `/api/galerie/${eventId}/interactions?empreinte=${encodeURIComponent(empreinte || "")}`);
}
export function galerieLike(eventId, nom, empreinte) {
  return req("POST", `/api/galerie/${eventId}/${nom}/like`, { empreinte });
}
export function galerieCommentaires(eventId, nom) {
  return req("GET", `/api/galerie/${eventId}/${nom}/commentaires`);
}
export function galerieCommenter(eventId, nom, payload) {
  return req("POST", `/api/galerie/${eventId}/${nom}/commentaire`, payload);
}
export function commentaireSupprimer(eventId, interactionId) {
  return req("DELETE", `/api/galerie/${eventId}/commentaire/${interactionId}`);
}
// Signalement d'une photo déplacée, par un invité.
//
// La réponse est toujours `{ok: true}`, quoi qu'il arrive — jamais de
// compteur, jamais de statut. L'appelant ne doit RIEN pouvoir en déduire :
// une réponse qui varierait apprendrait à l'auteur d'un abus combien de
// signalements il a placés, et à l'auteur d'une photo qu'elle vient d'être
// masquée, en pleine réception.
export function galerieSignaler(eventId, nom, empreinte, motif) {
  return req("POST", `/api/galerie/${eventId}/${nom}/signaler`, { empreinte, motif });
}
// Côté organisateur : ce qui a été écarté, et le rétablissement.
export function signalementsListe(eventId) {
  return req("GET", `/api/evenements/${eventId}/signalements`);
}
export function signalementRetablir(eventId, mediaId) {
  return req("POST", `/api/evenements/${eventId}/signalements/${mediaId}/retablir`);
}
// Empreinte visiteur anonyme, stable par événement (localStorage, sans cookie).
export function empreinteVisiteur(eventId) {
  const cle = `convivio_empreinte_${eventId}`;
  let e = localStorage.getItem(cle);
  if (!e) {
    const b = new Uint8Array(16);
    crypto.getRandomValues(b);
    e = Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
    localStorage.setItem(cle, e);
  }
  return e;
}

// Mur de Souvenirs P2 : livre photo souvenir (organisateur).
export function livreStatut(eventId) {
  return req("GET", `/api/evenements/${eventId}/livre`);
}
export function livreCheckout(eventId, droitImage, adresse) {
  // droit_image : attestation obligatoire du droit à l'image (impression).
  // adresse : destination COMPLÈTE, exigée avant tout débit. Le serveur
  // demande un devis d'expédition réel pour ce pays et refuse proprement
  // (409) s'il n'est pas desservi — plutôt que d'encaisser puis d'échouer.
  return req("POST", `/api/evenements/${eventId}/livre/checkout`,
    { droit_image: droitImage, adresse });
}

// --- RSVP public (l'invité répond via son lien) ---
export function rsvpInfo(eventId, code) {
  return req("GET", `/api/rsvp/${eventId}/${code}`);
}
// --- La parole des absents ---
// Le « non » ne ferme pas la page : il ouvre une porte.
export function rsvpBenir(eventId, code, texte) {
  return reqPublic("POST", `/api/rsvp/${eventId}/${code}/benediction`, { texte });
}

export function listerBenedictions(eventId) {
  return req("GET", `/api/evenements/${eventId}/benedictions`);
}

export function masquerBenediction(eventId, inviteId, masquee) {
  return req("POST", `/api/evenements/${eventId}/benedictions/${inviteId}/masquer`,
    { masquee });
}

// --- Aux couleurs des tiens (aso-ebi) ---
export function listerCotes(eventId) {
  return req("GET", `/api/evenements/${eventId}/cotes`);
}

export function enregistrerCotes(eventId, config) {
  return req("PUT", `/api/evenements/${eventId}/cotes`, { config });
}

export function televerserPagne(eventId, cote, file) {
  const fd = new FormData();
  fd.append("image", file);
  return postForm(`/api/evenements/${eventId}/cotes/${encodeURIComponent(cote)}/pagne`, fd);
}

export function pagneImageUrl(eventId, nom) {
  return `${BASE}/api/evenements/${eventId}/pagne/${nom}`;
}

export function rsvpPagne(eventId, code, confirme) {
  return reqPublic("POST", `/api/rsvp/${eventId}/${code}/pagne`, { confirme });
}

// --- « À ton tour » : le cadeau des mariés ---
export function listerDons(eventId) {
  return req("GET", `/api/evenements/${eventId}/dons`);
}

export function creerDon(eventId, pour) {
  return req("POST", `/api/evenements/${eventId}/dons`, { pour });
}

// Public : le filleul n'a pas encore de compte, c'est tout l'intérêt.
export function voirDon(jeton) {
  return reqPublic("GET", `/api/don/${encodeURIComponent(jeton)}`);
}

// --- Livraison professionnelle (« on livre à une salle ») ---
export function listerLivraisons(eventId) {
  return req("GET", `/api/evenements/${eventId}/livraisons`);
}

export function creerLivraison(eventId, nom) {
  return req("POST", `/api/evenements/${eventId}/livraisons`, { nom });
}

export function fermerLivraison(eventId, livraisonId) {
  return req("POST", `/api/evenements/${eventId}/livraisons/${livraisonId}/fermer`);
}

export function listerDiffusion(eventId) {
  return req("GET", `/api/evenements/${eventId}/diffusion`);
}

// Public : le professionnel n'a pas de compte, c'est tout l'intérêt.
export function voirLivraison(jeton) {
  return reqPublic("GET", `/api/livraison/${encodeURIComponent(jeton)}`);
}

export function deposerLivraison(jeton, file) {
  const fd = new FormData();
  fd.append("photo", file);
  return postForm(`/api/livraison/${encodeURIComponent(jeton)}/photo`, fd);
}

export function rsvpRepondre(eventId, code, payload) {
  return req("POST", `/api/rsvp/${eventId}/${code}`, payload);
}

// --- Suppression d'invité ---
export function supprimerInvite(eventId, inviteId) {
  return req("DELETE", `/api/evenements/${eventId}/invites/${inviteId}`);
}

// --- Relances (invités sans réponse) ---
export function listerRelances(eventId) {
  return req("GET", `/api/evenements/${eventId}/relances`);
}

// --- Plan de table ---
export function listerTables(eventId) {
  return req("GET", `/api/evenements/${eventId}/tables`);
}
export function creerTable(eventId, p) {
  return req("POST", `/api/evenements/${eventId}/tables`, p);
}
export function modifierTable(eventId, tableId, p) {
  return req("PATCH", `/api/evenements/${eventId}/tables/${tableId}`, p);
}
export function supprimerTable(eventId, tableId) {
  return req("DELETE", `/api/evenements/${eventId}/tables/${tableId}`);
}
export function affecterTable(eventId, inviteId, tableId) {
  return req("POST", `/api/evenements/${eventId}/invites/${inviteId}/table`, { table_id: tableId });
}

// --- Compte (droits RGPD / loi 25) ---
export async function exporterMesDonnees() {
  const headers = {};
  if (_token) headers["Authorization"] = `Bearer ${_token}`;
  const res = await fetch(`${BASE}/api/compte/export`, { headers });
  if (!res.ok) throw new Error("Export impossible");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = "convivio-mes-donnees.json";
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}
export function supprimerMonCompte(mot_de_passe) {
  return req("DELETE", "/api/compte", { mot_de_passe });
}
export function changerEmail(email, mot_de_passe) {
  return req("PATCH", "/api/compte/email", { email, mot_de_passe });
}
export function voirCompte() {
  return req("GET", "/api/compte");
}
export function souscrireAbonnement(periode) {
  return req("POST", "/api/abonnement/souscrire", { periode });
}

// --- Cagnotte ---
export function cagnottePublique(eventId) {
  return req("GET", `/api/cagnotte/${eventId}`);
}
// Le décompte AVANT de payer : ce que le donateur paie, ce que les mariés
// reçoivent. Simple estimation — la valeur qui fait foi est recalculée côté
// serveur à la contribution, par la même fonction. Elles ne peuvent pas diverger.
export function cagnotteDecompte(eventId, montant) {
  return reqPublic("GET", `/api/cagnotte/${eventId}/decompte?montant=${encodeURIComponent(montant)}`);
}

export function cagnotteContribuer(eventId, p) {
  return req("POST", `/api/cagnotte/${eventId}/contribuer`, p);
}
export function cagnotteSuivi(eventId) {
  return req("GET", `/api/evenements/${eventId}/cagnotte`);
}
