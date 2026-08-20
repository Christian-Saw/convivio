import { useState } from "react";
import {
  Box, Typography, Stack, Chip, Switch, FormControlLabel, Paper,
} from "@mui/material";
import { pagneImageUrl, rsvpPagne } from "../api/client";
import { useT } from "../i18n";

// « Aux couleurs des tiens » — l'aso-ebi, côté invité.
//
// Le point le plus important est ce que ce composant NE fait pas : il ne dit
// pas « portez du turquoise ». La page entière est déjà teintée du turquoise
// du groupe avant qu'on lise quoi que ce soit (voir l'accent appliqué par le
// parent). Ici on ne fait que nommer l'appartenance :
//
//   « Vous porterez ces couleurs avec 40 autres proches de la mariée. »
//
// On ne reçoit pas une consigne, on découvre qu'on fait partie d'une
// délégation. Sans ce cadrage, il ne reste qu'un champ « dress code » froid —
// et l'idée redevient un caillou.
export default function ParureGroupe({ id, code, parure, taille, confirmeInitial }) {
  const { t } = useT();
  const [confirme, setConfirme] = useState(!!confirmeInitial);
  const [envoi, setEnvoi] = useState(false);

  if (!parure) return null;

  const basculer = async (e) => {
    const v = e.target.checked;
    setConfirme(v); setEnvoi(true);
    try { await rsvpPagne(id, code, v); }
    catch { setConfirme(!v); }   // rollback silencieux : ce n'est pas critique
    finally { setEnvoi(false); }
  };

  // « avec 40 autres » : on retire l'invité lui-même du compte.
  const autres = Math.max(0, (taille || 0) - 1);

  return (
    <Paper variant="outlined"
      sx={{ p: 2, mb: 2, textAlign: "left",
        borderColor: parure.couleur || "divider", borderWidth: 2 }}>
      <Stack direction="row" spacing={2} alignItems="center">
        {/* Le tissu lui-même. Une couleur nommée ne dit rien à personne ;
            un wax se reconnaît d'un coup d'œil chez la vendeuse. */}
        {parure.pagne ? (
          <Box component="img" src={pagneImageUrl(id, parure.pagne)} alt=""
            sx={{ width: 72, height: 72, borderRadius: 2, objectFit: "cover",
              flexShrink: 0, border: "1px solid", borderColor: "divider" }} />
        ) : parure.couleur ? (
          <Box sx={{ width: 72, height: 72, borderRadius: 2, flexShrink: 0,
            bgcolor: parure.couleur, border: "1px solid", borderColor: "divider" }} />
        ) : null}

        <Box sx={{ flex: 1 }}>
          <Typography variant="subtitle2" fontWeight={700}>
            {t("pagne.delegation", { cote: parure.cote })}
          </Typography>
          {autres > 0 && (
            <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.6 }}>
              {t("pagne.withOthers", { n: autres })}
            </Typography>
          )}
          {parure.limite && (
            <Chip size="small" variant="outlined" sx={{ mt: 1 }}
              label={t("pagne.deadline", { d: parure.limite })} />
          )}
        </Box>
      </Stack>

      {/* Déclaratif et réversible. Personne ne vérifie — le but n'est pas de
          contrôler les gens, c'est d'éviter 55 relances WhatsApp. */}
      <FormControlLabel sx={{ mt: 1 }}
        control={<Switch checked={confirme} onChange={basculer} disabled={envoi} />}
        label={<Typography variant="body2">{t("pagne.iHaveMine")}</Typography>} />
    </Paper>
  );
}
