import { useState } from "react";
import { useSearchParams, useNavigate, Link as RouterLink } from "react-router-dom";
import { Box, Paper, TextField, Button, Typography, Alert, Link, Stack } from "@mui/material";
import { api } from "../api/client";
import { useT } from "../i18n";

export default function ResetPassword() {
  const { t } = useT();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const token = params.get("token") || "";
  const [mdp, setMdp] = useState("");
  const [mdp2, setMdp2] = useState("");
  const [erreur, setErreur] = useState("");
  const [ok, setOk] = useState(false);
  const [charge, setCharge] = useState(false);

  const soumettre = async (e) => {
    e.preventDefault();
    setErreur("");
    if (mdp.length < 8) { setErreur(t("auth.resetTooShort")); return; }
    if (mdp !== mdp2) { setErreur(t("auth.passwordsMismatch")); return; }
    setCharge(true);
    try {
      await api.reinitialiser(token, mdp);
      setOk(true);
      setTimeout(() => nav("/connexion"), 1800);
    } catch (err) { setErreur(err.message); } finally { setCharge(false); }
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
      bgcolor: "background.default", p: 2 }}>
      <Paper elevation={3} sx={{ p: 4, width: 400, maxWidth: "92vw" }}>
        <Typography variant="h5" gutterBottom>{t("auth.newPasswordTitle")}</Typography>
        {!token ? (
          <Alert severity="error">{t("auth.resetInvalid")}</Alert>
        ) : ok ? (
          <Alert severity="success">{t("auth.resetOk")}</Alert>
        ) : (
          <form onSubmit={soumettre}>
            {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}
            <Stack spacing={2}>
              <TextField label={t("auth.newPasswordLabel")} type="password" value={mdp}
                onChange={(e) => setMdp(e.target.value)} required fullWidth />
              <TextField label={t("auth.confirmPassword")} type="password" value={mdp2}
                onChange={(e) => setMdp2(e.target.value)} required fullWidth />
              <Button type="submit" variant="contained" size="large" disabled={charge}>
                {charge ? t("auth.updating") : t("auth.setPassword")}
              </Button>
            </Stack>
          </form>
        )}
        <Typography variant="body2" mt={3}>
          <Link component={RouterLink} to="/connexion">{t("auth.backToLogin")}</Link>
        </Typography>
      </Paper>
    </Box>
  );
}
