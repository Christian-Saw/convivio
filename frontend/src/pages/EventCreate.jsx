import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Box, Paper, TextField, Button, Grid, Alert, Stack, MenuItem,
} from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import { DatePicker } from "@mui/x-date-pickers/DatePicker";
import { TimePicker } from "@mui/x-date-pickers/TimePicker";
import dayjs from "dayjs";
import { api, listerTypes } from "../api/client";
import LieuPicker from "../components/LieuPicker";
import PageHeader from "../components/PageHeader";
import { useT } from "../i18n";
import { track } from "../analytics";
import { pinFaible } from "../utils/pin";

export default function EventCreate() {
  const { t, langue } = useT();
  const nav = useNavigate();
  const [types, setTypes] = useState([]);
  const [type, setType] = useState("mariage");
  const [form, setForm] = useState({
    nom_marie: "", nom_mariee: "", titre: "", sous_titre: "",
    // Le code de porte part VIDE : laissé tel quel, le serveur en tire un au
    // sort. On ne propose plus « 0000 » — une valeur d'usine pré-remplie est
    // une valeur d'usine qu'on emporte à la noce.
    lieu_ceremonie: "", lieu_reception: "", pin_orga: "",
  });
  // Paiements traités par Stripe : devise fixée à CAD (carte, tout réseau).
  // Plus de choix de devise demandé à l'organisateur. Le jour où CinetPay
  // (mobile money XOF) est activé, on pourra réintroduire une détection.
  const devise = "CAD";
  const [date, setDate] = useState(null);
  const [heure, setHeure] = useState(null);
  const [heureReception, setHeureReception] = useState(null);
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);

  useEffect(() => { listerTypes().then(setTypes).catch(() => {}); }, []);

  const cfg = types.find((t) => t.id === type) || {};
  const estMariage = type === "mariage";
  const maj = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const valider = () => {
    const er = {};
    if (estMariage) {
      if (!form.nom_marie.trim()) er.nom_marie = t("create.errFirstName");
      if (!form.nom_mariee.trim()) er.nom_mariee = t("create.errFirstName");
    } else if (!form.titre.trim()) {
      er.titre = t("create.errTitle");
    }
    if (!date || !date.isValid()) er.date = t("create.errDateInvalid");
    else if (date.isBefore(dayjs().startOf("day"))) er.date = t("create.errDateFuture");
    // Champ vide = code tiré au sort côté serveur (le bon défaut). S'il est
    // rempli, il doit tenir : 4 chiffres, et pas une suite ni une répétition.
    if (form.pin_orga) {
      if (!/^\d{4}$/.test(form.pin_orga)) er.pin_orga = t("create.errPin");
      else if (pinFaible(form.pin_orga)) er.pin_orga = t("create.errPinWeak");
    }
    setErreurs(er);
    return Object.keys(er).length === 0;
  };

  const soumettre = async (e) => {
    e.preventDefault();
    setErreur("");
    if (!valider()) return;
    setCharge(true);
    try {
      const ev = await api.creerEvenement({
        type,
        nom_marie: estMariage ? form.nom_marie : "",
        nom_mariee: estMariage ? form.nom_mariee : "",
        titre: estMariage ? "" : form.titre,
        sous_titre: estMariage ? "" : form.sous_titre,
        lieu_ceremonie: form.lieu_ceremonie,
        lieu_reception: form.lieu_reception,
        pin_orga: form.pin_orga,
        devise,
        langue,
        // Le fuseau du navigateur de l'organisateur : c'est le sien, donc
        // celui de la fête dans l'immense majorité des cas. Le serveur le
        // refuse s'il n'est pas un nom IANA valide — mieux vaut vide
        // qu'approximatif (backend/fuseaux.py). Sans lui, une veille jour J
        // sonnerait quatre heures trop tôt pour un mariage à Ouagadougou.
        fuseau: Intl.DateTimeFormat().resolvedOptions().timeZone || "",
        date_ceremonie: date.format("YYYY-MM-DD"),
        heure_ceremonie: heure ? heure.format("HH:mm") : "",
        heure_reception: heureReception ? heureReception.format("HH:mm") : "",
      });
      track("evenement_cree", { type }); // N2 : départ du funnel d'activation
      nav(`/evenements/${ev.id}`);
    } catch (err) { setErreur(err.message); } finally { setCharge(false); }
  };

  return (
    <Box>
      <Button startIcon={<ArrowBackIcon />} onClick={() => nav("/")} sx={{ mb: 2 }}>
        {t("create.back")}
      </Button>
      <PageHeader title={t("create.title")} subtitle={t("create.subtitle")} />
      <Paper elevation={2} sx={{ p: 4, maxWidth: 760 }}>
        {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}
        <form onSubmit={soumettre} noValidate>
          <Grid container spacing={2}>
            <Grid item xs={12} sm={6}>
              <TextField select label={t("create.type")} value={type} fullWidth
                onChange={(e) => setType(e.target.value)}>
                {(types.length ? types : [{ id: "mariage" }]).map((opt) => (
                  <MenuItem key={opt.id} value={opt.id}>{t(`type.${opt.id}`)}</MenuItem>
                ))}
              </TextField>
            </Grid>
            <Grid item xs={12} sm={6} />

            {estMariage ? (
              <>
                <Grid item xs={12} sm={6}>
                  <TextField label={t("create.groomFirst")} value={form.nom_marie} onChange={maj("nom_marie")}
                    fullWidth required error={!!erreurs.nom_marie} helperText={erreurs.nom_marie} />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField label={t("create.brideFirst")} value={form.nom_mariee} onChange={maj("nom_mariee")}
                    fullWidth required error={!!erreurs.nom_mariee} helperText={erreurs.nom_mariee} />
                </Grid>
              </>
            ) : (
              <>
                <Grid item xs={12} sm={6}>
                  <TextField label={t("create.titleLabel")}
                    value={form.titre} onChange={maj("titre")} fullWidth required
                    error={!!erreurs.titre} helperText={erreurs.titre} />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField label={t("create.subtitleOptional")} value={form.sous_titre}
                    onChange={maj("sous_titre")} fullWidth />
                </Grid>
              </>
            )}

            <Grid item xs={12} sm={6}>
              <DatePicker label={t("create.date")} value={date} onChange={setDate}
                format="DD/MM/YYYY" minDate={dayjs()}
                slotProps={{ textField: { fullWidth: true, required: true,
                  error: !!erreurs.date, helperText: erreurs.date } }} />
            </Grid>
            <Grid item xs={12} sm={6}>
              <TimePicker label={t("create.timeCeremony")} value={heure} onChange={setHeure} ampm={false}
                slotProps={{ textField: { fullWidth: true } }} />
            </Grid>
            <Grid item xs={12}>
              <LieuPicker label={t("create.venueMain")} value={form.lieu_ceremonie}
                onChange={(v) => setForm({ ...form, lieu_ceremonie: v })} />
            </Grid>
            <Grid item xs={12} sm={6}>
              <TimePicker label={t("create.timeReception")} value={heureReception}
                onChange={setHeureReception} ampm={false}
                slotProps={{ textField: { fullWidth: true } }} />
            </Grid>
            <Grid item xs={12} sm={6} />
            <Grid item xs={12}>
              <LieuPicker label={t("create.venueSecondary")} value={form.lieu_reception}
                onChange={(v) => setForm({ ...form, lieu_reception: v })} />
            </Grid>
            <Grid item xs={12} sm={6}>
              <TextField label={t("create.pin")} value={form.pin_orga}
                onChange={maj("pin_orga")} fullWidth error={!!erreurs.pin_orga}
                helperText={erreurs.pin_orga || t("create.pinHelp")} />
            </Grid>
          </Grid>
          <Stack direction="row" spacing={2} mt={3}>
            <Button type="submit" variant="contained" disabled={charge}>
              {charge ? t("create.creating") : t("create.submit")}
            </Button>
          </Stack>
        </form>
      </Paper>
    </Box>
  );
}
