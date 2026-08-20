import { useEffect, useState, useCallback, useRef } from "react";
import {
  Box, Typography, Stack, Paper, TextField, Button, Alert, LinearProgress,
  IconButton, Tooltip,
} from "@mui/material";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import {
  listerCotes, enregistrerCotes, televerserPagne, pagneImageUrl,
} from "../api/client";
import { useT } from "../i18n";

// L'aso-ebi, côté organisateur.
//
// Aucun groupe n'est à créer : les côtés viennent de la base (`Invite.cote`),
// tapés une fois à l'import. On ne redemande jamais à quelqu'un une
// information qu'il nous a déjà donnée.
//
// Une seule jauge par groupe, et c'est tout ce qui soulage : « Côté mariée :
// 40 / 55 ». Volontairement PAS de liste de ceux qui n'ont pas encore pris
// leur pagne — ce serait transformer une famille en tableau de relance.
export default function CotesPanel({ id }) {
  const { t } = useT();
  const [donnees, setDonnees] = useState(null);
  const [config, setConfig] = useState({});
  const [err, setErr] = useState("");
  const [ok, setOk] = useState(false);
  const [envoi, setEnvoi] = useState(false);
  const inputs = useRef({});

  const charger = useCallback(() => {
    listerCotes(id)
      .then((d) => { setDonnees(d); setConfig(d.config || {}); })
      .catch((e) => setErr(e.message));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);

  const majChamp = (cote, champ) => (e) =>
    setConfig((c) => ({ ...c, [cote]: { ...(c[cote] || {}), [champ]: e.target.value } }));

  const enregistrer = async () => {
    setEnvoi(true); setErr(""); setOk(false);
    try {
      const r = await enregistrerCotes(id, config);
      setDonnees((d) => ({ ...d, ...r }));
      setConfig(r.config || {});
      setOk(true);
    } catch (e) { setErr(e.message); } finally { setEnvoi(false); }
  };

  const choisirPagne = (cote) => async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setErr("");
    try {
      const r = await televerserPagne(id, cote, file);
      setConfig((c) => ({ ...c, [cote]: { ...(c[cote] || {}), pagne: r.pagne } }));
      charger();
    } catch (x) { setErr(x.message); }
  };

  if (!donnees) return null;

  const groupes = donnees.groupes_detectes || [];
  const jaugeDe = (cote) =>
    (donnees.jauges || []).find((j) => j.cote === cote);

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {t("pagne.panelIntro")}
      </Typography>

      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      {ok && <Alert severity="success" sx={{ mb: 2 }}>{t("pagne.saved")}</Alert>}

      {groupes.length === 0 ? (
        <Alert severity="info">{t("pagne.noGroups")}</Alert>
      ) : (
        <Stack spacing={2}>
          {groupes.map((cote) => {
            const cfg = config[cote] || {};
            const jauge = jaugeDe(cote);
            return (
              <Paper key={cote} variant="outlined" sx={{ p: 2 }}>
                <Stack direction="row" spacing={2} alignItems="center" mb={2}>
                  {/* Aperçu du tissu, ou la couleur seule à défaut. */}
                  <Box sx={{
                    width: 64, height: 64, borderRadius: 2, flexShrink: 0,
                    border: "1px solid", borderColor: "divider",
                    bgcolor: cfg.couleur || "action.hover",
                    backgroundImage: cfg.pagne ? `url(${pagneImageUrl(id, cfg.pagne)})` : "none",
                    backgroundSize: "cover", backgroundPosition: "center",
                  }} />
                  <Typography variant="subtitle1" fontWeight={700} sx={{ flex: 1 }}>
                    {cote}
                  </Typography>
                  <Tooltip title={t("pagne.uploadFabric")}>
                    <IconButton onClick={() => inputs.current[cote]?.click()}>
                      <PhotoCameraIcon />
                    </IconButton>
                  </Tooltip>
                  <input type="file" accept="image/*" hidden
                    ref={(el) => { inputs.current[cote] = el; }}
                    onChange={choisirPagne(cote)} />
                </Stack>

                <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                  <TextField label={t("pagne.color")} type="color" size="small"
                    value={cfg.couleur || "#C9A96E"} onChange={majChamp(cote, "couleur")}
                    sx={{ width: 110 }} />
                  <TextField label={t("pagne.deadlineLabel")} type="date" size="small"
                    value={cfg.limite || ""} onChange={majChamp(cote, "limite")}
                    InputLabelProps={{ shrink: true }} sx={{ flex: 1 }}
                    helperText={t("pagne.deadlineHelp")} />
                </Stack>

                {/* La jauge : le seul chiffre qui remplace la relance manuelle. */}
                {jauge && jauge.attendus > 0 && (
                  <Box sx={{ mt: 2 }}>
                    <Typography variant="body2" color="text.secondary" mb={0.5}>
                      {t("pagne.gauge", { n: jauge.confirmes, total: jauge.attendus })}
                    </Typography>
                    <LinearProgress variant="determinate"
                      value={(jauge.confirmes / jauge.attendus) * 100}
                      sx={{ height: 8, borderRadius: 4 }} />
                  </Box>
                )}
              </Paper>
            );
          })}

          <Box>
            <Button variant="contained" onClick={enregistrer} disabled={envoi}>
              {envoi ? t("ed.saving") : t("ed.save")}
            </Button>
          </Box>
        </Stack>
      )}
    </Box>
  );
}
