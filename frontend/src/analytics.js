// N2 — Instrumentation produit (Phase 0 de l'ADR-003).
//
// Événements métier envoyés à Umami (auto-hébergé, sans cookie, sans PII).
// Le script Umami est injecté par main.jsx seulement s'il est configuré au
// build : ici on ne fait qu'appeler window.umami s'il existe. Jamais bloquant.
//
// Funnel d'activation (objectif < 15 min, mesuré par l'horodatage Umami) :
//   evenement_cree → invites_importes → premier_envoi_invitation
// Usage galerie : photo_deposee (+ pages vues /galerie/:id natives Umami)
// Usage jour J  : pointage_arrivee (mode en_ligne / hors_ligne)
// Rétention invité (mesure N7, idée « L'invitation qui respire », 2026-07-22) :
//   invite_lien_reouvert (quand : avant/jour_j/apres · ev : id d'événement) —
//   l'invité rouvre-t-il son lien RSVP, et quand ? Détection locale (localStorage),
//   sans PII : ni le code d'invité ni le nom ; l'id d'événement est déjà public
//   (/e/:id). Lecture : docs/ANALYSE_RETOUR_INVITES.md.

export function track(evenement, donnees) {
  try {
    window.umami?.track(evenement, donnees);
  } catch {
    /* l'analytics ne doit jamais casser l'app */
  }
}
