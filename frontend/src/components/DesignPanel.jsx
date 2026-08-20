import { useEffect, useState, useCallback, useRef } from "react";
import {
  Box, Typography, Grid, Card, CardActionArea, Stack, Button,
  TextField, Alert, CircularProgress, Chip, Slider, Divider,
  ToggleButton, ToggleButtonGroup, MenuItem,
} from "@mui/material";
import ViewQuiltIcon from "@mui/icons-material/ViewQuilt";
import PaletteIcon from "@mui/icons-material/Palette";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import TextFieldsIcon from "@mui/icons-material/TextFields";
import AutoFixHighIcon from "@mui/icons-material/AutoFixHigh";
import { api, listerThemes, paletteAuto, fetchImageObjectURL } from "../api/client";
import { useToast } from "./Toast";
import { useT, LANGUES } from "../i18n";

// Couleurs des palettes (le nom est traduit via i18n).
const PALETTES_COULEURS = [
  { cle: "dp.palGoldNight", c1: "#C9A96E", c2: "#23190F" },
  { cle: "dp.palEmerald", c1: "#D4AF37", c2: "#0B3D2E" },
  { cle: "dp.palBordeaux", c1: "#E8C9A0", c2: "#4A0E1E" },
  { cle: "dp.palOcean", c1: "#9CC3D5", c2: "#0F2A43" },
  { cle: "dp.palRose", c1: "#9C6B5C", c2: "#F3E3DC" },
  { cle: "dp.palMidnight", c1: "#C0C7D1", c2: "#10131A" },
];

