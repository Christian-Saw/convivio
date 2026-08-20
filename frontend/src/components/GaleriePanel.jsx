import { useEffect, useState, useCallback } from "react";
import {
  Box, Typography, Button, Stack, ImageList, ImageListItem, Grid, Paper,
  Switch, FormControlLabel, IconButton, Dialog, DialogTitle, DialogContent,
  DialogActions, Tooltip, Checkbox, TextField,
} from "@mui/material";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import { api, galerieListe, galerieImageUrl, galerieSupprimer, fetchImageObjectURL,
  livreStatut, livreCheckout, galerieInteractions,
  signalementsListe, signalementRetablir } from "../api/client";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import { Chip, Badge } from "@mui/material";
import { useToast } from "./Toast";
import Lightbox from "./Lightbox";
import BoutonCopier from "./BoutonCopier";
import CommentairesDialog from "./CommentairesDialog";
import { useT } from "../i18n";

export default function GaleriePanel({ id, ev, onChange }) {
  const { t } = useT();
  const toast = useToast();
  const [photos, setPhotos] = useState([]);
  const [qr, setQr] = useState(null);
  const [actif, setActif] = useState(-1);
  // N5 : interrupteur — true par défaut (comportement historique).
  const [active, setActive] = useState(ev?.galerie_active !== false);
  const [aSupprimer, setASupprimer] = useState(null); // nom de la photo en attente de confirmation
  const [suppression, setSuppression] = useState(false);
  // Mur de Souvenirs P2 : coffre opt-in + livre souvenir.
  const [coffre, setCoffre] = useState(Boolean(ev?.conservation_etendue));
  const [livre, setLivre] = useState(null); // {disponible, commande, prix, devise}
  // P3 : compteurs d'interactions + modération des commentaires.
  const [inter, setInter] = useState(null);
  const [commentairesDe, setCommentairesDe] = useState(null);
  // Verrou juridique : attestation du droit à l'image avant de commander.
  const [ecartees, setEcartees] = useState([]); // photos signalées ou rejetées
  const [droitImage, setDroitImage] = useState(false);
  // Destination du livre. Vide au départ : on ne pré-remplit RIEN à partir du
  // compte de l'organisateur, parce que le livre part très souvent chez
  // quelqu'un d'autre — c'est un cadeau, pas un achat pour soi.
  const [adr, setAdr] = useState({
    nom: "", ligne1: "", ligne2: "", ville: "", region: "",
    code_postal: "", pays: "", telephone: "",
  });
  const lien = `${window.location.origin}/galerie/${id}`;

  useEffect(() => { setActive(ev?.galerie_active !== false); }, [ev?.galerie_active]);
  useEffect(() => { setCoffre(Boolean(ev?.conservation_etendue)); }, [ev?.conservation_etendue]);
  useEffect(() => {
    livreStatut(id).then(setLivre).catch(() => {}); // flag éteint => {disponible:false}
  }, [id]);

  const rafraichir = useCallback(async () => {
    try {
      setPhotos((await galerieListe(id)).photos || []);
      const i = await galerieInteractions(id);
      setInter("mes_likes" in i ? i : null);
    } catch { /* */ }
  }, [id]);

  // Photos écartées (signalées par les invités, ou rejetées par le filtre).
  // Silencieux en cas d'erreur : le flag Mur peut être éteint, l'écran
  // disparaît alors simplement au lieu d'afficher une erreur inutile.
  const chargerEcartees = useCallback(async () => {
    try { setEcartees((await signalementsListe(id)).photos || []); }
    catch { setEcartees([]); }
  }, [id]);

  useEffect(() => {
    rafraichir();
    chargerEcartees();
    const iv = setInterval(rafraichir, 15000);
    let obj;
    fetchImageObjectURL(`/api/evenements/${id}/galerie-qr`)
      .then((u) => { obj = u; setQr(u); }).catch(() => {});
    return () => { clearInterval(iv); if (obj) URL.revokeObjectURL(obj); };
  }, [id, rafraichir, chargerEcartees]);

  const basculer = async (_e, v) => {
    setActive(v); // optimiste
    try {
      await api.modifierEvenement(id, { galerie_active: v });
      onChange?.();
    } catch (x) {
      setActive(!v);
      toast(x.message, "error");
    }
  };

  const confirmerSuppression = async () => {
    if (!aSupprimer) return;
    setSuppression(true);
    try {
      await galerieSupprimer(id, aSupprimer);
      toast(t("gp.photoDeleted"));
      setASupprimer(null);
      rafraichir();
    } catch (x) {
      toast(x.message, "error");
    } finally {
      setSuppression(false);
    }
  };

  return (
    <Box>
      {/* N5 : interrupteur galerie (SEC-04 / LEG-02) */}
      <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
        <FormControlLabel
          control={<Switch checked={active} onChange={basculer} />}
          label={t("gp.switch")}
        />
        <Typography variant="body2" color="text.secondary">
          {t("gp.switchDesc")}
        </Typography>
        {/* P2 : coffre opt-in — consentement explicite à la conservation longue */}
        <FormControlLabel sx={{ mt: 1 }}
          control={<Switch checked={coffre} onChange={async (_e, v) => {
            setCoffre(v);
            try { await api.modifierEvenement(id, { conservation_etendue: v }); onChange?.(); }
            catch (x) { setCoffre(!v); toast(x.message, "error"); }
          }} />}
          label={t("gp.coffre")}
        />
        <Typography variant="body2" color="text.secondary">
          {t("gp.coffreDesc")}
        </Typography>
      </Paper>

      {/* Photos écartées — l'écran d'arbitrage.
          Sans lui, un faux positif serait définitif : une tenue
          traditionnelle prise pour de la nudité, ou trois invités qui se
          trompent. C'est l'organisateur qui tranche, pas le compteur. */}
      {ecartees.length > 0 && (
        <Paper variant="outlined" sx={{ p: 2, mb: 2, borderColor: "warning.main" }}>
          <Typography variant="subtitle2" gutterBottom>
            {t("gp.signalTitre", { n: ecartees.length })}
          </Typography>
          <Typography variant="body2" color="text.secondary" mb={1.5}>
            {t("gp.signalDesc")}
          </Typography>
          <Stack spacing={1}>
            {ecartees.map((p) => (
              <Stack key={p.id} direction="row" spacing={1.5} alignItems="center">
                <Box component="img" src={galerieImageUrl(id, p.nom)} alt=""
                  sx={{ width: 56, height: 56, objectFit: "cover", borderRadius: 1,
                    cursor: "pointer" }}
                  onClick={() => window.open(galerieImageUrl(id, p.nom), "_blank", "noopener")} />
                <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                  <Chip size="small"
                    color={p.origine === "invites" ? "warning" : "default"}
                    label={p.origine === "invites"
                      ? t("gp.signalParInvites", { n: p.signalements })
                      : t("gp.signalParFiltre")} />
                  {/* On affiche un NOMBRE. Jamais qui. Un mariage où l'on
                      saurait qui a signalé la photo de qui deviendrait une
                      brouille de famille pour dix ans. */}
                </Box>
                <Button size="small" variant="outlined" onClick={async () => {
                  try {
                    await signalementRetablir(id, p.id);
                    toast(t("gp.signalRetabli"), "success");
                    chargerEcartees();
                    rafraichir();
                  } catch (x) { toast(x.message, "error"); }
                }}>{t("gp.signalRetablir")}</Button>
              </Stack>
            ))}
          </Stack>
        </Paper>
      )}

      {/* P2 : livre souvenir proposé à J+7 (si le backend l'a préparé) */}
      {livre?.disponible && (
        <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
          <Typography variant="subtitle2" gutterBottom>{t("gp.livreTitle")}</Typography>
          {livre.commande.statut === "brouillon" ? (
            <>
              <Typography variant="body2" color="text.secondary" mb={1}>
                {t("gp.livreReady", { n: livre.commande.nb_photos,
                  prix: `${livre.commande.montant} ${livre.devise}` })}
              </Typography>
              {/* Verrou juridique (droit à l'image) : attestation obligatoire */}
              {livre.commandable !== false && (
                <FormControlLabel
                  sx={{ alignItems: "flex-start", mb: 1 }}
                  control={<Checkbox size="small" checked={droitImage}
                    onChange={(e) => setDroitImage(e.target.checked)} sx={{ pt: 0 }} />}
                  label={<Typography variant="caption" color="text.secondary">
                    {t("gp.livreConsent")}
                  </Typography>} />
              )}
              {/* Adresse de livraison. Demandée AVANT le paiement : le
                  serveur s'en sert pour obtenir un devis d'expédition réel et
                  refuser une destination non desservie sans rien débiter.
                  Ni code postal ni région ne sont obligatoires — beaucoup
                  d'adresses en Afrique de l'Ouest n'en ont pas, et l'exiger
                  rendrait le produit incommandable là où il compte le plus. */}
              {livre.commandable !== false && (
                <Stack spacing={1} sx={{ mb: 1.5 }}>
                  <Typography variant="caption" color="text.secondary">
                    {t("gp.livreAdresseTitle")}
                  </Typography>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                    <TextField size="small" fullWidth required
                      label={t("gp.livreAdrNom")} value={adr.nom}
                      onChange={(e) => setAdr({ ...adr, nom: e.target.value })} />
                    <TextField size="small" fullWidth
                      label={t("gp.livreAdrTel")} value={adr.telephone}
                      onChange={(e) => setAdr({ ...adr, telephone: e.target.value })} />
                  </Stack>
                  <TextField size="small" fullWidth required
                    label={t("gp.livreAdrLigne1")} value={adr.ligne1}
                    onChange={(e) => setAdr({ ...adr, ligne1: e.target.value })} />
                  <TextField size="small" fullWidth
                    label={t("gp.livreAdrLigne2")} value={adr.ligne2}
                    onChange={(e) => setAdr({ ...adr, ligne2: e.target.value })} />
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                    <TextField size="small" fullWidth required
                      label={t("gp.livreAdrVille")} value={adr.ville}
                      onChange={(e) => setAdr({ ...adr, ville: e.target.value })} />
                    <TextField size="small" fullWidth
                      label={t("gp.livreAdrRegion")} value={adr.region}
                      onChange={(e) => setAdr({ ...adr, region: e.target.value })} />
                  </Stack>
                  <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                    <TextField size="small" fullWidth
                      label={t("gp.livreAdrCP")} value={adr.code_postal}
                      onChange={(e) => setAdr({ ...adr, code_postal: e.target.value })} />
                    <TextField size="small" fullWidth required
                      label={t("gp.livreAdrPays")} value={adr.pays}
                      inputProps={{ maxLength: 2, style: { textTransform: "uppercase" } }}
                      helperText={t("gp.livreAdrPaysAide")}
                      onChange={(e) => setAdr({ ...adr, pays: e.target.value.toUpperCase() })} />
                  </Stack>
                </Stack>
              )}
              <Stack direction="row" spacing={1}>
                <Button size="small" variant="outlined" onClick={async () => {
                  try {
                    const u = await fetchImageObjectURL(`/api/evenements/${id}/livre/pdf`);
                    window.open(u, "_blank", "noopener");
                  } catch (x) { toast(x.message, "error"); }
                }}>{t("gp.livreView")}</Button>
                <Button size="small" variant="contained"
                  disabled={livre.commandable === false || !droitImage
                    || !adr.nom || !adr.ligne1 || !adr.ville || adr.pays.length !== 2}
                  onClick={async () => {
                  try {
                    const r = await livreCheckout(id, droitImage, adr);
                    window.location.href = r.url_paiement;
                  } catch (x) { toast(x.message, "error"); }
                }}>{t("gp.livreOrder")}</Button>
              </Stack>
              {livre.commandable === false && (
                <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: "block" }}>
                  {t("gp.livreSoon")}
                </Typography>
              )}
            </>
          ) : (
            <Typography variant="body2" color="success.main">
              {t("gp.livreOrdered")}
            </Typography>
          )}
        </Paper>
      )}

      <Grid container spacing={2}>
        <Grid item xs={12} md={5}>
          <Paper variant="outlined" sx={{ p: 2, textAlign: "center" }}>
            <Typography variant="subtitle2" gutterBottom>{t("gp.qrTitle")}</Typography>
            <Typography variant="body2" color="text.secondary" mb={1}>
              {t("gp.qrDesc")}
            </Typography>
            {qr ? (
              <Box component="img" src={qr} alt={t("gp.qrAlt")}
                sx={{ width: 200, height: 200, mx: "auto", display: "block" }} />
            ) : <Box sx={{ height: 200 }} />}
            <Stack direction="row" spacing={1} justifyContent="center" mt={1}>
              <BoutonCopier valeur={lien} label={t("gp.copyLink")} onCopie={() => toast(t("ed.linkCopied"))} />
              <Button size="small" startIcon={<OpenInNewIcon />}
                href={lien} target="_blank" rel="noopener">{t("ed.open")}</Button>
            </Stack>
          </Paper>
        </Grid>
        <Grid item xs={12} md={7}>
          <Typography variant="subtitle2" gutterBottom>
            {t("gp.sharedPhotos", { n: photos.length })}
          </Typography>
          {photos.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              {t("gp.noPhotos")}
            </Typography>
          ) : (
            <ImageList variant="masonry" cols={3} gap={6}>
              {photos.map((p, i) => (
                <ImageListItem key={p} sx={{ cursor: "zoom-in", position: "relative" }}
                  onClick={() => setActif(i)}>
                  <img src={galerieImageUrl(id, p)} alt="" loading="lazy"
                    style={{ borderRadius: 6, width: "100%", display: "block" }} />
                  {/* N5 / LEG-02 : retrait d'une photo (droit à l'image) */}
                  <Tooltip title={t("gp.deletePhoto")}>
                    <IconButton size="small" aria-label={t("gp.deletePhoto")}
                      onClick={(e) => { e.stopPropagation(); setASupprimer(p); }}
                      sx={{
                        position: "absolute", top: 4, right: 4,
                        bgcolor: "rgba(0,0,0,0.55)", color: "#fff",
                        "&:hover": { bgcolor: "error.main" },
                      }}>
                      <DeleteOutlineIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                  {/* P3 : compteurs + modération des commentaires */}
                  {inter && (
                    <Chip size="small"
                      onClick={(e) => { e.stopPropagation(); setCommentairesDe(p); }}
                      icon={<ChatBubbleOutlineIcon sx={{ fontSize: 14, color: "#fff !important" }} />}
                      label={`${inter.compteurs?.[p]?.likes || 0} ♥ · ${inter.compteurs?.[p]?.commentaires || 0}`}
                      sx={{ position: "absolute", bottom: 4, left: 4,
                        bgcolor: "rgba(0,0,0,0.55)", color: "#fff", fontWeight: 700 }} />
                  )}
                </ImageListItem>
              ))}
            </ImageList>
          )}
        </Grid>
      </Grid>

      <Dialog open={Boolean(aSupprimer)} onClose={() => !suppression && setASupprimer(null)}
        maxWidth="xs" fullWidth>
        <DialogTitle>{t("gp.deleteQ")}</DialogTitle>
        <DialogContent>
          <Typography variant="body2">{t("gp.deleteBody")}</Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setASupprimer(null)} disabled={suppression}>{t("ed.cancel")}</Button>
          <Button color="error" variant="contained" onClick={confirmerSuppression} disabled={suppression}>
            {t("gp.deletePhoto")}
          </Button>
        </DialogActions>
      </Dialog>

      <Lightbox photos={photos} index={actif} setIndex={setActif}
        srcFor={(nom) => galerieImageUrl(id, nom)} />
      <CommentairesDialog id={id} photo={commentairesDe} peutSupprimer
        onClose={() => { setCommentairesDe(null); rafraichir(); }} />
    </Box>
  );
}
