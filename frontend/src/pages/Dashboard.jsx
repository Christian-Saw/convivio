import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Grid, Card, CardActionArea, CardContent, CardActions, Typography, Button, Box,
  Chip, Stack, Skeleton, Alert, TextField, IconButton, Tooltip,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import EventIcon from "@mui/icons-material/Event";
import CelebrationIcon from "@mui/icons-material/Celebration";
import PaidIcon from "@mui/icons-material/Paid";
import UpcomingIcon from "@mui/icons-material/Upcoming";
import FavoriteIcon from "@mui/icons-material/Favorite";
import CakeIcon from "@mui/icons-material/Cake";
import LocalFloristIcon from "@mui/icons-material/LocalFlorist";
import DiamondIcon from "@mui/icons-material/Diamond";
import CampaignIcon from "@mui/icons-material/Campaign";
import MusicNoteIcon from "@mui/icons-material/MusicNote";
import QrCodeScannerIcon from "@mui/icons-material/QrCodeScanner";
import ShareIcon from "@mui/icons-material/Share";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import { motion } from "framer-motion";
import dayjs from "dayjs";
import { api } from "../api/client";
import { track } from "../analytics";
import { useAuth } from "../auth/AuthContext";
import { useT } from "../i18n";
import Tilt from "../components/Tilt";
import StatCard from "../components/StatCard";
import EmptyState from "../components/EmptyState";
import { containerStagger, itemRise } from "../anim/transitions";

const MotionGrid = motion(Grid);

const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

// Icône par type d'événement (le libellé est traduit via i18n).
const TYPE_ICONS = {
  mariage: <FavoriteIcon fontSize="small" />,
  anniversaire: <CakeIcon fontSize="small" />,
  bapteme: <LocalFloristIcon fontSize="small" />,
  gala: <DiamondIcon fontSize="small" />,
  conference: <CampaignIcon fontSize="small" />,
  concert: <MusicNoteIcon fontSize="small" />,
};
const iconeType = (type) => TYPE_ICONS[type] || <CelebrationIcon fontSize="small" />;

function compteARebours(t, dateStr) {
  if (!dateStr) return null;
  const d = dayjs(dateStr).startOf("day");
  if (!d.isValid()) return null;
  const j = d.diff(dayjs().startOf("day"), "day");
  if (j < 0) return { label: t("dash.past"), color: "default" };
  if (j === 0) return { label: t("dash.today"), color: "secondary" };
  if (j === 1) return { label: t("dash.tomorrow"), color: "secondary" };
  return { label: t("dash.inDays", { n: j }), color: "secondary" };
}

