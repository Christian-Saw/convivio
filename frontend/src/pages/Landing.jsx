import { useMemo } from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Box, Container, Typography, Button, Grid, Stack, Chip, Link, Divider,
  ThemeProvider, CssBaseline,
} from "@mui/material";
import { makeTheme } from "../theme.js";
import { useT } from "../i18n";
import LangSwitcher from "../components/LangSwitcher";
import QrCode2Icon from "@mui/icons-material/QrCode2";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import EventSeatIcon from "@mui/icons-material/EventSeat";
import VolunteerActivismIcon from "@mui/icons-material/VolunteerActivism";
import QrCodeScannerIcon from "@mui/icons-material/QrCodeScanner";
import CollectionsIcon from "@mui/icons-material/Collections";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import FormatQuoteIcon from "@mui/icons-material/FormatQuote";
import LockIcon from "@mui/icons-material/Lock";
import PublicIcon from "@mui/icons-material/Public";
import PriceCheckIcon from "@mui/icons-material/PriceCheck";

const INK = "#0F172A";
const BLUE = "#2563EB";

// Témoignages clients — dormant tant que vide (rien ne s'affiche).
const TEMOIGNAGES = [];

export default function Landing() {
  const { t, dir } = useT();
  // Page publique : thème clair forcé (lisible même en mode sombre), avec la
  // direction d'écriture courante (RTL pour l'arabe).
  const themeClair = useMemo(() => makeTheme("light", dir), [dir]);

  const FONCTIONS = [
    { icon: <QrCode2Icon />, titre: t("feat.invitations.t"), desc: t("feat.invitations.d") },
    { icon: <MailOutlineIcon />, titre: t("feat.rsvp.t"), desc: t("feat.rsvp.d") },
    { icon: <QrCodeScannerIcon />, titre: t("feat.scan.t"), desc: t("feat.scan.d") },
    { icon: <EventSeatIcon />, titre: t("feat.table.t"), desc: t("feat.table.d") },
    { icon: <VolunteerActivismIcon />, titre: t("feat.cagnotte.t"), desc: t("feat.cagnotte.d") },
    { icon: <CollectionsIcon />, titre: t("feat.galerie.t"), desc: t("feat.galerie.d") },
  ];
  const ETAPES = [
    { n: "1", titre: t("step.1.t"), desc: t("step.1.d") },
    { n: "2", titre: t("step.2.t"), desc: t("step.2.d") },
    { n: "3", titre: t("step.3.t"), desc: t("step.3.d") },
  ];
  const REASSURANCE = [
    { icon: <LockIcon />, texte: t("landing.reassure.pay") },
    { icon: <PublicIcon />, texte: t("landing.reassure.data") },
    { icon: <PriceCheckIcon />, texte: t("landing.reassure.nofees") },
    { icon: <CheckCircleIcon />, texte: t("landing.reassure.law") },
  ];
  const PLANS = [
    { nom: t("plan.free.name"), prix: "0", detail: t("plan.free.detail"), reco: false, pts: t("plan.free.pts") },
    { nom: t("plan.essential.name"), prix: "39 $", detail: t("plan.essential.detail"), reco: true, pts: t("plan.essential.pts") },
    { nom: t("plan.prestige.name"), prix: "99 $", detail: t("plan.prestige.detail"), reco: false, pts: t("plan.prestige.pts") },
  ];

  return (
    <ThemeProvider theme={themeClair}>
    <CssBaseline />
    <Box sx={{ bgcolor: "#fff" }}>
      {/* Barre simple */}
      <Box sx={{ position: "sticky", top: 0, zIndex: 10, bgcolor: "rgba(255,255,255,0.9)",
        backdropFilter: "blur(8px)", borderBottom: "1px solid #e2e8f0" }}>
        <Container maxWidth="lg" sx={{ py: 1.5, display: "flex", alignItems: "center", gap: 1.5 }}>
          <Box sx={{ width: 32, height: 32, borderRadius: 1.5, bgcolor: INK, color: "#fff",
            display: "grid", placeItems: "center" }}><QrCode2Icon fontSize="small" /></Box>
          <Typography sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700, fontSize: 20, flexGrow: 1 }}>
            Convivio
          </Typography>
          <LangSwitcher />
          <Button component={RouterLink} to="/connexion" size="small">{t("nav.login")}</Button>
          <Button component={RouterLink} to="/inscription" size="small" variant="contained"
            sx={{ bgcolor: INK, "&:hover": { bgcolor: "#1e293b" } }}>
            {t("nav.start")}
          </Button>
        </Container>
      </Box>

      {/* Héros */}
      <Box sx={{ backgroundColor: INK,
        backgroundImage: `linear-gradient(160deg, ${INK} 0%, #1e293b 60%, ${BLUE} 140%)`,
        color: "#fff", py: { xs: 7, md: 12 } }}>
        <Container maxWidth="md" sx={{ textAlign: "center" }}>
          <Chip label={t("landing.hero.chip")}
            sx={{ mb: 3, color: "#fff", bgcolor: "rgba(255,255,255,0.14)", height: "auto", py: 0.5,
              "& .MuiChip-label": { whiteSpace: "normal" } }} />
          <Typography sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700,
            fontSize: { xs: 34, sm: 46, md: 56 }, lineHeight: 1.1, mb: 2 }}>
            {t("landing.hero.title")}
          </Typography>
          <Typography sx={{ fontSize: { xs: 16, md: 20 }, opacity: 0.9, maxWidth: 680, mx: "auto", mb: 4 }}>
            {t("landing.hero.subtitle")}
          </Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2} justifyContent="center">
            <Button component={RouterLink} to="/inscription" size="large" variant="contained"
              sx={{ bgcolor: "#fff", color: INK, px: 4, "&:hover": { bgcolor: "#f1f5f9" } }}>
              {t("landing.hero.cta")}
            </Button>
            <Button component={RouterLink} to="/connexion" size="large"
              sx={{ color: "#fff", borderColor: "rgba(255,255,255,0.5)" }} variant="outlined">
              {t("landing.hero.haveAccount")}
            </Button>
          </Stack>
          <Typography variant="caption" sx={{ display: "block", mt: 2, opacity: 0.7 }}>
            {t("landing.hero.note")}
          </Typography>
        </Container>
      </Box>

      {/* Réassurance */}
      <Box sx={{ borderBottom: "1px solid #e2e8f0", bgcolor: "#fff" }}>
        <Container maxWidth="lg" sx={{ py: 2.5 }}>
          <Grid container spacing={2} justifyContent="center">
            {REASSURANCE.map((r) => (
              <Grid item xs={6} sm={3} key={r.texte}>
                <Stack direction="row" spacing={1} alignItems="center" justifyContent="center"
                  sx={{ color: "text.secondary" }}>
                  <Box sx={{ color: BLUE, display: "flex" }}>{r.icon}</Box>
                  <Typography variant="body2" fontWeight={600}>{r.texte}</Typography>
                </Stack>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Fonctionnalités */}
      <Container maxWidth="lg" sx={{ py: { xs: 6, md: 10 } }}>
        <Typography variant="h4" textAlign="center" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700, mb: 1 }}>
          {t("landing.features.title")}
        </Typography>
        <Typography textAlign="center" color="text.secondary" sx={{ mb: 5, maxWidth: 620, mx: "auto" }}>
          {t("landing.features.subtitle")}
        </Typography>
        <Grid container spacing={3}>
          {FONCTIONS.map((f) => (
            <Grid item xs={12} sm={6} md={4} key={f.titre}>
              <Box sx={{ height: "100%", p: 3, border: "1px solid #e2e8f0", borderRadius: 3 }}>
                <Box sx={{ width: 44, height: 44, borderRadius: 2, mb: 1.5,
                  bgcolor: "rgba(37,99,235,0.1)", color: BLUE, display: "grid", placeItems: "center" }}>
                  {f.icon}
                </Box>
                <Typography fontWeight={700} gutterBottom>{f.titre}</Typography>
                <Typography variant="body2" color="text.secondary">{f.desc}</Typography>
              </Box>
            </Grid>
          ))}
        </Grid>
      </Container>

      {/* Comment ça marche */}
      <Box sx={{ bgcolor: "#F6F8FB", py: { xs: 6, md: 10 } }}>
        <Container maxWidth="lg">
          <Typography variant="h4" textAlign="center" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700, mb: 5 }}>
            {t("landing.how.title")}
          </Typography>
          <Grid container spacing={3}>
            {ETAPES.map((e) => (
              <Grid item xs={12} md={4} key={e.n}>
                <Stack spacing={1.5} alignItems="flex-start">
                  <Box sx={{ width: 40, height: 40, borderRadius: "50%", bgcolor: INK, color: "#fff",
                    display: "grid", placeItems: "center", fontWeight: 700 }}>{e.n}</Box>
                  <Typography fontWeight={700}>{e.titre}</Typography>
                  <Typography variant="body2" color="text.secondary">{e.desc}</Typography>
                </Stack>
              </Grid>
            ))}
          </Grid>
        </Container>
      </Box>

      {/* Témoignages (dormant) */}
      {TEMOIGNAGES.length > 0 && (
        <Box sx={{ bgcolor: "#F6F8FB", py: { xs: 6, md: 10 } }}>
          <Container maxWidth="lg">
            <Grid container spacing={3}>
              {TEMOIGNAGES.map((tm, i) => (
                <Grid item xs={12} md={4} key={i}>
                  <Box sx={{ height: "100%", p: 3, bgcolor: "#fff", borderRadius: 3, border: "1px solid #e2e8f0" }}>
                    <FormatQuoteIcon sx={{ color: BLUE, fontSize: 32 }} />
                    <Typography sx={{ fontStyle: "italic", my: 1 }}>« {tm.texte} »</Typography>
                    <Typography variant="body2" fontWeight={700}>{tm.auteur}</Typography>
                    <Typography variant="caption" color="text.secondary">{tm.role}</Typography>
                  </Box>
                </Grid>
              ))}
            </Grid>
          </Container>
        </Box>
      )}

      {/* Tarifs */}
      <Container maxWidth="lg" sx={{ py: { xs: 6, md: 10 } }}>
        <Typography variant="h4" textAlign="center" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700, mb: 1 }}>
          {t("landing.pricing.title")}
        </Typography>
        <Typography textAlign="center" color="text.secondary" sx={{ mb: 1 }}>
          {t("landing.pricing.subtitle")}
        </Typography>
        <Typography textAlign="center" variant="body2" color="text.secondary" sx={{ mb: 5 }}>
          {t("landing.pricing.note")}
        </Typography>
        <Grid container spacing={3} justifyContent="center">
          {PLANS.map((p) => (
            <Grid item xs={12} sm={6} md={4} key={p.nom}>
              <Box sx={{ height: "100%", p: 3, borderRadius: 3,
                border: p.reco ? `2px solid ${BLUE}` : "1px solid #e2e8f0",
                position: "relative", boxShadow: p.reco ? "0 12px 32px rgba(37,99,235,0.15)" : "none" }}>
                {p.reco && <Chip label={t("landing.pricing.popular")} size="small" color="secondary"
                  sx={{ position: "absolute", top: -12, insetInlineStart: 24 }} />}
                <Typography variant="h6" fontWeight={700}>{p.nom}</Typography>
                <Stack direction="row" alignItems="baseline" spacing={0.5} sx={{ my: 1 }}>
                  <Typography variant="h4" fontWeight={800}>{p.prix}</Typography>
                  <Typography variant="body2" color="text.secondary">{t("landing.pricing.currency")}</Typography>
                </Stack>
                <Typography variant="caption" color="text.secondary">{p.detail}</Typography>
                <Stack spacing={1} sx={{ my: 2 }}>
                  {(p.pts || []).map((pt) => (
                    <Stack key={pt} direction="row" spacing={1} alignItems="center">
                      <CheckCircleIcon sx={{ fontSize: 18, color: "success.main" }} />
                      <Typography variant="body2">{pt}</Typography>
                    </Stack>
                  ))}
                </Stack>
                <Button component={RouterLink} to="/inscription" fullWidth
                  variant={p.reco ? "contained" : "outlined"}>
                  {t("plan.cta")}
                </Button>
              </Box>
            </Grid>
          ))}
        </Grid>
      </Container>

      {/* CTA final */}
      <Box sx={{ bgcolor: INK, color: "#fff", py: { xs: 6, md: 9 } }}>
        <Container maxWidth="sm" sx={{ textAlign: "center" }}>
          <Typography variant="h4" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700, mb: 2 }}>
            {t("landing.cta.title")}
          </Typography>
          <Typography sx={{ opacity: 0.85, mb: 3 }}>
            {t("landing.cta.subtitle")}
          </Typography>
          <Button component={RouterLink} to="/inscription" size="large" variant="contained"
            sx={{ bgcolor: "#fff", color: INK, px: 4, "&:hover": { bgcolor: "#f1f5f9" } }}>
            {t("landing.cta.button")}
          </Button>
        </Container>
      </Box>

      {/* Pied de page */}
      <Container maxWidth="lg" sx={{ py: 4 }}>
        <Divider sx={{ mb: 2 }} />
        <Stack direction={{ xs: "column", sm: "row" }} justifyContent="space-between" alignItems="center" spacing={1}>
          <Typography variant="body2" color="text.secondary">© {new Date().getFullYear()} Convivio</Typography>
          <Stack direction="row" spacing={2}>
            <Link component={RouterLink} to="/confidentialite" variant="body2">{t("footer.privacy")}</Link>
            <Link component={RouterLink} to="/conditions" variant="body2">{t("footer.terms")}</Link>
            <Link component={RouterLink} to="/connexion" variant="body2">{t("footer.login")}</Link>
          </Stack>
        </Stack>
      </Container>
    </Box>
    </ThemeProvider>
  );
}
