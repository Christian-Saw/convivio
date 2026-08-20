import { useEffect, useState, useCallback } from "react";
import {
  Box, Typography, Stack, Paper, TextField, Button, Alert, Chip,
} from "@mui/material";
import FavoriteIcon from "@mui/icons-material/Favorite";
import { listerDons, creerDon } from "../api/client";
import BoutonCopier from "./BoutonCopier";
import { useT } from "../i18n";

// « À ton tour », côté mariés.
//
// Deux cadeaux, pas plus. Le plafond n'est pas une limite technique qu'on
// s'excuserait d'avoir : c'est le produit. Un honneur qu'on distribue à deux
// personnes est un honneur ; le même distribué à deux cents est du spam.
//
// Ce que l'écran ne montre PAS, volontairement : qui a accepté. Les mariés ont
// offert, ils n'ont pas acheté un carnet d'adresses. On dit « accepté », on ne
// dit jamais « par jean@exemple.com ».
export default function DonsPanel({ id }) {
  const { t } = useT();
  const [donnees, setDonnees] = useState(null);
  const [pour, setPour] = useState("");
  const [err, setErr] = useState("");
  const [envoi, setEnvoi] = useState(false);

  const charger = useCallback(() => {
    listerDons(id).then(setDonnees).catch((e) => setErr(e.message));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);

  const offrir = async () => {
    setEnvoi(true); setErr("");
    try { await creerDon(id, pour); setPour(""); charger(); }
    catch (e) { setErr(e.message); } finally { setEnvoi(false); }
  };

  if (!donnees) return null;
  const { dons, restants, max } = donnees;

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {t("don.panelIntro", { max })}
      </Typography>

      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

      {restants > 0 && (
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} mb={3}>
          <TextField size="small" fullWidth value={pour} onChange={(e) => setPour(e.target.value)}
            label={t("don.forLabel")} placeholder={t("don.forPlaceholder")} />
          <Button variant="contained" startIcon={<FavoriteIcon />}
            onClick={offrir} disabled={envoi}>
            {t("don.offer", { n: restants })}
          </Button>
        </Stack>
      )}

      {dons.length === 0 ? (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic" }}>
          {t("don.panelEmpty")}
        </Typography>
      ) : (
        <Stack spacing={2}>
          {dons.map((d) => (
            <Paper key={d.id} variant="outlined" sx={{ p: 2 }}>
              <Stack direction="row" alignItems="center" spacing={1} mb={d.lien ? 1.5 : 0}>
                <FavoriteIcon fontSize="small" color="primary" />
                <Typography sx={{ flex: 1 }} fontWeight={600}>
                  {d.pour || t("don.forSomeone")}
                </Typography>
                {/* L'attribution honnête : accepté ≠ a réellement organisé.
                    C'est le second chiffre qui dit si la boucle compose. */}
                {d.a_organise
                  ? <Chip size="small" color="success" label={t("don.organised")} />
                  : d.accepte
                    ? <Chip size="small" label={t("don.accepted")} />
                    : <Chip size="small" variant="outlined" label={t("don.pending")} />}
              </Stack>
              {d.lien && (
                <Stack direction="row" spacing={1} alignItems="center">
                  <TextField size="small" fullWidth value={d.lien}
                    InputProps={{ readOnly: true }} />
                  <BoutonCopier valeur={d.lien} />
                </Stack>
              )}
            </Paper>
          ))}
        </Stack>
      )}

      <Alert severity="info" sx={{ mt: 3 }}>{t("don.panelNote")}</Alert>
    </Box>
  );
}
