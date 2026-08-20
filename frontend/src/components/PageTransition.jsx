import { motion, useReducedMotion } from "framer-motion";
import { pageVariants, pageTransition } from "../anim/transitions";

// Enveloppe une page pour l'animer à l'entrée/sortie. Respecte la
// préférence système « réduire les animations » (accessibilité).
export default function PageTransition({ children }) {
  const reduit = useReducedMotion();
  return (
    <motion.div
      initial="initial"
      animate="in"
      exit="out"
      variants={reduit ? undefined : pageVariants}
      transition={pageTransition}
      style={{ transformPerspective: 1200, transformStyle: "preserve-3d", minHeight: "100%" }}
    >
      {children}
    </motion.div>
  );
}
