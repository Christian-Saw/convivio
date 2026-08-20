import { useState } from "react";
import { useNavigate, Link as RouterLink, useSearchParams } from "react-router-dom";
import {
  Box, TextField, Button, Typography, Alert, Link, Stack, Avatar,
  InputAdornment, IconButton,
} from "@mui/material";
import QrCode2Icon from "@mui/icons-material/QrCode2";
import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";
import { useAuth } from "../auth/AuthContext";
import PageTransition from "../components/PageTransition";
import { useT } from "../i18n";
import LangSwitcher from "../components/LangSwitcher";

export default function Register() {
  const { t } = useT();
  const { inscription } = useAuth();
  const nav = useNavigate();
  // « À ton tour » : le cadeau voyage dans l'URL depuis la page du filleul.
  const [params] = useSearchParams();
  const don = params.get("don") || "";
  const [nom, setNom] = useState("");
  const [email, setEmail] = useState("");
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);
  const [voirMdp, setVoirMdp] = useState(false);
  const forceKey = mdp.length >= 12 ? "auth.strengthStrong"
    : mdp.length >= 8 ? "auth.strengthOk" : mdp ? "auth.strengthWeak" : "";

  const soumettre = async (e) => {
    e.preventDefault();
    setErreur("");
    if (mdp.length < 8) { setErreur(t("auth.passwordTooShort")); return; }
    setCharge(true);
    try {
      await inscription(email, mdp, nom, don);
      nav("/");
    } catch (err) { setErreur(err.message); } finally { setCharge(false); }
  };

  return (
    <PageTransition>
      <Box sx={{ minHeight: "100vh", display: "flex" }}>
        <Box sx={{ flex: 1, display: { xs: "none", md: "flex" }, flexDirection: "column",
          alignItems: "center", justifyContent: "center", p: 6, textAlign: "center",
          bgcolor: "#0F172A", color: "#fff" }}>
          <QrCode2Icon sx={{ fontSize: 56, opacity: 0.9, mb: 2, color: "secondary.main" }} />
          <Typography variant="h4" sx={{ color: "#fff", mb: 1 }}>
            {t("auth.heroRegisterTitle")}
          </Typography>
          <Typography variant="body1" sx={{ opacity: 0.85, maxWidth: 380 }}>
            {t("auth.heroRegisterText")}
          </Typography>
        </Box>

        <Box sx={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center",
          p: 3, bgcolor: "background.default" }}>
          <Box sx={{ width: 380, maxWidth: "90vw" }}>
            <Stack direction="row" spacing={1.2} alignItems="center" mb={4}>
              <Avatar sx={{ bgcolor: "primary.main", width: 36, height: 36 }}>
                <QrCode2Icon fontSize="small" />
              </Avatar>
              <Typography variant="h6" fontWeight={700} sx={{ flexGrow: 1 }}>Convivio</Typography>
              <LangSwitcher />
            </Stack>
            <Typography variant="h4" gutterBottom>{t("auth.createAccount")}</Typography>
            <Typography variant="body2" color="text.secondary" mb={3}>
              {t("auth.registerSubtitle")}
            </Typography>
            {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}
            <form onSubmit={soumettre}>
              <Stack spacing={2}>
                <TextField label={t("auth.nameOptional")} value={nom}
                  onChange={(e) => setNom(e.target.value)} fullWidth />
                <TextField label={t("auth.email")} type="email" value={email}
                  onChange={(e) => setEmail(e.target.value)} required fullWidth />
                <TextField label={t("auth.passwordCreate")} type={voirMdp ? "text" : "password"}
                  value={mdp} onChange={(e) => setMdp(e.target.value)} required fullWidth
                  helperText={forceKey && t("auth.strength", { x: t(forceKey) })}
                  InputProps={{
                    endAdornment: (
                      <InputAdornment position="end">
                        <IconButton onClick={() => setVoirMdp((v) => !v)} edge="end"
                          aria-label={voirMdp ? t("auth.hidePassword") : t("auth.showPassword")}>
                          {voirMdp ? <VisibilityOffIcon /> : <VisibilityIcon />}
                        </IconButton>
                      </InputAdornment>
                    ),
                  }} />
                <Button type="submit" variant="contained" size="large" disabled={charge}>
                  {charge ? t("auth.creating") : t("auth.createBtn")}
                </Button>
              </Stack>
            </form>
            <Typography variant="body2" mt={3}>
              {t("auth.alreadyMember")}{" "}
              <Link component={RouterLink} to="/connexion">{t("auth.login")}</Link>
            </Typography>
          </Box>
        </Box>
      </Box>
    </PageTransition>
  );
}
