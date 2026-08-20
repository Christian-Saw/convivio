import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import {
  Box, Paper, Typography, Alert, Avatar, CircularProgress,
} from "@mui/material";
import VpnKeyIcon from "@mui/icons-material/VpnKey";
import {
  reclamerCle, empreinteAppareil, scanCodes, scanVerifier, scanConfirmer,
} from "../api/client";
import { ScanneurUI } from "./Scanner";
import { useT } from "../i18n";

// L'agent scanne le QR tendu par l'organisateur avec l'appareil photo de son
// téléphone : cette page s'ouvre, la clé se lie à CET appareil, et le scanner
// démarre — déjà nommé.
//
// Aucune application à installer, aucun code à retenir, aucune explication à
// donner à 19h15 dans un hall bondé. Le geste est le même que celui que
// l'agent va répéter 200 fois dans la soirée : il scanne.
export default function ClePorte() {
  const { t } = useT();
  const { id } = useParams();
  const [params] = useSearchParams();
  const [token, setToken] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    const invitation = params.get("i");
    if (!invitation) { setErr(t("cle.missing")); return; }
    // L'empreinte reste locale ; le serveur n'en voit qu'un condensé.
    reclamerCle(id, invitation, empreinteAppareil())
      .then((r) => setToken(r.token))
      .catch((e) => setErr(e.message));
  }, [id, params, t]);

  // ScanneurUI est repris TEL QUEL : le geste à la porte ne bouge pas d'un
  // millimètre. C'est la discipline de registre A de cette idée — tout ce qui
  // ajoute une étape à 19h15 avec 60 personnes dans le hall est à couper.
  if (token) {
    return (
      <ScanneurUI
        id={id}
        onRetour={() => setToken(null)}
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
        <Avatar sx={{ bgcolor: "primary.main", width: 48, height: 48, mx: "auto", mb: 2 }}>
          <VpnKeyIcon />
        </Avatar>
        {err ? (
          <>
            <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>
            {/* Une clé qui tombe ne doit jamais fermer la porte : on dit à
                l'agent quoi faire, tout de suite. */}
            <Typography variant="body2" color="text.secondary">
              {t("cle.askAnother")}
            </Typography>
          </>
        ) : (
          <>
            <CircularProgress size={28} />
            <Typography variant="body2" color="text.secondary" mt={2}>
              {t("cle.claiming")}
            </Typography>
          </>
        )}
      </Paper>
    </Box>
  );
}