export default function Dashboard() {
  const { t } = useT();
  const nav = useNavigate();
  const { compte } = useAuth();
  const labelType = (type) => (TYPE_ICONS[type] ? t(`type.${type}`) : (cap(type) || t("type.event")));
  const labelPlan = (p) => ({ gratuit: "dash.planGratuit", essentiel: "dash.planEssentiel",
    prestige: "dash.planPrestige" }[p] ? t({ gratuit: "dash.planGratuit", essentiel: "dash.planEssentiel",
    prestige: "dash.planPrestige" }[p]) : cap(p));
  const [evenements, setEvenements] = useState([]);
  const [charge, setCharge] = useState(true);
  const [erreur, setErreur] = useState("");
  const [recherche, setRecherche] = useState("");

  const recharger = () => api.listerEvenements().then(setEvenements).catch((e) => setErreur(e.message));
  useEffect(() => { recharger().finally(() => setCharge(false)); }, []);

  const payes = evenements.filter((e) => e.statut_paiement === "paye").length;
  const aVenir = evenements.filter((e) => e.date_ceremonie &&
    dayjs(e.date_ceremonie).startOf("day").diff(dayjs().startOf("day"), "day") >= 0).length;
  const prenom = (compte?.nom || compte?.email || "").split(/[ @]/)[0];

  const titreDe = (ev) => ev.titre || [ev.nom_marie, ev.nom_mariee].filter(Boolean).join(" & ") || t("dash.untitled");

  // Tri : à venir d'abord (par date croissante), puis sans date / passés.
  const triees = [...evenements].sort((a, b) => {
    const da = a.date_ceremonie ? dayjs(a.date_ceremonie).valueOf() : Infinity;
    const dbb = b.date_ceremonie ? dayjs(b.date_ceremonie).valueOf() : Infinity;
    return da - dbb;
  });
  const liste = triees.filter((e) =>
    titreDe(e).toLowerCase().includes(recherche.trim().toLowerCase()));

  const dupliquer = async (ev) => {
    try {
      await api.creerEvenement({
        type: ev.type, titre: ev.titre ? `${ev.titre} ${t("dash.copySuffix")}` : "",
        sous_titre: ev.sous_titre, nom_marie: ev.nom_marie, nom_mariee: ev.nom_mariee,
        lieu_ceremonie: ev.lieu_ceremonie, lieu_reception: ev.lieu_reception,
        theme_id: ev.theme_id, couleur_primaire: ev.couleur_primaire,
        couleur_secondaire: ev.couleur_secondaire, devise: ev.devise,
      });
      track("evenement_cree", { type: ev.type, source: "duplication" }); // N2
      recharger();
    } catch (e) { setErreur(e.message); }
  };

  return (
    <Box>
      <Box mb={3}>
        <Typography variant="h4">
          {prenom ? t("dash.greeting", { name: prenom }) : t("dash.greetingNoName")}
        </Typography>
        <Typography variant="body2" color="text.secondary" mt={0.5}>
          {dayjs().format("dddd D MMMM YYYY")} — {t("dash.subtitle")}
        </Typography>
      </Box>

      {!charge && evenements.length > 0 && (
        <Grid container spacing={2} mb={3}>
          <Grid item xs={12} sm={4}>
            <StatCard label={t("dash.statEvents")} value={evenements.length} icon={<CelebrationIcon />} />
          </Grid>
          <Grid item xs={12} sm={4}>
            <StatCard label={t("dash.statPaid")} value={payes} icon={<PaidIcon />} />
          </Grid>
          <Grid item xs={12} sm={4}>
            <StatCard label={t("dash.statUpcoming")} value={aVenir} icon={<UpcomingIcon />} />
          </Grid>
        </Grid>
      )}

      <Stack direction="row" justifyContent="space-between" alignItems="center" mb={2} gap={1} flexWrap="wrap">
        <Typography variant="h6">{t("dash.myEvents")}</Typography>
        <Button variant="contained" startIcon={<AddIcon />}
          onClick={() => nav("/evenements/nouveau")}>
          {t("dash.newEvent")}
        </Button>
      </Stack>

      {!charge && evenements.length > 4 && (
        <TextField size="small" fullWidth placeholder={t("dash.search")}
          value={recherche} onChange={(e) => setRecherche(e.target.value)} sx={{ mb: 2 }} />
      )}

      {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}

      {charge ? (
        <Grid container spacing={2}>
          {[0, 1, 2].map((i) => (
            <Grid item xs={12} sm={6} md={4} key={i}>
              <Card variant="outlined"><CardContent>
                <Skeleton variant="text" width="70%" height={32} />
                <Skeleton variant="text" width="40%" />
                <Stack direction="row" spacing={1} mt={1.5}>
                  <Skeleton variant="rounded" width={64} height={24} />
                  <Skeleton variant="rounded" width={64} height={24} />
                </Stack>
              </CardContent></Card>
            </Grid>
          ))}
        </Grid>
      ) : evenements.length === 0 ? (
        <EmptyState
          icon={<EventIcon />}
          title={t("dash.emptyTitle")}
          description={t("dash.emptyDesc")}
          actionLabel={t("dash.emptyAction")}
          startIcon={<AddIcon />}
          onAction={() => nav("/evenements/nouveau")}
        />
      ) : (
        <MotionGrid container spacing={2} variants={containerStagger} initial="initial" animate="animate">
          {liste.map((ev) => {
            const cd = compteARebours(t, ev.date_ceremonie);
            const icone = iconeType(ev.type);
            const couleur = ev.couleur_primaire || "#2563EB";
            return (
              <Grid item xs={12} sm={6} md={4} key={ev.id}>
                <motion.div variants={itemRise}>
                  <Tilt>
                    <Card variant="outlined" sx={{ overflow: "hidden", height: "100%",
                      display: "flex", flexDirection: "column" }}>
                      <CardActionArea onClick={() => nav(`/evenements/${ev.id}`)} sx={{ flexGrow: 1 }}>
                        <Box sx={{ height: 8, bgcolor: couleur }} />
                        <CardContent>
                          <Stack direction="row" spacing={1} alignItems="center" mb={0.5}>
                            <Box sx={{ color: couleur, display: "flex" }}>{icone}</Box>
                            <Typography variant="caption" color="text.secondary">{labelType(ev.type)}</Typography>
                          </Stack>
                          <Typography variant="h6" noWrap>{titreDe(ev)}</Typography>
                          <Typography variant="body2" color="text.secondary">
                            {ev.date_ceremonie ? dayjs(ev.date_ceremonie).format("D MMMM YYYY") : t("dash.dateTBD")}
                          </Typography>
                          <Stack direction="row" spacing={1} mt={1.5} flexWrap="wrap" gap={1}>
                            {cd && <Chip size="small" label={cd.label} color={cd.color} />}
                            <Chip size="small" label={labelPlan(ev.plan)}
                              color={ev.plan === "gratuit" ? "default" : "secondary"} variant="outlined" />
                            <Chip size="small"
                              label={ev.statut_paiement === "paye" ? t("dash.paid") : t("dash.unpaid")}
                              color={ev.statut_paiement === "paye" ? "success" : "warning"} variant="outlined" />
                          </Stack>
                        </CardContent>
                      </CardActionArea>
                      <CardActions sx={{ px: 1.5, pb: 1.5, pt: 0, justifyContent: "flex-end" }}>
                        <Tooltip title={t("dash.publicPage")}>
                          <IconButton size="small" aria-label={t("dash.publicPage")}
                            onClick={() => window.open(`/e/${ev.id}`, "_blank")}>
                            <ShareIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title={t("dash.scannerTip")}>
                          <IconButton size="small" aria-label={t("dash.scannerTip")}
                            onClick={() => nav(`/evenements/${ev.id}/scanner`)}>
                            <QrCodeScannerIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title={t("dash.duplicate")}>
                          <IconButton size="small" aria-label={t("dash.duplicate")}
                            onClick={() => dupliquer(ev)}>
                            <ContentCopyIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </CardActions>
                    </Card>
                  </Tilt>
                </motion.div>
              </Grid>
            );
          })}
          {liste.length === 0 && (
            <Grid item xs={12}>
              <Typography color="text.secondary" sx={{ py: 2 }}>{t("dash.noResults")}</Typography>
            </Grid>
          )}
        </MotionGrid>
      )}
    </Box>
  );
}
