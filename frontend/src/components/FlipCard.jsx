import { useEffect, useState } from "react";
import { Box, CircularProgress, Typography, Chip } from "@mui/material";
import { motion } from "framer-motion";
import { fetchImageObjectURL } from "../api/client";
import { useT } from "../i18n";

// Carte d'invitation a retournement 3D : recto en face, verso au dos.
// Clic (ou survol) pour retourner. Charge les deux images protegees.
export default function FlipCard({ eventId, code }) {
  const { t } = useT();
  const [recto, setRecto] = useState(null);
  const [verso, setVerso] = useState(null);
  const [face, setFace] = useState(false); // false = recto, true = verso
  const [err, setErr] = useState(false);

  useEffect(() => {
    let actif = true;
    const urls = [];
    const charger = async (suffixe, set) => {
      try {
        const u = await fetchImageObjectURL(`/api/evenements/${eventId}/invites/${code}/${suffixe}`);
        if (actif) { urls.push(u); set(u); }
      } catch { if (actif) setErr(true); }
    };
    charger("recto", setRecto);
    charger("verso", setVerso);
    return () => { actif = false; urls.forEach((u) => URL.revokeObjectURL(u)); };
  }, [eventId, code]);

  if (err) return <Typography variant="caption" color="text.secondary">{t("it.notGenerated")}</Typography>;
  if (!recto) return <Box sx={{ py: 4, textAlign: "center" }}><CircularProgress size={22} /></Box>;

  const faceStyle = {
    position: "absolute", inset: 0, backfaceVisibility: "hidden",
    borderRadius: 8, overflow: "hidden", border: "1px solid #eee",
  };

  return (
    <Box sx={{ perspective: 1200 }}>
      <motion.div
        onClick={() => setFace((f) => !f)}
        animate={{ rotateY: face ? 180 : 0 }}
        transition={{ type: "spring", stiffness: 260, damping: 26 }}
        style={{
          position: "relative", width: "100%", aspectRatio: "1080 / 1530",
          transformStyle: "preserve-3d", cursor: "pointer",
        }}
      >
        <Box sx={faceStyle}>
          <Box component="img" src={recto} alt={`${t("gpp.recto")} ${code}`}
            sx={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </Box>
        <Box sx={{ ...faceStyle, transform: "rotateY(180deg)" }}>
          {verso && <Box component="img" src={verso} alt={`${t("gpp.verso")} ${code}`}
            sx={{ width: "100%", height: "100%", objectFit: "cover" }} />}
        </Box>
      </motion.div>
      <Box textAlign="center" mt={1}>
        <Chip size="small" variant="outlined" onClick={() => setFace((f) => !f)}
          label={face ? t("fc.seeFront") : t("fc.seeBack")} />
      </Box>
    </Box>
  );
}