// Luminance relative (WCAG) pour estimer le contraste accent / fond.
function _lum(hex) {
  const v = (hex || "").replace("#", "");
  if (v.length !== 6) return 0;
  const c = [0, 2, 4].map((i) => {
    let x = parseInt(v.slice(i, i + 2), 16) / 255;
    return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function ratioContraste(a, b) {
  const la = _lum(a), lb = _lum(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

export default function DesignPanel({ id, ev, onChange, onNext }) {
  const { t } = useT();
  const toast = useToast();
  const ETAPES = [
    { key: "modele", label: t("dp.stepModel"), icon: <ViewQuiltIcon /> },
    { key: "couleurs", label: t("dp.stepColors"), icon: <PaletteIcon /> },
    { key: "photo", label: t("dp.stepPhoto"), icon: <PhotoCameraIcon /> },
    { key: "textes", label: t("dp.stepTexts"), icon: <TextFieldsIcon /> },
  ];
  const PALETTES = PALETTES_COULEURS.map((p) => ({ ...p, nom: t(p.cle) }));
  const [etape, setEtape] = useState("modele");
  const [themes, setThemes] = useState([]);
  const [themeId, setThemeId] = useState(ev?.theme_id || "classique");
  const [police, setPolice] = useState(ev?.police || "serif");
  const [c1, setC1] = useState(ev?.couleur_primaire || "#C9A96E");
  const [c2, setC2] = useState(ev?.couleur_secondaire || "#23190F");
  const [off, setOff] = useState(Number(ev?.photo_offset) || 0);
  const [zoom, setZoom] = useState(Number(ev?.photo_zoom) || 1);
  const [intro, setIntro] = useState(ev?.texte_intro || "");
  const [familles, setFamilles] = useState(ev?.texte_familles || "");
  const [verso, setVerso] = useState(ev?.message_verso || "");
  const [cardLangue, setCardLangue] = useState(ev?.langue || "fr");
  const [apercu, setApercu] = useState(null);
  const [chargeApercu, setChargeApercu] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const debounce = useRef(null);

  useEffect(() => { listerThemes().then(setThemes).catch(() => {}); }, []);

  const rafraichirApercu = useCallback(async () => {
    setChargeApercu(true); setErr("");
    try {
      const p = new URLSearchParams({
        theme: themeId, police, c1, c2, off, zoom,
        intro, familles, verso, langue: cardLangue,
      });
      const url = await fetchImageObjectURL(`/api/evenements/${id}/apercu-design?${p.toString()}`);
      setApercu((prev) => { if (prev) URL.revokeObjectURL(prev); return url; });
    } catch (e) { setErr(e.message); }
    finally { setChargeApercu(false); }
  }, [id, themeId, police, c1, c2, off, zoom, intro, familles, verso, cardLangue]);

  // Aperçu live : recalcule 600 ms après le dernier changement.
  useEffect(() => {
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(rafraichirApercu, 600);
    return () => clearTimeout(debounce.current);
  }, [rafraichirApercu]);

  const palette = async () => {
    setErr(""); setMsg("");
    try {
      const pal = await paletteAuto(id);
      setC1(pal.primaire); setC2(pal.secondaire);
      toast(t("dp.colorsSuggested"));
    } catch (e) { setErr(e.message); }
  };

  const enregistrer = async () => {
    setErr(""); setMsg("");
    try {
      await api.modifierEvenement(id, {
        theme_id: themeId, police, langue: cardLangue,
        couleur_primaire: c1, couleur_secondaire: c2,
        photo_offset: off, photo_zoom: zoom,
        texte_intro: intro, texte_familles: familles, message_verso: verso,
      });
      toast(t("dp.designSaved"));
      onChange && onChange();
    } catch (e) { setErr(e.message); }
  };

  return (
    <Box>
      {msg && <Alert severity="success" sx={{ mb: 2 }}>{msg}</Alert>}
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

      <Grid container spacing={2}>
        {/* Éditeur : rail d'étapes + contenu */}
        <Grid item xs={12} md={7}>
          <Box sx={{ display: "flex", gap: 2 }}>
            <Stack spacing={1} sx={{ flexShrink: 0 }}>
              {ETAPES.map((e) => {
                const actif = etape === e.key;
                return (
                  <Box key={e.key} onClick={() => setEtape(e.key)}
                    role="tab" tabIndex={0} aria-selected={actif}
                    onKeyDown={(ev) => (ev.key === "Enter" || ev.key === " ") && setEtape(e.key)}
                    sx={{
                      cursor: "pointer", textAlign: "center", px: 1.5, py: 1.2,
                      borderRadius: 2, minWidth: 72,
                      bgcolor: actif ? "rgba(37,99,235,0.10)" : "transparent",
                      color: actif ? "secondary.dark" : "text.secondary",
                      transition: "background-color .2s",
                      "&:hover": { bgcolor: "rgba(37,99,235,0.06)" },
                    }}>
                    {e.icon}
                    <Typography variant="caption" display="block" fontWeight={actif ? 700 : 500}>
                      {e.label}
                    </Typography>
                  </Box>
                );
              })}
            </Stack>

            <Box sx={{ flex: 1, minWidth: 0 }}>
              {etape === "modele" && (
                <Grid container spacing={1}>
                  {themes.map((th) => (
                    <Grid item xs={6} key={th.id}>
                      <Card variant="outlined"
                        sx={{ borderColor: themeId === th.id ? "primary.main" : undefined,
                              borderWidth: themeId === th.id ? 2 : 1 }}>
                        <CardActionArea onClick={() => setThemeId(th.id)}>
                          <Box sx={{ height: 44, bgcolor: th.fond, borderBottom: `4px solid ${th.primaire}` }} />
                          <Box sx={{ p: 1 }}>
                            <Typography variant="body2" fontWeight={700}>{th.nom}</Typography>
                            <Typography variant="caption" color="text.secondary">{th.description}</Typography>
                          </Box>
                        </CardActionArea>
                      </Card>
                    </Grid>
                  ))}
                  <Grid item xs={12}>
                    <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1, mb: 0.5 }}>
                      {t("dp.font")}
                    </Typography>
                    <ToggleButtonGroup exclusive size="small" value={police}
                      onChange={(_, v) => v && setPolice(v)}>
                      <ToggleButton value="serif" sx={{ textTransform: "none", fontFamily: "Georgia, 'Times New Roman', serif" }}>
                        {t("dp.serif")}
                      </ToggleButton>
                      <ToggleButton value="sans" sx={{ textTransform: "none", fontFamily: "Arial, Helvetica, sans-serif" }}>
                        {t("dp.sans")}
                      </ToggleButton>
                    </ToggleButtonGroup>
                  </Grid>
                </Grid>
              )}

              {etape === "couleurs" && (
                <Stack spacing={2}>
                  <Stack direction="row" spacing={2} alignItems="center">
                    <TextField type="color" label={t("dp.accent")} value={c1}
                      onChange={(e) => setC1(e.target.value)} sx={{ width: 110 }} InputLabelProps={{ shrink: true }} />
                    <TextField type="color" label={t("dp.background")} value={c2}
                      onChange={(e) => setC2(e.target.value)} sx={{ width: 110 }} InputLabelProps={{ shrink: true }} />
                  </Stack>

                  <Box>
                    <Typography variant="caption" color="text.secondary">{t("dp.palettes")}</Typography>
                    <Stack direction="row" spacing={1} mt={0.5} flexWrap="wrap" useFlexGap>
                      {PALETTES.map((p) => (
                        <Box key={p.nom} role="button" tabIndex={0}
                          onClick={() => { setC1(p.c1); setC2(p.c2); }}
                          onKeyDown={(ev) => (ev.key === "Enter" || ev.key === " ") && (setC1(p.c1), setC2(p.c2))}
                          title={p.nom}
                          sx={{ cursor: "pointer", borderRadius: 2, overflow: "hidden",
                            border: "2px solid", borderColor:
                              c1 === p.c1 && c2 === p.c2 ? "primary.main" : "divider",
                            width: 54, height: 30, display: "flex" }}>
                          <Box sx={{ flex: 1, bgcolor: p.c2 }} />
                          <Box sx={{ width: 16, bgcolor: p.c1 }} />
                        </Box>
                      ))}
                    </Stack>
                  </Box>

                  {ratioContraste(c1, c2) < 2.5 && (
                    <Alert severity="warning" sx={{ py: 0 }}>
                      {t("dp.contrastWarn")}
                    </Alert>
                  )}

                  <Button variant="outlined" startIcon={<AutoFixHighIcon />} onClick={palette}
                    sx={{ alignSelf: "flex-start" }}>
                    {t("dp.colorsFromPhoto")}
                  </Button>
                </Stack>
              )}

              {etape === "photo" && (
                <Box sx={{ maxWidth: 380 }}>
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    {t("dp.photoHint")}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">{t("dp.vPosition")}</Typography>
                  <Slider value={off} min={0} max={100} size="small" color="secondary"
                    onChange={(_, v) => setOff(v)} />
                  <Typography variant="caption" color="text.secondary">{t("dp.zoom")}</Typography>
                  <Slider value={zoom} min={1} max={2.5} step={0.05} size="small" color="secondary"
                    onChange={(_, v) => setZoom(v)} />
                </Box>
              )}

              {etape === "textes" && (
                <Stack spacing={2}>
                  <TextField select label={t("dp.cardLang")} value={cardLangue}
                    onChange={(e) => setCardLangue(e.target.value)} fullWidth
                    helperText={t("dp.cardLangHint")}>
                    {LANGUES.map((l) => (
                      <MenuItem key={l.code} value={l.code}>{l.nom}</MenuItem>
                    ))}
                  </TextField>
                  <TextField label={t("dp.familiesLine")} placeholder={t("dp.familiesPlaceholder")}
                    value={familles} onChange={(e) => setFamilles(e.target.value)} fullWidth />
                  <TextField label={t("dp.introLine")} placeholder={t("dp.introPlaceholder")}
                    value={intro} onChange={(e) => setIntro(e.target.value)} fullWidth />
                  <TextField label={t("dp.versoLine")} multiline minRows={2}
                    placeholder={t("dp.versoPlaceholder")}
                    value={verso} onChange={(e) => setVerso(e.target.value)} fullWidth />
                </Stack>
              )}
            </Box>
          </Box>

          <Divider sx={{ my: 2 }} />
          <Stack direction="row" spacing={2}>
            <Button variant="contained" onClick={enregistrer}>{t("dp.saveDesign")}</Button>
            {onNext && <Button variant="text" onClick={onNext}>{t("dp.continue")}</Button>}
          </Stack>
        </Grid>

        {/* Aperçu collant */}
        <Grid item xs={12} md={5}>
          <Box sx={{ position: { md: "sticky" }, top: 16 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" mb={1}>
              <Typography variant="subtitle2">{t("dp.livePreview")}</Typography>
              <Chip size="small" label={t("dp.sample")} />
            </Stack>
            <Box sx={{ border: "1px solid", borderColor: "divider", borderRadius: 2, p: 1,
              minHeight: 240, bgcolor: "#F8FAFC",
              display: "flex", alignItems: "center", justifyContent: "center" }}>
              {chargeApercu && !apercu ? <CircularProgress /> :
                apercu ? <Box component="img" src={apercu} alt={t("dp.previewAlt")}
                  sx={{ width: "100%", borderRadius: 1, opacity: chargeApercu ? 0.6 : 1, transition: "opacity .2s" }} /> :
                <Typography variant="caption" color="text.secondary">{t("dp.preparing")}</Typography>}
            </Box>
          </Box>
        </Grid>
      </Grid>
    </Box>
  );
}
