import { useEffect, useState, useCallback } from "react";
import {
  Box, Typography, Stack, Paper, TextField, Button, Alert, Chip,
  Dialog, DialogTitle, DialogContent, DialogActions, IconButton, Tooltip,
} from "@mui/material";
import VpnKeyIcon from "@mui/icons-material/VpnKey";
import BlockIcon from "@mui/icons-material/Block";
import { listerCles, creerCle, reprendreCle, fetchImageObjectURL } from "../api/client";
import { useT } from "../i18n";

// Le trousseau, côté organisateur.
//
// Le QR s'affiche sur SON écran, et l'agent — debout en face de lui — le
// scanne avec son téléphone. C'est ce face-à-face qui fait toute la sécurité
// du geste : on ne transmet rien, on tend quelque chose.
//
// Le tracé du QR est fait par le SERVEUR (`qrcode` y est déjà, c'est la brique
// du produit). Zéro dépendance de plus côté front, comme l'exige la charte —
// et la route est protégée : seul l'organisateur peut afficher la clé.

export default function TrousseauPanel({ id }) {
  const { t } = useT();
  const [cles, setCles] = useState(null);
  const [nom, setNom] = useState("");
  const [nouvelle, setNouvelle] = useState(null);
  const [qr, setQr] = useState("");
  const [err, setErr] = useState("");
  const [envoi, setEnvoi] = useState(false);

  // La route du QR est protégée (tenant_required) : une balise <img src> ne
  // peut pas porter l'en-tête d'authentification. On passe donc par le helper
  // maison, qui fetch avec le jeton et rend une URL objet.
  useEffect(() => {
    if (!nouvelle) { setQr(""); return undefined; }
    let vivant = true;
    let url = "";
    fetchImageObjectURL(`/api/evenements/${id}/cles/${nouvelle.id}/qr.png`)
      .then((u) => { url = u; if (vivant) setQr(u); else URL.revokeObjectURL(u); })
      .catch(() => {});
    return () => { vivant = false; if (url) URL.revokeObjectURL(url); };
  }, [id, nouvelle]);

  const charger = useCallback(() => {
    listerCles(id).then(setCles).catch((e) => setErr(e.message));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);

  const creer = async () => {
    setEnvoi(true); setErr("");
    try {
      setNouvelle(await creerCle(id, nom));
      setNom("");
      charger();
    } catch (e) { setErr(e.message); } finally { setEnvoi(false); }
  };

  const reprendre = async (cle) => {
    try { await reprendreCle(id, cle.id); charger(); }
    catch (e) { setErr(e.message); }
  };

  if (!cles) return null;

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {t("cle.intro")}
      </Typography>

      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

      <Stack direction={{ xs: "column", sm: "row" }} spacing={1} mb={3}>
        <TextField size="small" fullWidth value={nom} onChange={(e) => setNom(e.target.value)}
          label={t("cle.nameLabel")} placeholder={t("cle.namePlaceholder")} />
        <Button variant="contained" startIcon={<VpnKeyIcon />}
          onClick={creer} disabled={envoi || !nom.trim()}>
          {t("cle.create")}
        </Button>
      </Stack>

      {cles.length === 0 ? (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic" }}>
          {t("cle.empty")}
        </Typography>
      ) : (
        <Stack spacing={1}>
          {cles.map((c) => (
            <Paper key={c.id} variant="outlined"
              sx={{ p: 2, opacity: c.revoquee ? 0.5 : 1 }}>
              <Stack direction="row" alignItems="center" spacing={1}>
                <VpnKeyIcon fontSize="small" color={c.revoquee ? "disabled" : "primary"} />
                <Typography sx={{ flex: 1 }} fontWeight={600}>{c.nom}</Typography>
                {c.revoquee
                  ? <Chip size="small" label={t("cle.revoked")} />
                  : c.liee
                    ? <Chip size="small" color="success" label={t("cle.bound")} />
                    : <Chip size="small" variant="outlined" label={t("cle.waiting")} />}
                {/* Retirer UNE clé est silencieux : personne d'autre n'est
                    dérangé, et on n'a rien à dire tout haut. */}
                {!c.revoquee && (
                  <Tooltip title={t("cle.takeBack")}>
                    <IconButton size="small" onClick={() => reprendre(c)}>
                      <BlockIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
              </Stack>
            </Paper>
          ))}
        </Stack>
      )}

      <Alert severity="info" sx={{ mt: 3 }}>{t("cle.fallbackNote")}</Alert>

      {/* Le QR à tendre : affiché une fois, en face à face. On ne le retrouve
          pas plus tard — il vit cinq minutes et se lie au premier téléphone. */}
      <Dialog open={!!nouvelle} onClose={() => setNouvelle(null)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("cle.handOver", { nom: nouvelle?.nom || "" })}</DialogTitle>
        <DialogContent sx={{ textAlign: "center" }}>
          <Typography variant="body2" color="text.secondary" mb={2}>
            {t("cle.handOverHelp")}
          </Typography>
          {qr && (
            <Box component="img" src={qr} alt=""
              sx={{ width: 260, height: 260, bgcolor: "#fff", p: 2,
                borderRadius: 2, display: "inline-block" }} />
          )}
          <Typography variant="caption" color="text.disabled" display="block" mt={2}>
            {t("cle.handOverExpiry")}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNouvelle(null)}>{t("ed.close")}</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
