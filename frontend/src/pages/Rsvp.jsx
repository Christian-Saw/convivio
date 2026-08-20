import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Box, Paper, Typography, Button, Stack, Alert, CircularProgress,
  TextField, ToggleButton, ToggleButtonGroup, Avatar, MenuItem,
} from "@mui/material";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import EventAvailableIcon from "@mui/icons-material/EventAvailable";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import { rsvpInfo, rsvpRepondre } from "../api/client";
import { ajouterAuCalendrier } from "../utils/agenda";
import { track } from "../analytics";
import { useT } from "../i18n";
import PassPlace from "../components/PassPlace";
import PassJourJ from "../components/PassJourJ";
import PassApres from "../components/PassApres";
import ParoleAbsent from "../components/ParoleAbsent";
import ParureGroupe from "../components/ParureGroupe";

// Phase de l'événement au moment où l'invité ouvre son lien — pour savoir NON
// PAS seulement s'il revient, mais QUAND (la veille ? le matin ? le lendemain ?).
// Aucune PII : on ne renvoie qu'un mot-clé grossier.
function phaseEvenement(dateStr) {
  if (!dateStr) return "inconnu";
  const d = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(d.getTime())) return "inconnu";
  const auj = new Date(); auj.setHours(0, 0, 0, 0);
  if (d > auj) return "avant";
  if (d < auj) return "apres";
  return "jour_j";
}

