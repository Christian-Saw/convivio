import { useEffect, useState } from "react";
import {
  Button, Dialog, DialogTitle, DialogContent, DialogActions, Alert, Box,
  Typography, Stack, CircularProgress, Card, CardActionArea,
} from "@mui/material";
import HistoryIcon from "@mui/icons-material/History";
import { carnetSources, carnetApercu } from "../api/client";
import { useT } from "../i18n";
import ApercuImport from "./ApercuImport";

// « Ceux qui sont venus » — repartir d'un événement précédent du même compte.
//
// L'écran ne dit pas « importez votre liste ». Il dit ce que la soirée a
// appris : combien étaient invités, combien sont venus. La phrase « 142 sont
// venues » n'est pas une statistique — c'est un compliment qu'on fait à
// quelqu'un sur sa propre vie.
//
// Discipline : rien ici ne doit avoir l'air d'un CRM. Pas de segments, pas de
// score par personne, pas de tag « fiable ». On pose un fait sur la table et
// on se tait — c'est à la famille de trancher, pas au logiciel.
export default function ReprendreInvites({ id, onChange }) {
  const { t } = useT();
  const [sources, setSources] = useState(null);   // null = pas encore chargé
  const [ouvert, setOuvert] = useState(false);
  const [source, setSource] = useState(null);
  const [apercu, setApercu] = useState(null);
  const [apercuOuvert, setApercuOuvert] = useState(false);
  const [filtre, setFiltre] = useState("venus");
  const [err, setErr] = useState("");
  const [charge, setCharge] = useState(false);

  // On sonde une fois au montage : s'il n'y a aucun événement précédent à
  // reprendre, le bouton n'apparaît pas du tout. Pas d'UI morte.
  useEffect(() => {
    let vivant = true;
    carnetSources(id)
      .then((s) => vivant && setSources(s))
      .catch(() => vivant && setSources([]));
    return () => { vivant = false; };
  }, [id]);

  const choisirSource = (s) => {
    setSource(s);
    setErr("");
  };

  const lancer = async (f) => {
    setFiltre(f); setErr(""); setApercu(null);
    setCharge(true); setApercuOuvert(true); setOuvert(false);
    try {
      setApercu(await carnetApercu(id, source.id, f));
    } catch (x) { setErr(x.message); }
    finally { setCharge(false); }
  };

  const fermerTout = () => {
    setApercuOuvert(false); setApercu(null); setSource(null); setErr("");
    // La liste des sources a pu changer (le nouvel événement a des invités
    // maintenant) — on la relit en silence.
    carnetSources(id).then(setSources).catch(() => {});
  };

  if (!sources || sources.length === 0) return null;

  return (
    <>
      <Button variant="outlined" startIcon={<HistoryIcon />}
        onClick={() => { setSource(sources.length === 1 ? sources[0] : null); setOuvert(true); }}>
        {t("carnet.button")}
      </Button>

      <Dialog open={ouvert} onClose={() => setOuvert(false)} fullWidth maxWidth="sm">
        <DialogTitle>{t("carnet.title")}</DialogTitle>
        <DialogContent dividers>
          {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

          {/* Étape 1 — de quelle fête repart-on ? Sautée s'il n'y en a qu'une. */}
          {!source && (
            <Stack spacing={1}>
              <Typography variant="body2" color="text.secondary" mb={1}>
                {t("carnet.pickEvent")}
              </Typography>
              {sources.map((s) => (
                <Card key={s.id} variant="outlined">
                  <CardActionArea onClick={() => choisirSource(s)} sx={{ p: 2 }}>
                    <Typography fontWeight={700}>{s.titre}</Typography>
                    <Typography variant="body2" color="text.secondary">
                      {s.date} · {t("carnet.shortCount", { n: s.invites, v: s.venus })}
                    </Typography>
                  </CardActionArea>
                </Card>
              ))}
            </Stack>
          )}

          {/* Étape 2 — ce que la soirée a appris, puis la question. */}
          {source && (
            <Box>
              <Typography variant="body1" sx={{ lineHeight: 1.8 }}>
                {t("carnet.invitedLine", { titre: source.titre, n: source.invites })}{" "}
                <Box component="span" sx={{ fontWeight: 700 }}>
                  {t("carnet.cameLine", { v: source.venus })}
                </Box>
              </Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mt: 1, lineHeight: 1.8 }}>
                {source.decline > 0 && t("carnet.declinedLine", { n: source.decline })}{" "}
                {source.sans_reponse > 0 && t("carnet.noAnswerLine", { n: source.sans_reponse })}
              </Typography>
              <Typography variant="subtitle1" sx={{ mt: 3, fontWeight: 700 }}>
                {t("carnet.question")}
              </Typography>
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ flexWrap: "wrap", gap: 1 }}>
          <Button onClick={() => (source && sources.length > 1 ? setSource(null) : setOuvert(false))}>
            {source && sources.length > 1 ? t("carnet.back") : t("ed.close")}
          </Button>
          {source && (
            <>
              {/* L'option qui porte la valeur est mise en avant — mais aucune
                  n'est cachée : réinviter tout le monde est un choix légitime. */}
              <Button variant="contained" disabled={source.venus === 0}
                onClick={() => lancer("venus")}>
                {t("carnet.optCame")}
              </Button>
              <Button variant="outlined" onClick={() => lancer("tous")}>
                {t("carnet.optAll")}
              </Button>
              <Button variant="text" onClick={() => lancer("tous_choix")}>
                {t("carnet.optPick")}
              </Button>
            </>
          )}
        </DialogActions>
      </Dialog>

      <ApercuImport
        ouvert={apercuOuvert} onFermer={fermerTout}
        apercu={apercu} err={err} charge={charge}
        id={id} onChange={onChange}
        titre={t("carnet.previewTitle")}
        selectionnable={filtre === "tous_choix"}
        entete={source && (
          <Alert severity="info" icon={false} sx={{ mb: 2 }}>
            {t("carnet.previewNote", { titre: source.titre })}
          </Alert>
        )}
      />
    </>
  );
}
