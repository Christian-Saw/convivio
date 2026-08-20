// Source unique de vérité du routage paresseux (code-splitting) + préchargement.
//
// Pourquoi ce module ?
//  - Maintenabilité : ajouter une page = une ligne dans `importeurs` + une ligne
//    dans `ROUTES` (pour le préchargement au survol). Rien d'autre à toucher.
//  - Performance : deux stratégies complémentaires rendent la navigation instantanée.
//      1) Warm-up à l'inactivité : tous les chunks se chargent en tâche de fond.
//      2) Préchargement au survol/focus d'un lien : filet de sécurité si l'utilisateur
//         clique avant la fin du warm-up, ou si on ajoute beaucoup d'écrans plus tard.
//
// Les imports dynamiques sont mis en cache par le navigateur : une fois un chunk
// préchargé, React.lazy le résout instantanément (aucun aller-retour réseau).

// 1) La table des modules de page. UNE entrée par écran.
export const importeurs = {
  Login: () => import("../pages/Login"),
  Register: () => import("../pages/Register"),
  ForgotPassword: () => import("../pages/ForgotPassword"),
  ResetPassword: () => import("../pages/ResetPassword"),
  Dashboard: () => import("../pages/Dashboard"),
  EventCreate: () => import("../pages/EventCreate"),
  EventDetail: () => import("../pages/EventDetail"),
  Scanner: () => import("../pages/Scanner"),
  PaiementRetour: () => import("../pages/PaiementRetour"),
  Rsvp: () => import("../pages/Rsvp"),
  Galerie: () => import("../pages/Galerie"),
  EventPublic: () => import("../pages/EventPublic"),
  NotFound: () => import("../pages/NotFound"),
  Compte: () => import("../pages/Compte"),
  Confidentialite: () => import("../pages/Confidentialite"),
  Conditions: () => import("../pages/Conditions"),
  Landing: () => import("../pages/Landing"),
  ScannerAcces: () => import("../pages/ScannerAcces"),
  Livraison: () => import("../pages/Livraison"),
  ATonTour: () => import("../pages/ATonTour"),
  ClePorte: () => import("../pages/ClePorte"),
};

// 2) Association chemin → page, pour le préchargement au survol d'un lien.
//    L'ordre compte : on prend la première expression qui correspond.
const ROUTES = [
  [/^\/connexion/, "Login"],
  [/^\/inscription/, "Register"],
  [/^\/mot-de-passe-oublie/, "ForgotPassword"],
  [/^\/reinitialiser/, "ResetPassword"],
  [/^\/paiement\/retour/, "PaiementRetour"],
  [/^\/rsvp\//, "Rsvp"],
  [/^\/galerie\//, "Galerie"],
  [/^\/e\//, "EventPublic"],
  [/^\/confidentialite/, "Confidentialite"],
  [/^\/conditions/, "Conditions"],
  [/^\/scan\//, "ScannerAcces"],
  [/^\/evenements\/[^/]+\/scanner/, "Scanner"],
  [/^\/evenements\/nouveau/, "EventCreate"],
  [/^\/evenements\//, "EventDetail"],
  [/^\/compte/, "Compte"],
  [/^\/$/, "Dashboard"],
];

const _dejaCharges = new Set();

function _precharger(cle) {
  if (!cle || _dejaCharges.has(cle) || !importeurs[cle]) return;
  _dejaCharges.add(cle);
  importeurs[cle]().catch(() => _dejaCharges.delete(cle)); // réessai possible si échec réseau
}

/** Précharge TOUS les chunks de route dès que le thread principal est libre. */
export function prechargerToutesLesRoutes() {
  const lancer = () => Object.keys(importeurs).forEach(_precharger);
  if ("requestIdleCallback" in window) window.requestIdleCallback(lancer, { timeout: 2500 });
  else setTimeout(lancer, 1200);
}

/** Précharge le chunk correspondant à un chemin (ex. au survol d'un lien). */
export function prechargerChemin(chemin) {
  if (!chemin) return;
  const found = ROUTES.find(([re]) => re.test(chemin));
  if (found) _precharger(found[1]);
}

/**
 * Installe UN seul écouteur délégué (survol + focus clavier) sur le document :
 * dès qu'on survole un lien interne, son chunk est préchargé. Retourne une
 * fonction de désinstallation.
 */
export function installerPrefetchAuSurvol() {
  const surEvenement = (e) => {
    const lien = e.target?.closest?.("a[href]");
    if (!lien) return;
    try {
      const url = new URL(lien.href, window.location.origin);
      if (url.origin === window.location.origin) prechargerChemin(url.pathname);
    } catch { /* href non analysable : on ignore */ }
  };
  document.addEventListener("pointerover", surEvenement, { passive: true });
  document.addEventListener("focusin", surEvenement, { passive: true });
  return () => {
    document.removeEventListener("pointerover", surEvenement);
    document.removeEventListener("focusin", surEvenement);
  };
}
