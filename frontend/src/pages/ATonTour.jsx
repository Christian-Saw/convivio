import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Box, Paper, Typography, Button, Alert, CircularProgress, Avatar,
} from "@mui/material";
import FavoriteIcon from "@mui/icons-material/Favorite";
import { voirDon } from "../api/client";
import { useT } from "../i18n";

// « À ton tour » — la page que découvre le filleul.
//
// Elle ne dit jamais « Convivio vous offre ». Elle dit « Awa & Ibrahim vous
// souhaitent d'être les prochains ». Ce sont les mariés qui donnent ; la
// plateforme n'est que le geste. Si notre logo prend le dessus, ce n'est plus
// une bénédiction, c'est une publicité — et l'idée est morte.
export default function ATonTour() {
  const { t } = useT();
  const { jeton } = useParams();
  const nav = useNavigate();
  const [don, setDon] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    voirDon(jeton).then(setDon).catch((e) => setErr(e.message));
  }, [jeton]);

  const accepter = () => {
    // Le jeton voyage jusqu'à l'inscription : c'est là qu'il se rattache au
    // compte. Il ne se consomme qu'au premier événement réellement créé.
    nav(`/inscription?don=${encodeURIComponent(jeton)}`);
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 2 }}>
      <Paper elevation={3} sx={{ p: 4, width: 460, maxWidth: "94vw", textAlign: "center" }}>
        {err ? (
          <Alert severity="info">{err}</Alert>
        ) : !don ? (
          <CircularProgress />
        ) : (
          <>
            <Avatar sx={{ bgcolor: "primary.main", width: 56, height: 56, mx: "auto", mb: 2 }}>
              <FavoriteIcon />
            </Avatar>

            {/* La phrase entière de l'idée. C'est elle le produit — le reste
                n'est que de la plomberie de coupon. */}
            <Typography variant="h6" sx={{ lineHeight: 1.7, mb: 1 }}>
              {don.pour
                ? t("don.blessingNamed", { de: don.de, pour: don.pour })
                : t("don.blessing", { de: don.de })}
            </Typography>
            <Typography variant="body1" color="primary" fontWeight={700} sx={{ mb: 3 }}>
              {t("don.giftLine")}
            </Typography>

            <Button variant="contained" size="large" fullWidth onClick={accepter}>
              {t("don.accept")}
            </Button>
            <Typography variant="caption" color="text.secondary" display="block" mt={2}>
              {t("don.noCard")}
            </Typography>
          </>
        )}
      </Paper>
    </Box>
  );
}
