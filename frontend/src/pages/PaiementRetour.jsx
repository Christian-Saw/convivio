import { useEffect, useState, useCallback } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Box, Paper, Typography, Button, Alert, CircularProgress } from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import HourglassBottomIcon from "@mui/icons-material/HourglassBottom";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import { api } from "../api/client";
import { useT } from "../i18n";

// Page de retour après paiement. La VÉRITÉ est côté serveur (webhook) : cette
// page interroge le vrai statut et n'annonce JAMAIS un succès non confirmé.
// États : checking (on interroge) · confirmed · pending (pas encore validé) · failed.
export default function PaiementRetour() {
  const { t } = useT();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const ref = params.get("ref") || "";
  const annule = params.get("annule") === "1";

  const [etat, setEtat] = useState(annule ? "failed" : "checking");

  const interroger = useCallback(async () => {
    if (!ref || annule) return;
    try {
      const r = await api.statutPaiement(ref);
      if (r.statut === "reussi") setEtat("confirmed");
      else if (r.statut === "echoue") setEtat("failed");
      else setEtat("checking"); // en_attente / inconnu : on continue de sonder
    } catch {
      setEtat("pending");
    }
  }, [ref, annule]);

  // Sonde jusqu'à ~20 s (le webhook arrive en général en quelques secondes),
  // puis bascule en « pending » pour ne pas laisser tourner indéfiniment.
  useEffect(() => {
    if (annule) return;
    interroger();
    let n = 0;
    const id = setInterval(() => {
      n += 1;
      if (n > 6) { clearInterval(id); setEtat((e) => (e === "checking" ? "pending" : e)); return; }
      interroger();
    }, 3000);
    return () => clearInterval(id);
  }, [interroger, annule]);

  const vues = {
    checking: { icon: <CircularProgress size={52} />, color: "text.primary",
                titre: t("pay.checking"), corps: null, sev: "info" },
    confirmed: { icon: <CheckCircleIcon sx={{ fontSize: 56, color: "success.main" }} />,
                 color: "success.main", titre: t("pay.thanks"), corps: t("pay.confirmed"), sev: "success" },
    pending: { icon: <HourglassBottomIcon sx={{ fontSize: 56, color: "warning.main" }} />,
               color: "warning.main", titre: t("pay.checking"), corps: t("pay.pending"), sev: "warning" },
    failed: { icon: <ErrorOutlineIcon sx={{ fontSize: 56, color: "error.main" }} />,
              color: "error.main", titre: t("pay.failed"), corps: null, sev: "error" },
  };
  const v = vues[etat] || vues.checking;

  return (
    <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", bgcolor: "background.default" }}>
      <Paper elevation={3} sx={{ p: 4, width: 460, maxWidth: "90vw", textAlign: "center" }}>
        {v.icon}
        <Typography variant="h5" fontWeight={700} mt={1}>{v.titre}</Typography>
        {v.corps && (
          <Alert severity={v.sev} sx={{ mt: 2, textAlign: "start" }}>{v.corps}</Alert>
        )}
        {ref && (
          <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 2 }}>
            {t("pay.refLabel")} <strong>{ref}</strong>
          </Typography>
        )}
        <Button variant="contained" sx={{ mt: 3 }} onClick={() => nav("/")}>
          {etat === "failed" ? t("pay.retry") : t("pay.back")}
        </Button>
      </Paper>
    </Box>
  );
}
