import { useEffect, useState, useCallback } from "react";
import {
  Box, Typography, Button, Stack, TextField, Grid, Card, CardContent,
  LinearProgress, IconButton, Chip, MenuItem, Select, CircularProgress, Alert, Divider,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import CloseIcon from "@mui/icons-material/Close";
import TableRestaurantIcon from "@mui/icons-material/TableRestaurant";
import {
  listerTables, creerTable, supprimerTable, affecterTable,
} from "../api/client";
import { useToast } from "./Toast";
import { CentreSpinner } from "./Loaders";
import { useT } from "../i18n";

export default function PlanTable({ id }) {
  const { t } = useT();
  const toast = useToast();
  const [data, setData] = useState(null);
  const [nom, setNom] = useState("");
  const [capacite, setCapacite] = useState(8);
  const [erreur, setErreur] = useState("");

  const recharger = useCallback(async () => {
    try { setData(await listerTables(id)); }
    catch (e) { setErreur(e.message); }
  }, [id]);

  useEffect(() => { recharger(); }, [recharger]);

  const ajouter = async () => {
    if (!nom.trim()) return;
    try {
      await creerTable(id, { nom: nom.trim(), capacite });
      setNom(""); setCapacite(8);
      recharger();
    } catch (e) { toast(e.message, "error"); }
  };

  const retirer = async (tableId) => {
    try { await supprimerTable(id, tableId); recharger(); }
    catch (e) { toast(e.message, "error"); }
  };

  const placer = async (inviteId, tableId) => {
    try { await affecterTable(id, inviteId, tableId || null); recharger(); }
    catch (e) { toast(e.message, "error"); }
  };

  if (erreur) return <Alert severity="error">{erreur}</Alert>;
  if (!data) return <CentreSpinner minHeight="30vh" />;

  const tables = data.tables || [];
  const nonPlaces = data.non_places || [];

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h6" gutterBottom>{t("ed.tabSeating")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("pt.desc")}
        </Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="center">
          <TextField size="small" label={t("pt.tableName")} value={nom}
            onChange={(e) => setNom(e.target.value)} sx={{ flex: 1 }}
            onKeyDown={(e) => e.key === "Enter" && ajouter()} />
          <TextField size="small" label={t("pt.capacity")} type="number" value={capacite}
            onChange={(e) => setCapacite(Math.max(1, parseInt(e.target.value || "1", 10)))}
            sx={{ width: 120 }} inputProps={{ min: 1, max: 50 }} />
          <Button variant="contained" startIcon={<AddIcon />} onClick={ajouter}>
            {t("ed.add")}
          </Button>
        </Stack>
      </Box>

      <Grid container spacing={2}>
        {tables.map((tbl) => {
          const occupation = tbl.invites.reduce((n, i) => n + 1 + (i.rsvp_nb || 0), 0);
          const taux = Math.min(100, Math.round((occupation / tbl.capacite) * 100));
          const plein = occupation >= tbl.capacite;
          return (
            <Grid item xs={12} sm={6} md={4} key={tbl.id}>
              <Card variant="outlined" sx={{ height: "100%" }}>
                <CardContent>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    <TableRestaurantIcon fontSize="small" color="action" />
                    <Typography variant="subtitle1" fontWeight={700} sx={{ flex: 1 }}>
                      {tbl.nom}
                    </Typography>
                    <IconButton size="small" color="error" onClick={() => retirer(tbl.id)}>
                      <DeleteOutlineIcon fontSize="small" />
                    </IconButton>
                  </Stack>
                  <Stack direction="row" alignItems="center" spacing={1} mt={0.5} mb={1}>
                    <Typography variant="caption" color={plein ? "error" : "text.secondary"}>
                      {t("pt.seats", { n: occupation, cap: tbl.capacite })}
                    </Typography>
                  </Stack>
                  <LinearProgress variant="determinate" value={taux}
                    color={plein ? "error" : "primary"}
                    sx={{ height: 8, borderRadius: 4, mb: 1.5 }} />
                  <Stack spacing={0.5}>
                    {tbl.invites.length === 0 && (
                      <Typography variant="caption" color="text.disabled">{t("ed.noGuests")}</Typography>
                    )}
                    {tbl.invites.map((i) => (
                      <Chip key={i.id} size="small" variant="outlined"
                        label={`${[i.prenom, i.nom].filter(Boolean).join(" ")}${i.rsvp_nb ? ` +${i.rsvp_nb}` : ""}`}
                        onDelete={() => placer(i.id, null)}
                        deleteIcon={<CloseIcon />} sx={{ justifyContent: "space-between" }} />
                    ))}
                  </Stack>
                </CardContent>
              </Card>
            </Grid>
          );
        })}
        {tables.length === 0 && (
          <Grid item xs={12}>
            <Alert severity="info">{t("pt.noTables")}</Alert>
          </Grid>
        )}
      </Grid>

      <Divider />

      <Box>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>
          {t("pt.unplaced", { n: nonPlaces.length })}
        </Typography>
        {nonPlaces.length === 0 && (
          <Alert severity="success">{t("pt.allPlaced")}</Alert>
        )}
        <Stack spacing={1}>
          {nonPlaces.map((i) => (
            <Stack key={i.id} direction="row" spacing={1} alignItems="center">
              <Typography sx={{ flex: 1 }}>
                {[i.prenom, i.nom].filter(Boolean).join(" ")}
                {i.rsvp_nb ? ` (+${i.rsvp_nb})` : ""}
              </Typography>
              <Select size="small" displayEmpty value="" sx={{ width: 200 }}
                onChange={(e) => placer(i.id, e.target.value)}
                disabled={tables.length === 0}>
                <MenuItem value="" disabled>{t("pt.placeAt")}</MenuItem>
                {tables.map((tbl) => (
                  <MenuItem key={tbl.id} value={tbl.id}>{tbl.nom}</MenuItem>
                ))}
              </Select>
            </Stack>
          ))}
        </Stack>
      </Box>
    </Stack>
  );
}
