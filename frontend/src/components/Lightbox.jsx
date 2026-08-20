import { useCallback, useEffect, useState } from "react";
import { Box, Typography, IconButton, Dialog, DialogTitle, DialogContent,
  DialogContentText, DialogActions, Button, Tooltip } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import DownloadIcon from "@mui/icons-material/Download";
import FlagOutlinedIcon from "@mui/icons-material/FlagOutlined";
import { useT } from "../i18n";

/**
 * Visionneuse plein écran réutilisable.
 * props :
 *   photos     : tableau d'identifiants (noms de fichier)
 *   index      : index affiché (< 0 = fermée)
 *   setIndex   : setter de l'index (reçoit -1 pour fermer)
 *   srcFor     : (nom) => URL de l'image
 *   onSignaler : (nom) => Promise — facultatif. Fourni UNIQUEMENT côté
 *                invité : l'organisateur n'a pas à se signaler à lui-même,
 *                il supprime.
 */
export default function Lightbox({ photos, index, setIndex, srcFor, onSignaler }) {
  const { t } = useT();
  const [aSignaler, setASignaler] = useState(null);   // nom en attente de confirmation
  const [signalees, setSignalees] = useState({});     // purement local, cf. plus bas
  const fermer = useCallback(() => setIndex(-1), [setIndex]);
  const precedent = useCallback(
    () => setIndex((i) => (i > 0 ? i - 1 : photos.length - 1)), [setIndex, photos.length]);
  const suivant = useCallback(
    () => setIndex((i) => (i < photos.length - 1 ? i + 1 : 0)), [setIndex, photos.length]);

  useEffect(() => {
    if (index < 0) return;
    const onKey = (e) => {
      if (e.key === "Escape") fermer();
      else if (e.key === "ArrowLeft") precedent();
      else if (e.key === "ArrowRight") suivant();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, fermer, precedent, suivant]);

  if (index < 0 || !photos[index]) return null;
  const nom = photos[index];

  const telecharger = () => {
    const a = document.createElement("a");
    a.href = srcFor(nom); a.download = nom;
    document.body.appendChild(a); a.click(); a.remove();
  };

  return (
    <Box onClick={fermer}
      sx={{ position: "fixed", inset: 0, zIndex: 1300, bgcolor: "rgba(0,0,0,0.92)",
        display: "flex", alignItems: "center", justifyContent: "center" }}>
      <IconButton onClick={fermer} aria-label={t("lb.close")}
        sx={{ position: "absolute", top: 12, right: 12, color: "#fff" }}>
        <CloseIcon />
      </IconButton>
      <IconButton onClick={(e) => { e.stopPropagation(); telecharger(); }} aria-label={t("lb.download")}
        sx={{ position: "absolute", top: 12, right: 60, color: "#fff" }}>
        <DownloadIcon />
      </IconButton>
      {/* Signalement — discret à dessein.
          Un bouton trop visible invite au clic distrait, et sur une galerie de
          mariage un signalement distrait masque le souvenir de quelqu'un.
          Assez présent pour être trouvé quand on en a besoin, assez effacé
          pour qu'on ne le remarque pas sinon. */}
      {onSignaler && (
        <Tooltip title={t("lb.signalerTitre")}>
          <span style={{ position: "absolute", top: 12, right: 108 }}>
            <IconButton aria-label={t("lb.signalerTitre")}
              disabled={Boolean(signalees[nom])}
              onClick={(e) => { e.stopPropagation(); setASignaler(nom); }}
              sx={{ color: signalees[nom] ? "rgba(255,255,255,0.35)" : "rgba(255,255,255,0.55)",
                "&:hover": { color: "#fff" } }}>
              <FlagOutlinedIcon fontSize="small" />
            </IconButton>
          </span>
        </Tooltip>
      )}
      <IconButton onClick={(e) => { e.stopPropagation(); precedent(); }} aria-label={t("lb.prev")}
        sx={{ position: "absolute", left: 8, color: "#fff" }}>
        <ChevronLeftIcon fontSize="large" />
      </IconButton>
      <Box component="img" src={srcFor(nom)} alt="" onClick={(e) => e.stopPropagation()}
        sx={{ maxWidth: "92vw", maxHeight: "88vh", borderRadius: 1,
          boxShadow: "0 10px 40px rgba(0,0,0,0.5)" }} />
      <IconButton onClick={(e) => { e.stopPropagation(); suivant(); }} aria-label={t("lb.next")}
        sx={{ position: "absolute", right: 8, color: "#fff" }}>
        <ChevronRightIcon fontSize="large" />
      </IconButton>
      <Typography sx={{ position: "absolute", bottom: 16, color: "rgba(255,255,255,0.8)" }}>
        {index + 1} / {photos.length}
      </Typography>

      {/* Confirmation. Un signalement n'est pas un like : on demande une
          seconde intention, et on dit ce qui va se passer. */}
      <Dialog open={Boolean(aSignaler)} onClose={() => setASignaler(null)}
        onClick={(e) => e.stopPropagation()}>
        <DialogTitle>{t("lb.signalerTitre")}</DialogTitle>
        <DialogContent>
          <DialogContentText>{t("lb.signalerTexte")}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setASignaler(null)}>{t("lb.signalerAnnuler")}</Button>
          <Button color="warning" variant="contained" onClick={async () => {
            const cible = aSignaler;
            setASignaler(null);
            // On marque localement pour éviter le double clic. Cet état ne
            // vient PAS du serveur et ne dit rien de l'issue : ni combien de
            // personnes ont signalé, ni si la photo a été masquée. La
            // discrétion est la moitié du dispositif — l'auteur de la photo
            // est dans la salle.
            setSignalees((s) => ({ ...s, [cible]: true }));
            try { await onSignaler(cible); } catch { /* silence volontaire */ }
          }}>{t("lb.signalerConfirmer")}</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
