import { Box, Typography, Stack, Button, Divider } from "@mui/material";
import PlaceIcon from "@mui/icons-material/Place";
import ScheduleIcon from "@mui/icons-material/Schedule";
import { API_BASE } from "../api/client";
import { useT } from "../i18n";
import PassPlace from "./PassPlace";

// Le pass, le JOUR J — registre A, sans compromis.
//
// À 19h15, avec soixante personnes dans le hall, l'invité a besoin de trois
// choses et de rien d'autre : son QR, l'heure, l'adresse. Le formulaire RSVP
// n'a plus de raison d'être — on ne demande pas à quelqu'un qui est déjà
// devant la porte s'il compte venir.
//
// Le QR est servi par le serveur (`/api/rsvp/:id/:code/qr.png`), pas rendu en
// JavaScript : une image se garde en cache, s'affiche sans réseau une fois
// chargée, et se capture en photo. Le geste le plus fragile du jour J —
// retrouver l'invitation reçue sur WhatsApp trois semaines plus tôt —
// disparaît.
export default function PassJourJ({ id, code, ev, invite }) {
  const { t } = useT();
  const lieu = ev.lieu_reception || ev.lieu_ceremonie;
  const heure = ev.heure_reception || ev.heure;

  return (
    <Box>
      <Typography variant="overline" color="primary" fontWeight={700}>
        {t("pass.todayIsTheDay")}
      </Typography>
      <Typography variant="h6" sx={{ mb: 0.5 }}>
        {invite.prenom || invite.nom}
      </Typography>

      {/* Le QR, plein cadre, sur fond blanc franc : lisible en plein soleil et
          sous les néons d'un hall. Aucun habillage, aucune couleur de thème —
          un lecteur de QR n'a que faire de notre charte graphique. */}
      <Box
        sx={{
          my: 2, p: 2, bgcolor: "#fff", borderRadius: 2, display: "inline-block",
          border: "1px solid", borderColor: "divider",
        }}
      >
        <Box
          component="img"
          src={`${API_BASE}/api/rsvp/${id}/${code}/qr.png`}
          alt={t("pass.qrAlt")}
          sx={{ width: 240, height: 240, display: "block" }}
        />
      </Box>
      <Typography variant="caption" color="text.secondary" display="block">
        {t("pass.showAtDoor")}
      </Typography>

      <PassPlace table={invite.table} scellee={invite.table_scellee} />

      <Divider sx={{ my: 2 }} />

      <Stack spacing={1} alignItems="center">
        {heure && (
          <Stack direction="row" spacing={0.5} alignItems="center">
            <ScheduleIcon fontSize="small" color="action" />
            <Typography variant="body2">{heure}</Typography>
          </Stack>
        )}
        {lieu && (
          <>
            <Stack direction="row" spacing={0.5} alignItems="center">
              <PlaceIcon fontSize="small" color="action" />
              <Typography variant="body2">{lieu}</Typography>
            </Stack>
            <Button size="small" variant="outlined"
              href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(lieu)}`}
              target="_blank" rel="noopener">
              {t("pub.directions")}
            </Button>
          </>
        )}
      </Stack>
    </Box>
  );
}
