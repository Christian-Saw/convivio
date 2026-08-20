import { useState } from "react";
import { useParams } from "react-router-dom";
import {
  Box, Paper, Typography, TextField, Button, Alert, Stack, Avatar,
} from "@mui/material";
import QrCodeScannerIcon from "@mui/icons-material/QrCodeScanner";
import { scanOuvrir, scanCodes, scanVerifier, scanConfirmer } from "../api/client";
import { ScanneurUI } from "./Scanner";
import { useT } from "../i18n";

// Scanner délégué : ouvert via le code PIN de l'événement, sans compte organisateur.
export default function ScannerAcces() {
  const { t } = useT();
  const { id } = useParams();
  const [pin, setPin] = useState("");
  const [token, setToken] = useState(null);
  const [titre, setTitre] = useState("");
  const [err, setErr] = useState("");
  const [charge, setCharge] = useState(false);

  const ouvrir = async (e) => {
    e?.preventDefault();
    setErr(""); setCharge(true);
    try {
      const r = await scanOuvrir(id, pin.trim());
      setToken(r.token);
      setTitre(r.titre || "");
    } catch (e2) { setErr(e2.message); } finally { setCharge(false); }
  };

  if (token) {
    return (
      <ScanneurUI
        id={id}
        onRetour={() => { setToken(null); setPin(""); }}
        fnCodes={() => scanCodes(id, token)}
        fnVerifier={(qr) => scanVerifier(id, qr, token)}
        fnConfirmer={(code, heure, presents, qr) => scanConfirmer(id, code, heure, token, presents, qr)}
      />
    );
  }

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center",
      bgcolor: "#0F172A", p: 2 }}>
      <Paper sx={{ p: 4, width: 360, maxWidth: "92vw", textAlign: "center" }}>
        <Avatar sx={{ bgcolor: "primary.main", width: 48, height: 48, mx: "auto", mb: 1 }}>
          <QrCodeScannerIcon />
        </Avatar>
        <Typography variant="h6" gutterBottom>{t("sa.title")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={3}>
          {t("sa.desc")}
        </Typography>
        {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
        <form onSubmit={ouvrir}>
          <Stack spacing={2}>
            <TextField label={t("sa.pin")} value={pin} autoFocus
              onChange={(e) => setPin(e.target.value)}
              inputProps={{ inputMode: "numeric", style: { letterSpacing: 6, textAlign: "center", fontSize: 22 } }} />
            <Button type="submit" variant="contained" size="large" disabled={charge || !pin.trim()}>
              {charge ? t("sa.opening") : t("sa.open")}
            </Button>
          </Stack>
        </form>
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 2 }}>
          {t("sa.limited")}
        </Typography>
      </Paper>
    </Box>
  );
}
