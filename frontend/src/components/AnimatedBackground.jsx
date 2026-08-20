import { Box } from "@mui/material";
import { keyframes } from "@mui/system";

// Fond degrade tres doux qui derive lentement. Purement decoratif,
// faible opacite, transforms GPU -> aucun impact perceptible sur les perfs.
const derive = keyframes`
  0%   { background-position: 0% 50%; }
  50%  { background-position: 100% 50%; }
  100% { background-position: 0% 50%; }
`;

export default function AnimatedBackground() {
  return (
    <Box
      aria-hidden
      sx={{
        position: "fixed",
        inset: 0,
        zIndex: 0,
        pointerEvents: "none",
        opacity: 0.6,
        background:
          "linear-gradient(120deg, #F6F8FB 0%, #EEF2F8 25%, #F8FAFC 50%, #E8EEF6 75%, #F6F8FB 100%)",
        backgroundSize: "300% 300%",
        animation: `${derive} 24s ease infinite`,
        "@media (prefers-reduced-motion: reduce)": { animation: "none" },
      }}
    />
  );
}
