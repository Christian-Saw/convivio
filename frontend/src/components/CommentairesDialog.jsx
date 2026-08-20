import { useEffect, useState, useCallback } from "react";
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button, TextField,
  List, ListItem, ListItemText, IconButton, Typography, Stack, Tooltip,
} from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import SendIcon from "@mui/icons-material/Send";
import { galerieCommentaires, galerieCommenter, commentaireSupprimer,
  empreinteVisiteur } from "../api/client";
import { useT } from "../i18n";

/**
 * Fil de commentaires d'une photo (Mur de Souvenirs P3).
 * - `photo` : nom du fichier ; null = fermé.
 * - `peutSupprimer` : true côté organisateur (modération, LEG).
 */
export default function CommentairesDialog({ id, photo, onClose, peutSupprimer = false }) {
  const { t } = useT();
  const [commentaires, setCommentaires] = useState([]);
  const [auteur, setAuteur] = useState("");
  const [texte, setTexte] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [err, setErr] = useState("");

  const charger = useCallback(async () => {
    if (!photo) return;
    try { setCommentaires((await galerieCommentaires(id, photo)).commentaires || []); }
    catch { /* silencieux */ }
  }, [id, photo]);

  useEffect(() => { setErr(""); setTexte(""); charger(); }, [charger]);

  const envoyer = async () => {
    if (!texte.trim()) return;
    setEnvoi(true); setErr("");
    try {
      await galerieCommenter(id, photo, {
        auteur, texte, empreinte: empreinteVisiteur(id),
      });
      setTexte("");
      charger();
    } catch (x) { setErr(x.message); }
    finally { setEnvoi(false); }
  };

  const supprimer = async (cid) => {
    try { await commentaireSupprimer(id, cid); charger(); } catch (x) { setErr(x.message); }
  };

  return (
    <Dialog open={Boolean(photo)} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{t("gal.comments")}</DialogTitle>
      <DialogContent dividers sx={{ pt: 1 }}>
        {commentaires.length === 0 ? (
          <Typography variant="body2" color="text.secondary">{t("gal.noComments")}</Typography>
        ) : (
          <List dense sx={{ maxHeight: 280, overflow: "auto" }}>
            {commentaires.map((c) => (
              <ListItem key={c.id} disableGutters
                secondaryAction={peutSupprimer && (
                  <Tooltip title={t("gp.deletePhoto")}>
                    <IconButton edge="end" size="small" onClick={() => supprimer(c.id)}
                      aria-label={t("gp.deletePhoto")}>
                      <DeleteOutlineIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                )}>
                <ListItemText
                  primary={c.texte}
                  secondary={c.auteur || t("gal.anonymous")}
                  primaryTypographyProps={{ sx: { wordBreak: "break-word" } }} />
              </ListItem>
            ))}
          </List>
        )}
        {err && <Typography variant="caption" color="error">{err}</Typography>}
      </DialogContent>
      <DialogActions sx={{ flexDirection: "column", alignItems: "stretch", gap: 1, p: 2 }}>
        <Stack direction="row" spacing={1}>
          <TextField size="small" value={auteur} onChange={(e) => setAuteur(e.target.value)}
            placeholder={t("gal.commentName")} sx={{ width: 150 }} inputProps={{ maxLength: 60 }} />
          <TextField size="small" fullWidth value={texte}
            onChange={(e) => setTexte(e.target.value)}
            placeholder={t("gal.commentPlaceholder")} inputProps={{ maxLength: 280 }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); envoyer(); } }} />
          <Button variant="contained" onClick={envoyer} disabled={envoi || !texte.trim()}
            aria-label={t("gal.commentSend")}><SendIcon fontSize="small" /></Button>
        </Stack>
        <Button onClick={onClose} size="small">{t("ed.cancel")}</Button>
      </DialogActions>
    </Dialog>
  );
}
