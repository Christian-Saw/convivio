import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Box, Paper, Typography, Button, Alert, LinearProgress, Stack, Avatar,
} from "@mui/material";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import { voirLivraison, deposerLivraison } from "../api/client";
import { useT } from "../i18n";

// L'écran du professionnel.
//
// Son geste doit être PLUS SIMPLE qu'un WeTransfer, sinon il ne le fera pas
// deux fois. Pas de compte, pas de mot de passe, pas d'étape : il ouvre le
// lien, il choisit ses fichiers, c'est fini.
//
// Et une seule phrase le paie de sa peine : « 142 personnes verront vos
// photos ». C'est tout le modèle — on ne lui demande pas de nous recommander,
// on le rend beau devant la salle.
export default function Livraison() {
  const { t } = useT();
  const { jeton } = useParams();
  const inputRef = useRef(null);
  const [infos, setInfos] = useState(null);
  const [err, setErr] = useState("");
  const [envoi, setEnvoi] = useState(null);   // {faits, total}

  const charger = () =>
    voirLivraison(jeton).then(setInfos).catch((e) => setErr(e.message));

  useEffect(() => { charger(); }, [jeton]);   // eslint-disable-line

  const onFichiers = async (e) => {
    const fichiers = Array.from(e.target.files || []);
    e.target.value = "";
    if (!fichiers.length) return;
    setErr(""); setEnvoi({ faits: 0, total: fichiers.length });
    for (let i = 0; i < fichiers.length; i += 1) {
      try {
        await deposerLivraison(jeton, fichiers[i]);
      } catch (x) {
        // On s'arrête au premier refus (couloir plein, lien fermé) : insister
        // ne ferait qu'empiler des erreurs identiques.
        setErr(x.message);
        break;
      }
      setEnvoi({ faits: i + 1, total: fichiers.length });
    }
    setEnvoi(null);
    charger();
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 2 }}>
      <Paper elevation={3} sx={{ p: 4, width: 460, maxWidth: "94vw", textAlign: "center" }}>
        {err && !infos ? (
          <Alert severity="info">{err}</Alert>
        ) : !infos ? null : (
          <>
            <Avatar sx={{ bgcolor: "primary.main", width: 52, height: 52, mx: "auto", mb: 2 }}>
              <PhotoCameraIcon />
            </Avatar>
            <Typography variant="caption" color="text.secondary">{infos.nom}</Typography>
            <Typography variant="h6" gutterBottom>{infos.evenement}</Typography>

            {/* La phrase qui paie sa peine. Elle n'existe que parce qu'on
                tient la porte : c'est le nombre de gens ENTRÉS, pas le nombre
                d'invités ni le nombre de « oui ». */}
            {infos.venus > 0 && (
              <Typography variant="body1" sx={{ mb: 3, lineHeight: 1.7 }}>
                {t("livr.audience", { n: infos.venus })}
              </Typography>
            )}

            {err && <Alert severity="warning" sx={{ mb: 2 }}>{err}</Alert>}

            {envoi ? (
              <Box sx={{ my: 3 }}>
                <Typography variant="body2" color="text.secondary" mb={1}>
                  {t("livr.sending", { n: envoi.faits, total: envoi.total })}
                </Typography>
                <LinearProgress variant="determinate"
                  value={(envoi.faits / envoi.total) * 100} />
              </Box>
            ) : (
              <Stack spacing={1}>
                <Button variant="contained" size="large"
                  onClick={() => inputRef.current?.click()}
                  disabled={infos.restantes <= 0}>
                  {t("livr.choose")}
                </Button>
                <Typography variant="caption" color="text.secondary">
                  {infos.restantes > 0
                    ? t("livr.remaining", { n: infos.restantes })
                    : t("livr.full")}
                </Typography>
              </Stack>
            )}

            <input ref={inputRef} type="file" accept="image/*" multiple hidden
              onChange={onFichiers} />

            {infos.deposees > 0 && (
              <Alert severity="success" sx={{ mt: 3 }}>
                {t("livr.delivered", { n: infos.deposees })}
              </Alert>
            )}
          </>
        )}
      </Paper>
    </Box>
  );
}
