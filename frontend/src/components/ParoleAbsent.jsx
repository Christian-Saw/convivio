import { useState } from "react";
import {
  Box, Typography, TextField, Button, Stack, Alert, Fade,
} from "@mui/material";
import { rsvpBenir } from "../api/client";
import { useT } from "../i18n";

// « La parole des absents » — le mur qu'on ne construit pas devient un pont.
//
// Dans tous les outils de mariage du monde, l'écran du refus est l'endroit le
// moins aimé : « Merci, dommage », rideau. Personne ne le dessine avec soin.
// Ici il devient le moment le plus émouvant du produit.
//
// Ce n'est PAS un livre d'or — tiède, générique, pour ceux qui viennent. On
// cueille précisément la parole de celui qui ne peut pas venir, à l'instant
// exact où il vient de le dire. Le « non » de la logistique devient un
// « présent·e autrement » du cœur.
//
// Discipline : rien n'est obligatoire. Un invité a le droit de dire non et de
// s'en aller. La proposition s'offre, elle ne réclame pas.
export default function ParoleAbsent({ id, code, initial = "" }) {
  const { t } = useT();
  const [texte, setTexte] = useState(initial);
  const [envoye, setEnvoye] = useState(!!initial);
  const [modifie, setModifie] = useState(false);
  const [charge, setCharge] = useState(false);
  const [err, setErr] = useState("");

  const envoyer = async () => {
    setCharge(true); setErr("");
    try {
      await rsvpBenir(id, code, texte);
      setEnvoye(true); setModifie(false);
    } catch (e) { setErr(e.message); } finally { setCharge(false); }
  };

  if (envoye && !modifie) {
    return (
      <Fade in>
        <Box sx={{ mt: 3, textAlign: "center" }}>
          <Typography variant="body1" sx={{ fontStyle: "italic", lineHeight: 1.8 }}>
            « {texte} »
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
            {t("absent.delivered")}
          </Typography>
          <Button variant="text" size="small" sx={{ mt: 1 }}
            onClick={() => setModifie(true)}>
            {t("absent.editWords")}
          </Button>
        </Box>
      </Fade>
    );
  }

  return (
    <Fade in>
      <Box sx={{ mt: 3, textAlign: "left" }}>
        {/* La phrase qui fait tout. Elle ne demande pas un « message » : elle
            dit à quelqu'un que son absence n'est pas son effacement. */}
        <Typography variant="body1" sx={{ mb: 2, lineHeight: 1.8 }}>
          {t("absent.invite")}
        </Typography>

        {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

        <TextField
          value={texte}
          onChange={(e) => setTexte(e.target.value.slice(0, 1000))}
          placeholder={t("absent.placeholder")}
          fullWidth multiline minRows={3} autoFocus
          inputProps={{ maxLength: 1000 }}
        />
        <Stack direction="row" spacing={1} sx={{ mt: 2 }} justifyContent="flex-end">
          <Button variant="contained" onClick={envoyer}
            disabled={charge || !texte.trim()}>
            {charge ? t("rsvp.sending") : t("absent.send")}
          </Button>
        </Stack>
      </Box>
    </Fade>
  );
}
