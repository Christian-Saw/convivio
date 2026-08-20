import { useNavigate } from "react-router-dom";
import { Box, Container, Typography, Button, Divider, ThemeProvider, CssBaseline } from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import { makeTheme } from "../theme.js";
import { useT } from "../i18n";

// Pages légales publiques : thème clair forcé (lisibles même si le téléphone est en mode sombre).
// Les pages légales sont rédigées en FR/EN uniquement → forcées en LTR.
const themeClair = makeTheme("light", "ltr");

// Cadre de présentation commun aux pages légales (public, lisible).
export default function CadreLegal({ titre, maj, children }) {
  const nav = useNavigate();
  const { langue } = useT();
  const fr = langue === "fr";
  return (
    <ThemeProvider theme={themeClair}>
    <CssBaseline />
    <Box dir="ltr" sx={{ minHeight: "100vh", bgcolor: "#F6F8FB", py: { xs: 3, md: 5 } }}>
      <Container maxWidth="md">
        <Button startIcon={<ArrowBackIcon />} onClick={() => nav(-1)} sx={{ mb: 2 }}>
          {fr ? "Retour" : "Back"}
        </Button>
        <Box sx={{ bgcolor: "#fff", borderRadius: 3, p: { xs: 3, md: 5 },
          boxShadow: "0 6px 24px rgba(15,23,42,0.06)" }}>
          <Typography variant="h4" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700 }}>
            {titre}
          </Typography>
          {maj && (
            <Typography variant="caption" color="text.secondary">
              {fr ? "Dernière mise à jour : " : "Last updated: "}{maj}
            </Typography>
          )}
          <Divider sx={{ mt: 2, mb: 2 }} />
          <Box sx={{ "& h6": { mt: 3, mb: 1 }, "& p": { color: "text.secondary", lineHeight: 1.7 } }}>
            {children}
          </Box>
        </Box>
      </Container>
    </Box>
    </ThemeProvider>
  );
}
