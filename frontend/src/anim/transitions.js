// Variants d'animation partagés (framer-motion).
// Transition de page avec une légère profondeur 3D : la page sortante
// recule et s'estompe, l'entrante avance vers l'utilisateur.

export const pageVariants = {
  initial: { opacity: 0, y: 18, rotateX: 6, scale: 0.98 },
  in: { opacity: 1, y: 0, rotateX: 0, scale: 1 },
  out: { opacity: 0, y: -14, rotateX: -4, scale: 0.98 },
};

export const pageTransition = {
  type: "spring",
  stiffness: 260,
  damping: 26,
  mass: 0.6,
};

// Apparition en cascade d'une liste d'éléments (cartes, etc.)
export const containerStagger = {
  animate: { transition: { staggerChildren: 0.06 } },
};

export const itemRise = {
  initial: { opacity: 0, y: 24 },
  animate: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 240, damping: 24 } },
};
