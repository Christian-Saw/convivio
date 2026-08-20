import { useState, useEffect, useMemo } from "react";
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Alert, Box, Button,
  Typography, Table, TableHead, TableRow, TableCell, TableBody, Chip, Stack,
  CircularProgress, List, ListItem, ListItemText, Checkbox,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import { importerConfirmer } from "../api/client";
import { useT } from "../i18n";
import { track } from "../analytics";

// Écran d'aperçu-avant-confirmation — la décision UX que l'audit salue :
// on n'enregistre JAMAIS sans que l'organisateur ait vu et confirmé.
//
// Extrait d'ImportInvites pour être partagé par les trois sources d'import :
// fichier Excel, PDF, et carnet de reprise (« Ceux qui sont venus »). Le geste
// de confirmation est identique quelle que soit la provenance — c'est
// exactement ce qui rend le carnet gratuit en charge mentale.
//
// Props : `apercu`/`err`/`charge` sont pilotés par le parent (chaque source a
// sa propre façon d'aller chercher l'aperçu) ; la confirmation, elle, est
// commune et vit ici.
export default function ApercuImport({
  ouvert, onFermer, apercu, err = "", charge = false, id, onChange,
  titre, entete = null, selectionnable = false,
}) {
  const { t } = useT();
  const [confirme, setConfirme] = useState(null);
  const [errLocale, setErrLocale] = useState("");
  const [envoi, setEnvoi] = useState(false);
  // Sélection ligne à ligne — utilisée par le carnet quand l'organisateur
  // choisit lui-même (« Je choisis »). L'import fichier ne l'active pas :
  // son écran ne bouge pas d'un pixel.
  const [exclus, setExclus] = useState(() => new Set());

  // Tout est coché par défaut à chaque nouvel aperçu : on ne fait jamais
  // disparaître quelqu'un dans le dos de l'organisateur.
  useEffect(() => { setExclus(new Set()); }, [apercu]);

  const retenus = useMemo(() => {
    if (!apercu?.invites) return [];
    if (!selectionnable) return apercu.invites;
    return apercu.invites.filter((_, i) => !exclus.has(i));
  }, [apercu, exclus, selectionnable]);

  const basculer = (i) => setExclus((prec) => {
    const s = new Set(prec);
    s.has(i) ? s.delete(i) : s.add(i);
    return s;
  });

  const confirmer = async () => {
    setErrLocale(""); setEnvoi(true);
    try {
      // On n'envoie jamais `venu` au serveur : c'était une aide à la décision,
      // pas une donnée à recopier dans le nouvel événement. La nouvelle fête
      // repart avec une ardoise vierge.
      const aEnvoyer = retenus.map(({ venu, ...reste }) => reste);
      const r = await importerConfirmer(id, aEnvoyer);
      track("invites_importes", { n: r.ajoutes }); // N2 : étape 2 du funnel
      setConfirme(r);
      onChange && onChange();
    } catch (x) { setErrLocale(x.message); }
    finally { setEnvoi(false); }
  };

  const fermer = () => { setConfirme(null); setErrLocale(""); onFermer(); };
  const erreur = err || errLocale;
  // La colonne « est venu » n'apparaît que si la source la porte (le carnet).
  // Un Excel ne sait pas qui a franchi la porte ; nous, si.
  const avecVenu = !!apercu?.invites?.some((i) => "venu" in i);

  return (
    <Dialog open={ouvert} onClose={fermer} fullWidth maxWidth="md">
      <DialogTitle>{titre || t("imp.title")}</DialogTitle>
      <DialogContent dividers>
        {charge && <Box textAlign="center" py={3}><CircularProgress /></Box>}
        {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}

        {confirme && (
          <Alert severity="success">
            {t("imp.added", { n: confirme.ajoutes })}
            {confirme.ignores_quota > 0 && t("imp.ignoredQuota", { n: confirme.ignores_quota })}
          </Alert>
        )}

        {apercu && !confirme && (
          <Box>
            {entete}

            <Stack direction="row" spacing={1} mb={2} flexWrap="wrap" gap={1}>
              <Chip color="primary" label={t("imp.guestsChip", { n: apercu.stats.invites_principaux })} />
              <Chip label={t("imp.peopleChip", { n: apercu.stats.total_personnes })} />
              {apercu.stats.lignes_ignorees > 0 &&
                <Chip color="warning" label={t("imp.ignoredLines", { n: apercu.stats.lignes_ignorees })} />}
            </Stack>

            {apercu.avertissements?.length > 0 && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                <Typography variant="body2" fontWeight={700}>{t("imp.toCheck")}</Typography>
                <List dense sx={{ py: 0 }}>
                  {apercu.avertissements.slice(0, 8).map((a, i) => (
                    <ListItem key={i} sx={{ py: 0 }}>
                      <ListItemText primary={a} primaryTypographyProps={{ variant: "body2" }} />
                    </ListItem>
                  ))}
                </List>
              </Alert>
            )}

            <Typography variant="body2" color="text.secondary" mb={1}>
              {t("imp.reviewPrompt")}
            </Typography>
            <Table size="small">
              <TableHead>
                <TableRow>
                  {selectionnable && <TableCell padding="checkbox" />}
                  <TableCell>{t("ed.colName")}</TableCell><TableCell>{t("ed.colFirst")}</TableCell>
                  <TableCell>{t("ed.colSide")}</TableCell><TableCell>{t("ed.phone")}</TableCell>
                  <TableCell>{avecVenu ? t("carnet.came") : t("imp.companions")}</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {apercu.invites.slice(0, 100).map((inv, i) => (
                  <TableRow key={i} hover={selectionnable}>
                    {selectionnable && (
                      <TableCell padding="checkbox">
                        <Checkbox size="small" checked={!exclus.has(i)}
                          onChange={() => basculer(i)}
                          inputProps={{ "aria-label": `${inv.prenom} ${inv.nom}`.trim() }} />
                      </TableCell>
                    )}
                    <TableCell>{inv.nom}</TableCell>
                    <TableCell>{inv.prenom}</TableCell>
                    <TableCell>{inv.cote}</TableCell>
                    <TableCell>{inv.telephone}</TableCell>
                    {/* Un fait, affiché sans commentaire : une coche si la
                        personne est entrée, rien sinon. Pas de croix rouge —
                        ne pas être venu n'est pas une faute. */}
                    <TableCell>
                      {avecVenu
                        ? (inv.venu && <CheckCircleIcon fontSize="small" color="success"
                            titleAccess={t("carnet.came")} />)
                        : ((inv.accompagnants || []).length || "")}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {apercu.invites.length > 100 && (
              <Typography variant="caption" color="text.secondary">
                {t("imp.andMore", { n: apercu.invites.length - 100 })}
              </Typography>
            )}
          </Box>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={fermer}>{t("ed.close")}</Button>
        {apercu && !confirme && (
          <Button variant="contained" onClick={confirmer}
            disabled={envoi || charge || retenus.length === 0}>
            {t("imp.confirm", { n: retenus.length })}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
