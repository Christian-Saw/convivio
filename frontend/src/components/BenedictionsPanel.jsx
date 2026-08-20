import { useEffect, useState, useCallback } from "react";
import {
  Box, Paper, Typography, Stack, IconButton, Tooltip, Alert, Divider,
} from "@mui/material";
import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";
import { listerBenedictions, masquerBenediction } from "../api/client";
import { useT } from "../i18n";

// Les vœux reçus, côté mariés.
//
// Ce panneau porte aussi le dénominateur honnête : combien de personnes ont
// décliné. Si ce nombre est proche de zéro (une cérémonie civile où tout le
// monde vient), la fonctionnalité est un poids mort — et il faut pouvoir le
// constater, pas l'espérer. C'est la mesure recommandée par l'idée elle-même,
// posée directement dans l'écran plutôt que dans une requête SQL oubliée.
export default function BenedictionsPanel({ id }) {
  const { t } = useT();
  const [donnees, setDonnees] = useState(null);
  const [err, setErr] = useState("");

  const charger = useCallback(() => {
    listerBenedictions(id).then(setDonnees).catch((e) => setErr(e.message));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);

  const basculer = async (b) => {
    try {
      await masquerBenediction(id, b.invite_id, !b.masquee);
      charger();
    } catch (e) { setErr(e.message); }
  };

  if (err) return <Alert severity="error">{err}</Alert>;
  if (!donnees) return null;

  const { benedictions, absents, recues } = donnees;

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {absents === 0
          ? t("absent.panelNoDeclines")
          : t("absent.panelCount", { n: recues, a: absents })}
      </Typography>

      {benedictions.length === 0 ? (
        <Typography variant="body2" color="text.disabled" sx={{ fontStyle: "italic" }}>
          {t("absent.panelEmpty")}
        </Typography>
      ) : (
        <Stack spacing={2}>
          {benedictions.map((b) => (
            <Paper key={b.invite_id} variant="outlined"
              sx={{ p: 2, opacity: b.masquee ? 0.5 : 1 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={1}>
                <Box sx={{ flex: 1 }}>
                  <Typography variant="body1" sx={{ fontStyle: "italic", lineHeight: 1.8 }}>
                    « {b.texte} »
                  </Typography>
                  <Divider sx={{ my: 1 }} />
                  <Typography variant="caption" color="text.secondary">
                    {b.auteur}
                  </Typography>
                </Box>
                {/* Masquer, jamais effacer : les mariés décident de ce qu'on
                    montre, pas de ce qui a été dit. */}
                <Tooltip title={b.masquee ? t("absent.unhide") : t("absent.hide")}>
                  <IconButton size="small" onClick={() => basculer(b)}>
                    {b.masquee ? <VisibilityOffIcon fontSize="small" />
                      : <VisibilityIcon fontSize="small" />}
                  </IconButton>
                </Tooltip>
              </Stack>
            </Paper>
          ))}
        </Stack>
      )}

      {/* La bénédiction vit sur l'invité : elle part avec la purge des 6 mois.
          On ne prolonge pas la conservation en douce — on prévient, et
          l'export CSV emporte les mots. */}
      {benedictions.length > 0 && (
        <Alert severity="info" sx={{ mt: 3 }}>{t("absent.panelPurgeNote")}</Alert>
      )}
    </Box>
  );
}
