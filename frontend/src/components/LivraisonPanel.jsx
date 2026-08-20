import { useEffect, useState, useCallback } from "react";
import {
  Box, Typography, Stack, Paper, TextField, Button, Alert, Chip,
  IconButton, Tooltip, Dialog, DialogTitle, DialogContent, DialogActions,
  List, ListItem, ListItemText,
} from "@mui/material";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import BlockIcon from "@mui/icons-material/Block";
import WhatsAppIcon from "@mui/icons-material/WhatsApp";
import {
  listerLivraisons, creerLivraison, fermerLivraison, listerDiffusion,
} from "../api/client";
import BoutonCopier from "./BoutonCopier";
import { useT } from "../i18n";

// La livraison professionnelle, côté organisateur.
//
// Deux gestes seulement : confier un lien, puis prévenir la salle. Tout le
// reste (le dépôt, le crédit) se fait sans lui.
export default function LivraisonPanel({ id }) {
  const { t } = useT();
  const [donnees, setDonnees] = useState(null);
  const [nom, setNom] = useState("");
  const [err, setErr] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [diffusion, setDiffusion] = useState(null);

  const charger = useCallback(() => {
    listerLivraisons(id).then(setDonnees).catch((e) => setErr(e.message));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);

  const confier = async () => {
    setEnvoi(true); setErr("");
    try { await creerLivraison(id, nom); setNom(""); charger(); }
    catch (e) { setErr(e.message); } finally { setEnvoi(false); }
  };

  const fermer = async (l) => {
    try { await fermerLivraison(id, l.id); charger(); }
    catch (e) { setErr(e.message); }
  };

  const ouvrirDiffusion = async () => {
    try { setDiffusion(await listerDiffusion(id)); }
    catch (e) { setErr(e.message); }
  };

  if (!donnees) return null;

  // Éteinte tant que la position juridique du prestataire n'est pas écrite et
  // que les professionnels n'ont pas dit oui. On le dit, on ne le cache pas
  // derrière un onglet vide.
  if (!donnees.ouvert) {
    return <Alert severity="info">{t("livr.panelClosed")}</Alert>;
  }

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {donnees.venus > 0
          ? t("livr.panelIntro", { n: donnees.venus })
          : t("livr.panelIntroNoGuests")}
      </Typography>

      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

      <Stack direction={{ xs: "column", sm: "row" }} spacing={1} mb={3}>
        <TextField size="small" fullWidth value={nom} onChange={(e) => setNom(e.target.value)}
          label={t("livr.nameLabel")} placeholder={t("livr.namePlaceholder")} />
        <Button variant="contained" startIcon={<PhotoCameraIcon />}
          onClick={confier} disabled={envoi || !nom.trim()}>
          {t("livr.entrust")}
        </Button>
      </Stack>

      {donnees.livraisons.length === 0 ? (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic" }}>
          {t("livr.panelEmpty")}
        </Typography>
      ) : (
        <Stack spacing={2}>
          {donnees.livraisons.map((l) => (
            <Paper key={l.id} variant="outlined"
              sx={{ p: 2, opacity: l.fermee ? 0.55 : 1 }}>
              <Stack direction="row" alignItems="center" spacing={1}
                mb={l.lien ? 1.5 : 0}>
                <PhotoCameraIcon fontSize="small"
                  color={l.fermee ? "disabled" : "primary"} />
                <Typography sx={{ flex: 1 }} fontWeight={600}>{l.nom}</Typography>
                <Chip size="small"
                  variant={l.a_livre ? "filled" : "outlined"}
                  color={l.a_livre ? "success" : "default"}
                  label={l.a_livre
                    ? t("livr.deliveredCount", { n: l.photos, max: l.plafond })
                    : t("livr.awaiting")} />
                {!l.fermee && (
                  <Tooltip title={t("livr.close")}>
                    <IconButton size="small" onClick={() => fermer(l)}>
                      <BlockIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}
              </Stack>
              {l.lien && (
                <Stack direction="row" spacing={1} alignItems="center">
                  <TextField size="small" fullWidth value={l.lien}
                    InputProps={{ readOnly: true }} />
                  <BoutonCopier valeur={l.lien} />
                </Stack>
              )}
            </Paper>
          ))}
        </Stack>
      )}

      {/* « On ne livre pas à une personne, on livre à une salle. » */}
      {donnees.venus > 0 && (
        <Box sx={{ mt: 3 }}>
          <Button variant="outlined" startIcon={<WhatsAppIcon />}
            onClick={ouvrirDiffusion}>
            {t("livr.announce", { n: donnees.venus })}
          </Button>
        </Box>
      )}

      <Alert severity="info" sx={{ mt: 3 }}>{t("livr.panelCreditNote")}</Alert>

      <Dialog open={!!diffusion} onClose={() => setDiffusion(null)}
        fullWidth maxWidth="sm">
        <DialogTitle>{t("livr.announceTitle")}</DialogTitle>
        <DialogContent dividers>
          <Typography variant="body2" color="text.secondary" mb={2}>
            {t("livr.announceHelp")}
          </Typography>
          <List dense>
            {(diffusion || []).map((d) => (
              <ListItem key={d.lien}
                secondaryAction={<BoutonCopier valeur={d.lien} />}>
                <ListItemText primary={d.nom} secondary={d.telephone || "—"} />
              </ListItem>
            ))}
          </List>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDiffusion(null)}>{t("ed.close")}</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
