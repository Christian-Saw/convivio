import { useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { Box, Paper, TextField, Button, Typography, Alert, Link, Stack } from "@mui/material";
import { api } from "../api/client";
import { useT } from "../i18n";

export default function ForgotPassword() {
  const { t } = useT();
  const [email, setEmail] = useState("");
  const [envoye, setEnvoye] = useState(false);
  const [charge, setCharge] = useState(false);

  const soumettre = async (e) => {
    e.preventDefault();
    setCharge(true);
    try { await api.motDePasseOublie(email); } catch { /* on n'expose rien */ }
    setEnvoye(true); setCharge(false);
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
      bgcolor: "background.default", p: 2 }}>
      <Paper elevation={3} sx={{ p: 4, width: 400, maxWidth: "92vw" }}>
        <Typography variant="h5" gutterBottom>{t("auth.forgotTitle")}</Typography>
        {envoye ? (
          <Alert severity="success">
            {t("auth.forgotSent")}
          </Alert>
        ) : (
          <>
            <Typography variant="body2" color="text.secondary" mb={3}>
              {t("auth.forgotPrompt")}
            </Typography>
            <form onSubmit={soumettre}>
              <Stack spacing={2}>
                <TextField label={t("auth.email")} type="email" value={email}
                  onChange={(e) => setEmail(e.target.value)} required fullWidth />
                <Button type="submit" variant="contained" size="large" disabled={charge}>
                  {charge ? t("auth.sending") : t("auth.sendLink")}
                </Button>
              </Stack>
            </form>
          </>
        )}
        <Typography variant="body2" mt={3}>
          <Link component={RouterLink} to="/connexion">{t("auth.backToLogin")}</Link>
        </Typography>
      </Paper>
    </Box>
  );
}
