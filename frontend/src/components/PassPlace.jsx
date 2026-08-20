import { Box, Typography } from "@mui/material";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import PlaceIcon from "@mui/icons-material/Place";
import { useT } from "../i18n";

// « La Place » — le petit rituel d'anticipation du pass vivant.
//
// Avant le jour J : une place scellée. On sait qu'elle existe, on ne sait pas
// laquelle. Le matin de l'événement, elle s'ouvre. Dans une culture où le
// placement à table est un honneur, ce dévoilement touche juste — et c'est le
// moment « je veux le même pour mon mariage ».
//
// Le scellement est décidé par le SERVEUR (pass_vivant.py) : avant le jour J,
// le nom de la table n'est pas dans la réponse. Ce composant ne fait
// qu'habiller un fait, il ne cache rien lui-même.
export default function PassPlace({ table, scellee }) {
  const { t } = useT();
  if (!table && !scellee) return null;

  const ouverte = !!table;
  return (
    <Box
      sx={{
        my: 2, px: 2.5, py: 2, borderRadius: 3, display: "inline-block",
        minWidth: 210,
        bgcolor: ouverte ? "action.hover" : "transparent",
        border: "1px solid",
        borderColor: ouverte ? "divider" : "action.disabled",
        borderStyle: ouverte ? "solid" : "dashed",
        // Une seule respiration à l'ouverture, pas une animation permanente :
        // le pass est un objet utile, pas une vitrine.
        animation: ouverte ? "placeOuverte 700ms ease-out" : "none",
        "@keyframes placeOuverte": {
          from: { opacity: 0, transform: "scale(0.94)" },
          to: { opacity: 1, transform: "scale(1)" },
        },
        "@media (prefers-reduced-motion: reduce)": { animation: "none" },
      }}
    >
      {ouverte ? (
        <>
          <PlaceIcon fontSize="small" color="primary" />
          <Typography variant="caption" color="text.secondary" display="block">
            {t("rsvp.yourSeat")}
          </Typography>
          <Typography variant="h6" fontWeight={800} color="primary.dark">
            {table}
          </Typography>
        </>
      ) : (
        <>
          <LockOutlinedIcon fontSize="small" sx={{ color: "text.disabled" }} />
          <Typography variant="body2" color="text.secondary" sx={{ fontStyle: "italic" }}>
            {t("pass.seatSealed")}
          </Typography>
          <Typography variant="caption" color="text.disabled" display="block">
            {t("pass.seatSealedHint")}
          </Typography>
        </>
      )}
    </Box>
  );
}