export default function Rsvp() {
  const { t } = useT();
  const { id, code } = useParams();
  const [data, setData] = useState(null);
  const [erreur, setErreur] = useState("");
  const [reponse, setReponse] = useState("");
  const [nb, setNb] = useState(0);
  const [message, setMessage] = useState("");
  const [extra, setExtra] = useState({});
  const [envoye, setEnvoye] = useState(false);
  const [charge, setCharge] = useState(false);
  const [table, setTable] = useState(null);
  const [tableScellee, setTableScellee] = useState(false);
  // « La parole des absents » : au « non », la page ne se ferme pas.
  const [benediction, setBenediction] = useState("");

  useEffect(() => {
    rsvpInfo(id, code)
      .then((d) => {
        setData(d);
        setReponse(d.invite.rsvp_reponse || "");
        setNb(d.invite.rsvp_nb || 0);
        setExtra(d.invite.rsvp_extra || {});
        setTable(d.invite.table || null);
        setTableScellee(!!d.invite.table_scellee);
        // Mesure N7 : l'invité RÉOUVRE-t-il son lien ? Première visite → on pose
        // un repère local ; visites suivantes → un événement Umami (avec la phase).
        // Le repère reste sur l'appareil de l'invité (jamais transmis), clé par
        // (événement, code) pour ne pas confondre deux invités sur un même mobile.
        try {
          const cle = `convivio_rsvp_vu_${id}_${code}`;
          if (localStorage.getItem(cle)) {
            track("invite_lien_reouvert", { quand: phaseEvenement(d.evenement?.date), ev: id });
          } else {
            localStorage.setItem(cle, "1");
          }
        } catch { /* localStorage indisponible (navigation privée) : on ignore */ }
      })
      .catch((e) => setErreur(e.message));
  }, [id, code]);

  const envoyer = async () => {
    if (!reponse) return;
    setCharge(true); setErreur("");
    try {
      const r = await rsvpRepondre(id, code, { reponse, nb, message, extra });
      setTable(r?.table || null);
      setTableScellee(!!r?.table_scellee);
      setBenediction(r?.benediction || "");
      setEnvoye(true);
    } catch (e) { setErreur(e.message); } finally { setCharge(false); }
  };

  // « Aux couleurs des tiens » : la carte s'ouvre DÉJÀ habillée des couleurs
  // du groupe de l'invité. L'appartenance est montrée avant d'être dite —
  // c'est ce liseré, pas le texte, qui fait le travail.
  const parure = data?.parure || null;

  const Cadre = ({ children }) => (
    <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
      bgcolor: "background.default", p: 2 }}>
      <Paper elevation={3} sx={{
        p: 4, width: 440, maxWidth: "94vw", textAlign: "center",
        ...(parure?.couleur && {
          borderTop: "6px solid", borderColor: parure.couleur,
        }),
      }}>
        {children}
      </Paper>
    </Box>
  );

  if (erreur && !data) return <Cadre><Alert severity="error">{erreur}</Alert></Cadre>;
  if (!data) return <Cadre><CircularProgress /></Cadre>;

  const ev = data.evenement;

  // Jours restants — affiché seulement en phase « avant » et seulement si
  // l'échéance est proche assez pour vouloir dire quelque chose. « Dans 412
  // jours » n'est pas une information, c'est du bruit.
  const joursRestants = (() => {
    if (data.phase !== "avant" || !ev.date) return null;
    const cible = new Date(`${ev.date}T00:00:00`);
    if (Number.isNaN(cible.getTime())) return null;
    const auj = new Date(); auj.setHours(0, 0, 0, 0);
    const j = Math.round((cible - auj) / 86400000);
    return j > 0 && j <= 60 ? j : null;
  })();

  // ---------------------------------------------------------------------
  // Pass vivant (E8) : la même URL, un contenu qui change de phase.
  // La phase est décidée par le SERVEUR (backend/pass_vivant.py) — l'horloge
  // du téléphone d'un invité n'a pas à commander le dévoilement d'une place.
  // ---------------------------------------------------------------------
  if (data.phase === "jour_j") {
    return (
      <Cadre>
        <PassJourJ id={id} code={code} ev={ev}
          invite={{ ...data.invite, table, table_scellee: tableScellee }} />
      </Cadre>
    );
  }

  if (data.phase === "apres") {
    return <Cadre><PassApres id={id} ev={ev} /></Cadre>;
  }

  // Le « non » n'est plus un cul-de-sac. Dans nos familles, la bénédiction
  // d'un absent compte autant que sa présence — parfois plus quand c'est un
  // aîné. On cueille sa parole à l'instant exact où il vient de dire non.
  // Placé APRÈS les phases : le jour J et le lendemain, on ne redemande plus
  // à quelqu'un de bénir — la fête a eu lieu.
  if (envoye && reponse === "absent") {
    return (
      <Cadre>
        <Typography variant="h5" gutterBottom>{t("absent.title")}</Typography>
        <Typography color="text.secondary">{t("rsvp.savedMsg")}</Typography>
        <ParoleAbsent id={id} code={code} initial={benediction} />
        <Button variant="text" size="small" sx={{ mt: 3 }}
          onClick={() => setEnvoye(false)}>
          {t("rsvp.edit")}
        </Button>
      </Cadre>
    );
  }

  if (envoye) {
    return (
      <Cadre>
        <CheckCircleIcon sx={{ fontSize: 56, color: "success.main" }} />
        <Typography variant="h5" mt={1} gutterBottom>{t("rsvp.thanks")}</Typography>
        <Typography color="text.secondary" mb={reponse === "present" && table ? 2 : 3}>
          {reponse === "present" ? t("rsvp.confirmedMsg") : t("rsvp.savedMsg")}
        </Typography>
        {/* « La Place » : avant le jour J, l'invité apprend qu'une place
            l'attend — pas laquelle. C'est ce petit suspense qui le fait
            revenir le matin de la fête. */}
        {reponse === "present" && (
          <PassPlace table={table} scellee={tableScellee} />
        )}
        <Stack spacing={1}>
          {reponse === "present" && ev.date && (
            <Button variant="contained" startIcon={<EventAvailableIcon />}
              onClick={() => ajouterAuCalendrier({
                titre: ev.titre, date: ev.date, heure: ev.heure, lieu: ev.lieu_ceremonie,
              })}>
              {t("pub.addCalendar")}
            </Button>
          )}
          <Button variant="outlined" startIcon={<OpenInNewIcon />}
            onClick={() => window.open(`/e/${id}`, "_blank")}>
            {t("rsvp.viewProgram")}
          </Button>
          <Button variant="text" size="small" onClick={() => setEnvoye(false)}>
            {t("rsvp.edit")}
          </Button>
        </Stack>
      </Cadre>
    );
  }

  return (
    <Cadre>
      <Avatar sx={{ bgcolor: "primary.main", width: 44, height: 44, mx: "auto", mb: 1 }}>
        <MailOutlineIcon fontSize="small" />
      </Avatar>
      <Typography variant="caption" color="text.secondary">{ev.titre}</Typography>
      <Typography variant="h5" sx={{ mb: 0.5 }}>
        {t("rsvp.greeting", { name: data.invite.prenom || data.invite.nom })}
      </Typography>
      <Typography variant="body2" color="text.secondary" mb={joursRestants === null ? 2 : 0.5}>
        {ev.date}{ev.heure ? ` · ${ev.heure}` : ""}{ev.lieu_ceremonie ? ` · ${ev.lieu_ceremonie}` : ""}
      </Typography>
      {/* Compte à rebours : la raison la plus simple de rouvrir son lien. */}
      {joursRestants !== null && (
        <Typography variant="body2" color="primary" fontWeight={700} mb={2}>
          {joursRestants > 1
            ? t("pub.countdownDays", { d: joursRestants })
            : t("pass.tomorrow")}
        </Typography>
      )}

      {erreur && <Alert severity="error" sx={{ mb: 2 }}>{erreur}</Alert>}

      {/* La délégation : « vous porterez ces couleurs avec 40 autres proches
          de la mariée ». Placée AVANT la question, parce qu'elle change la
          nature de l'invitation — on n'est pas convié, on est des leurs. */}
      <ParureGroupe id={id} code={code} parure={parure}
        taille={data.parure_groupe} confirmeInitial={data.invite.pagne_confirme} />

      <Typography variant="subtitle2" gutterBottom>{t("rsvp.question")}</Typography>
      <ToggleButtonGroup exclusive value={reponse} onChange={(_, v) => v && setReponse(v)}
        fullWidth sx={{ mb: 2 }}>
        <ToggleButton value="present" color="success">{t("rsvp.yes")}</ToggleButton>
        <ToggleButton value="absent" color="error">{t("rsvp.no")}</ToggleButton>
      </ToggleButtonGroup>

      {reponse === "present" && (data.invite.accompagnants_max || 0) > 0 && (
        <TextField label={t("rsvp.companions", { n: data.invite.accompagnants_max })} type="number" value={nb}
          helperText={t("rsvp.companionsHelp", { n: data.invite.accompagnants_max })}
          onChange={(e) => setNb(Math.min(data.invite.accompagnants_max,
            Math.max(0, parseInt(e.target.value || "0", 10))))}
          fullWidth sx={{ mb: 2 }} inputProps={{ min: 0, max: data.invite.accompagnants_max }} />
      )}

      {reponse === "present" && (data.evenement.questions_rsvp || []).map((q) => (
        <TextField
          key={q.id}
          label={q.label}
          select={q.type === "choix"}
          value={extra[q.id] || ""}
          onChange={(e) => setExtra((x) => ({ ...x, [q.id]: e.target.value }))}
          fullWidth sx={{ mb: 2 }}
        >
          {q.type === "choix" && (q.options || []).map((o) => (
            <MenuItem key={o} value={o}>{o}</MenuItem>
          ))}
        </TextField>
      ))}

      <TextField label={t("rsvp.messageLabel")} value={message}
        onChange={(e) => setMessage(e.target.value)} fullWidth multiline minRows={2} sx={{ mb: 2 }} />

      <Button variant="contained" size="large" fullWidth disabled={!reponse || charge} onClick={envoyer}>
        {charge ? t("rsvp.sending") : t("rsvp.send")}
      </Button>
    </Cadre>
  );
}
