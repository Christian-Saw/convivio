import { Box, Typography, Stack, Button } from "@mui/material";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import FavoriteIcon from "@mui/icons-material/Favorite";
import { useT } from "../i18n";

// Le pass, APRÈS la fête.
//
// C'est la phase qui coûte le moins et rapporte le plus : l'invité revient de
// lui-même le lendemain pour voir les photos, et c'est exactement le moment où
// il se demande « comment j'ai le même pour le mien ? ». Le lien vers la
// galerie fait le travail ; le CTA viral vit déjà sur la galerie elle-même —
// on ne le duplique pas ici, on ne veut pas d'un pass qui vend.
export default function PassApres({ id, ev }) {
  const { t } = useT();
  return (
    <Box>
      <FavoriteIcon sx={{ fontSize: 44, color: "primary.main" }} />
      <Typography variant="h6" mt={1} gutterBottom>{t("pass.afterTitle")}</Typography>
      <Typography color="text.secondary" mb={3}>{t("pub.passed")}</Typography>

      <Stack spacing={1}>
        {ev.galerie_active !== false && (
          <Button variant="contained" size="large" startIcon={<PhotoLibraryIcon />}
            onClick={() => window.open(`/galerie/${id}`, "_blank")}>
            {t("pass.reliveTheNight")}
          </Button>
        )}
        <Button variant="text" size="small"
          onClick={() => window.open(`/e/${id}`, "_blank")}>
          {t("rsvp.viewProgram")}
        </Button>
      </Stack>
    </Box>
  );
}
