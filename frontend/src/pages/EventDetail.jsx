import { useEffect, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Box, Paper, Tabs, Tab, Typography, Button, Grid, TextField, Alert,
  Stack, Chip, Table, TableHead, TableRow, TableCell, TableBody, Dialog,
  DialogTitle, DialogContent, DialogActions, CircularProgress, LinearProgress,
  Card, CardContent, MenuItem, IconButton, Tooltip, Divider,
} from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import AddIcon from "@mui/icons-material/Add";
import QrCodeScannerIcon from "@mui/icons-material/QrCodeScanner";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import CheckIcon from "@mui/icons-material/Check";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import CloseIcon from "@mui/icons-material/Close";
import DownloadIcon from "@mui/icons-material/Download";
import { DatePicker } from "@mui/x-date-pickers/DatePicker";
import { TimePicker } from "@mui/x-date-pickers/TimePicker";
import dayjs from "dayjs";
import WhatsAppIcon from "@mui/icons-material/WhatsApp";
import ShareIcon from "@mui/icons-material/Share";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import { api, supprimerInvite, exporterInvitesCsv, telechargerRapportPdf, fetchImageObjectURL, listerRelances, cagnotteSuivi } from "../api/client";
import { useToast } from "../components/Toast";
import InvitationsTab from "../components/InvitationsTab";
import PhotoUpload from "../components/PhotoUpload";
import ImportInvites from "../components/ImportInvites";
import ReprendreInvites from "../components/ReprendreInvites";
import AnimatedNumber from "../components/AnimatedNumber";
import LieuPicker from "../components/LieuPicker";
import GaleriePanel from "../components/GaleriePanel";
import BenedictionsPanel from "../components/BenedictionsPanel";
import CotesPanel from "../components/CotesPanel";
import TrousseauPanel from "../components/TrousseauPanel";
import DonsPanel from "../components/DonsPanel";
import LivraisonPanel from "../components/LivraisonPanel";
import PlanTable from "../components/PlanTable";
import { SkeletonDetail } from "../components/Loaders";
import BoutonCopier from "../components/BoutonCopier";
import { useT } from "../i18n";

const PLANS = [
  { id: "essentiel", nom: "Essentiel", prix: "20 000 FCFA", reco: false,
    features: ["Jusqu'à 150 invités", "Tous les gabarits", "QR sécurisé", "Pointage le jour J"] },
  { id: "prestige", nom: "Prestige", prix: "49 000 FCFA", reco: true,
    features: ["Invités illimités", "Gabarits premium", "QR sécurisé", "Pointage + support"] },
];

export default function EventDetail() {
  const { t } = useT();
  const planLabel = (p) => ({ gratuit: "dash.planGratuit", essentiel: "dash.planEssentiel",
    prestige: "dash.planPrestige" }[p] ? t({ gratuit: "dash.planGratuit", essentiel: "dash.planEssentiel",
    prestige: "dash.planPrestige" }[p]) : (p ? p.charAt(0).toUpperCase() + p.slice(1) : ""));
  const { id } = useParams();
  const nav = useNavigate();
  const [onglet, setOnglet] = useState(0);
  const [ev, setEv] = useState(null);
  const [invites, setInvites] = useState([]);
  const [stats, setStats] = useState(null);
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(true);
  const [partage, setPartage] = useState(false);
  const [confirmSuppr, setConfirmSuppr] = useState(false);
  const [suppression, setSuppression] = useState(false);

  const supprimerEvenement = async () => {
    setSuppression(true);
    try {
      await api.supprimerEvenement(id);
      nav("/");
    } catch (e) { setErreur(e.message); setSuppression(false); setConfirmSuppr(false); }
  };

  const recharger = useCallback(async () => {
    setCharge(true);
    try {
      const [e, inv, st] = await Promise.all([
        api.voirEvenement(id), api.listerInvites(id), api.statistiques(id),
      ]);
      setEv(e); setInvites(inv); setStats(st);
    } catch (err) {
      setErreur(err.message);
    } finally {
      setCharge(false);
    }
  }, [id]);

  useEffect(() => { recharger(); }, [recharger]);

  if (charge && !ev) return <SkeletonDetail />;
  if (erreur && !ev) return <Alert severity="error">{erreur}</Alert>;

  return (
    <Box>
      <Button startIcon={<ArrowBackIcon />} onClick={() => nav("/")} sx={{ mb: 2 }}>
        {t("create.back")}
      </Button>
      <Stack direction="row" spacing={2} alignItems="center" mb={2} flexWrap="wrap">
        <Typography variant="h4" fontWeight={700}>
          {ev?.titre || [ev?.nom_marie, ev?.nom_mariee].filter(Boolean).join(" & ") || t("type.event")}
        </Typography>
        <Chip label={planLabel(ev?.plan)}
          color={ev?.plan === "gratuit" ? "default" : "secondary"} />
        <Chip label={ev?.statut_paiement === "paye" ? t("dash.paid") : t("dash.unpaid")}
          color={ev?.statut_paiement === "paye" ? "success" : "warning"} />
        {ev?.devise && <Chip label={ev.devise} variant="outlined" size="small" />}
        <Box sx={{ flexGrow: 1 }} />
        <Button variant="outlined" startIcon={<ShareIcon />} onClick={() => setPartage(true)}>
          {t("dash.publicPage")}
        </Button>
        <Button variant="outlined" startIcon={<QrCodeScannerIcon />}
          onClick={() => nav(`/evenements/${id}/scanner`)}>
          {t("ed.scannerMode")}
        </Button>
        <Tooltip title={t("ed.deleteEvent")}>
          <IconButton color="error" aria-label={t("ed.deleteEvent")}
            onClick={() => setConfirmSuppr(true)}>
            <DeleteOutlineIcon />
          </IconButton>
        </Tooltip>
      </Stack>
      <PartageDialog id={id} ev={ev} ouvert={partage} onClose={() => setPartage(false)} />

      <DemarrageChecklist id={id} ev={ev} invites={invites} stats={stats}
        onAller={setOnglet} onPartager={() => setPartage(true)} />

      <Dialog open={confirmSuppr} onClose={() => !suppression && setConfirmSuppr(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("ed.deleteEventQ")}</DialogTitle>
        <DialogContent>
          <Typography>
            {t("ed.deleteEventBody", { name: ev?.titre || [ev?.nom_marie, ev?.nom_mariee].filter(Boolean).join(" & ") || t("ed.thisEvent") })}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmSuppr(false)} disabled={suppression}>{t("ed.cancel")}</Button>
          <Button color="error" variant="contained" onClick={supprimerEvenement} disabled={suppression}>
            {suppression ? t("ed.deleting") : t("ed.deletePermanent")}
          </Button>
        </DialogActions>
      </Dialog>

      <Paper variant="outlined">
        <Tabs value={onglet} onChange={(_, v) => setOnglet(v)} variant="scrollable"
          scrollButtons="auto" allowScrollButtonsMobile
          sx={{ borderBottom: 1, borderColor: "divider" }}>
          <Tab label={t("ed.tabInfo")} />
          <Tab label={t("ed.tabGuests", { n: invites.length })} />
          <Tab label={t("ed.tabInvitations")} />
          <Tab label={t("ed.tabPayment")} />
          <Tab label={t("ed.tabStats")} />
          <Tab label={t("ed.tabRsvp")} />
          <Tab label={t("ed.tabSeating")} />
          <Tab label={t("ed.tabGallery")} />
          <Tab label={t("ed.tabBlessings")} />
          <Tab label={t("ed.tabPagne")} />
          <Tab label={t("ed.tabKeys")} />
          <Tab label={t("ed.tabGift")} />
          <Tab label={t("ed.tabDelivery")} />
        </Tabs>
        <Box p={3}>
          {onglet === 0 && <OngletInfos ev={ev} onSave={recharger} onNext={() => setOnglet(1)} />}
          {onglet === 1 && <OngletInvites id={id} ev={ev} invites={invites} onChange={recharger} onNext={() => setOnglet(2)} />}
          {onglet === 2 && <InvitationsTab id={id} ev={ev} invites={invites} onChange={recharger} onNext={() => setOnglet(3)} />}
          {onglet === 3 && <OngletPaiement id={id} ev={ev} onChange={recharger} onNext={() => setOnglet(4)} />}
          {onglet === 4 && <OngletStats stats={stats} id={id} ev={ev} />}
          {onglet === 5 && <OngletRsvp id={id} ev={ev} onChange={recharger} />}
          {onglet === 6 && <PlanTable id={id} />}
          {onglet === 7 && <GaleriePanel id={id} ev={ev} onChange={recharger} />}
          {/* « La parole des absents » : les vœux de ceux qui n'ont pas pu venir. */}
          {onglet === 8 && <BenedictionsPanel id={id} />}
          {/* « Aux couleurs des tiens » : l'aso-ebi, groupe par groupe. */}
          {onglet === 9 && <CotesPanel id={id} />}
          {/* Le trousseau : confier la porte sans donner un code partagé. */}
          {onglet === 10 && <TrousseauPanel id={id} />}
          {/* « À ton tour » : le cadeau des mariés à un proche. */}
          {onglet === 11 && <DonsPanel id={id} />}
          {/* La livraison professionnelle : on livre à une salle. */}
          {onglet === 12 && <LivraisonPanel id={id} />}
        </Box>
      </Paper>
    </Box>
  );
}

function OngletRsvp({ id, ev, onChange }) {
  const { t } = useT();
  const toast = useToast();
  const [questions, setQuestions] = useState(ev?.questions_rsvp || []);
  const [relances, setRelances] = useState(null);
  const [enreg, setEnreg] = useState(false);

  useEffect(() => { setQuestions(ev?.questions_rsvp || []); }, [ev]);
  useEffect(() => {
    listerRelances(id).then(setRelances).catch(() => {});
  }, [id]);

  const ajouter = () =>
    setQuestions((q) => [...q, { id: Math.random().toString(36).slice(2, 10), label: "", type: "texte", options: [] }]);
  const maj = (i, champ, val) =>
    setQuestions((q) => q.map((x, k) => (k === i ? { ...x, [champ]: val } : x)));
  const supprimer = (i) => setQuestions((q) => q.filter((_, k) => k !== i));

  const enregistrer = async () => {
    setEnreg(true);
    try {
      const nettoyees = questions
        .filter((q) => q.label.trim())
        .map((q) => ({
          ...q,
          options: q.type === "choix"
            ? (Array.isArray(q.options) ? q.options : String(q.options).split(",").map((s) => s.trim()).filter(Boolean))
            : [],
        }));
      await api.modifierEvenement(id, { questions_rsvp: nettoyees });
      toast(t("ed.questionsSaved"));
      onChange?.();
    } catch (e) { toast(e.message, "error"); } finally { setEnreg(false); }
  };

  const lienWa = (r) => {
    const tel = (r.telephone || "").replace(/[^0-9]/g, "");
    return `https://wa.me/${tel}?text=${encodeURIComponent(r.message)}`;
  };

  return (
    <Stack spacing={4}>
      {/* Éditeur de questions */}
      <Box>
        <Typography variant="h6" gutterBottom>{t("ed.customQuestions")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("ed.customQuestionsDesc")}
        </Typography>
        <Stack spacing={2}>
          {questions.map((q, i) => (
            <Stack key={q.id || i} direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="flex-start">
              <TextField label={t("ed.qQuestion")} value={q.label} size="small" sx={{ flex: 2 }}
                onChange={(e) => maj(i, "label", e.target.value)} />
              <TextField label={t("ed.qType")} select value={q.type} size="small" sx={{ width: 140 }}
                onChange={(e) => maj(i, "type", e.target.value)}>
                <MenuItem value="texte">{t("ed.qTypeText")}</MenuItem>
                <MenuItem value="choix">{t("ed.qTypeChoice")}</MenuItem>
              </TextField>
              {q.type === "choix" && (
                <TextField label={t("ed.qOptions")} size="small" sx={{ flex: 2 }}
                  value={Array.isArray(q.options) ? q.options.join(", ") : q.options || ""}
                  onChange={(e) => maj(i, "options", e.target.value.split(",").map((s) => s.trim()))} />
              )}
              <IconButton onClick={() => supprimer(i)} color="error"><DeleteOutlineIcon /></IconButton>
            </Stack>
          ))}
        </Stack>
        <Stack direction="row" spacing={1} mt={2}>
          <Button startIcon={<AddIcon />} onClick={ajouter}>{t("ed.addQuestion")}</Button>
          <Button variant="contained" onClick={enregistrer} disabled={enreg}>
            {enreg ? t("ed.saving") : t("ed.save")}
          </Button>
        </Stack>
      </Box>

      {/* Cagnotte */}
      <CagnotteOrga id={id} ev={ev} onChange={onChange} />

      {/* Relances */}
      <Box>
        <Typography variant="h6" gutterBottom>
          {relances ? t("ed.remindersCount", { n: relances.sans_reponse }) : t("ed.reminders")}
        </Typography>
        {!relances && <CircularProgress size={22} />}
        {relances && relances.invites.length === 0 && (
          <Alert severity="success">{t("ed.allReplied")}</Alert>
        )}
        {relances && relances.invites.length > 0 && (
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>{t("ed.guest")}</TableCell>
                <TableCell>{t("ed.phone")}</TableCell>
                <TableCell align="right">{t("ed.remind")}</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {relances.invites.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{[r.prenom, r.nom].filter(Boolean).join(" ")}</TableCell>
                  <TableCell>{r.telephone || <em>—</em>}</TableCell>
                  <TableCell align="right">
                    <Button size="small" variant="outlined" startIcon={<WhatsAppIcon />}
                      color="success" disabled={!r.telephone}
                      href={lienWa(r)} target="_blank" rel="noopener">
                      WhatsApp
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Box>
    </Stack>
  );
}

function CagnotteOrga({ id, ev, onChange }) {
  const { t } = useT();
  const toast = useToast();
  const [active, setActive] = useState(!!ev?.cagnotte_active);
  const [titre, setTitre] = useState(ev?.cagnotte_titre || "");
  const [message, setMessage] = useState(ev?.cagnotte_message || "");
  const [objectif, setObjectif] = useState(ev?.cagnotte_objectif || 0);
  // Qui porte les frais de transaction. Par défaut le donateur les couvre :
  // les mariés reçoivent le compte rond, et la plateforme ne comble plus la
  // différence de sa poche.
  const [fraisDonateur, setFraisDonateur] = useState(
    ev?.cagnotte_frais_donateur !== false);
  const [suivi, setSuivi] = useState(null);
  const [enreg, setEnreg] = useState(false);

  useEffect(() => {
    setActive(!!ev?.cagnotte_active);
    setTitre(ev?.cagnotte_titre || "");
    setMessage(ev?.cagnotte_message || "");
    setObjectif(ev?.cagnotte_objectif || 0);
    setFraisDonateur(ev?.cagnotte_frais_donateur !== false);
  }, [ev]);

  useEffect(() => { cagnotteSuivi(id).then(setSuivi).catch(() => {}); }, [id]);

  const enregistrer = async () => {
    setEnreg(true);
    try {
      await api.modifierEvenement(id, {
        cagnotte_active: active, cagnotte_titre: titre,
        cagnotte_message: message, cagnotte_objectif: Number(objectif) || 0,
        cagnotte_frais_donateur: fraisDonateur,
      });
      toast(t("ed.cagnotteSaved"));
      onChange?.();
      cagnotteSuivi(id).then(setSuivi).catch(() => {});
    } catch (e) { toast(e.message, "error"); } finally { setEnreg(false); }
  };

  return (
    <Box>
      <Typography variant="h6" gutterBottom>{t("ed.cagnotte")}</Typography>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {t("ed.cagnotteDesc")}
      </Typography>
      <Stack spacing={2} sx={{ maxWidth: 520 }}>
        <TextField select size="small" label={t("ed.state")} value={active ? "1" : "0"}
          onChange={(e) => setActive(e.target.value === "1")}>
          <MenuItem value="0">{t("ed.disabled")}</MenuItem>
          <MenuItem value="1">{t("ed.enabled")}</MenuItem>
        </TextField>
        <TextField size="small" label={t("ed.cagnotteTitle")} value={titre}
          onChange={(e) => setTitre(e.target.value)} />
        <TextField size="small" label={t("ed.cagnotteMsg")} value={message} multiline minRows={2}
          onChange={(e) => setMessage(e.target.value)} />
        <TextField size="small" label={t("ed.cagnotteGoal", { devise: ev?.devise || "CAD" })} type="number" value={objectif}
          onChange={(e) => setObjectif(e.target.value)} inputProps={{ min: 0 }} />

        {/* Le choix qui décide qui paie les frais bancaires. Formulé du point
            de vue des mariés — « ce que vous recevez » — parce que c'est la
            seule chose qui les intéresse. */}
        <TextField select size="small" label={t("ed.cagnotteFees")}
          value={fraisDonateur ? "1" : "0"}
          onChange={(e) => setFraisDonateur(e.target.value === "1")}
          helperText={fraisDonateur ? t("ed.cagnotteFeesOnHelp") : t("ed.cagnotteFeesOffHelp")}>
          <MenuItem value="1">{t("ed.cagnotteFeesOn")}</MenuItem>
          <MenuItem value="0">{t("ed.cagnotteFeesOff")}</MenuItem>
        </TextField>

        {/* Le décompte réel : brut, frais, net. Les mariés doivent savoir ce
            qui arrive vraiment sur leur compte, pas ce qui a été promis. */}
        {suivi?.nb_contributions > 0 && (
          <Alert severity="info" icon={false}>
            {t("ed.cagnotteNet", {
              brut: suivi.total, frais: suivi.frais ?? 0,
              net: suivi.net ?? suivi.total, devise: suivi.devise,
            })}
          </Alert>
        )}
        <Box>
          <Button variant="contained" onClick={enregistrer} disabled={enreg}>
            {enreg ? t("ed.saving") : t("ed.save")}
          </Button>
        </Box>
      </Stack>

      {suivi && (
        <Box mt={2}>
          <Alert severity="info" sx={{ mb: 1 }}>
            {t("ed.totalReceived", { total: Math.round(suivi.total).toLocaleString(), devise: suivi.devise, n: suivi.nb_contributions })}
          </Alert>
          {suivi.contributions.length > 0 && (
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>{t("ed.donor")}</TableCell><TableCell>{t("ed.message")}</TableCell>
                  <TableCell align="right">{t("ed.amount")}</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {suivi.contributions.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell>{c.donateur}</TableCell>
                    <TableCell>{c.message}</TableCell>
                    <TableCell align="right">
                      {Math.round(c.montant).toLocaleString("fr-FR")} {c.devise}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Box>
      )}
    </Box>
  );
}

function DemarrageChecklist({ id, ev, invites, stats, onAller, onPartager }) {
  const { t } = useT();
  const cle = `demarrage_masque_${id}`;
  const [masque, setMasque] = useState(() => localStorage.getItem(cle) === "1");

  const estMariage = (ev?.type || "mariage") === "mariage";
  const identiteOk = estMariage
    ? !!(ev?.nom_marie || ev?.nom_mariee)
    : !!ev?.titre;
  const etapes = [
    { fait: identiteOk, label: t("ed.stepIdentity"), onglet: 0 },
    { fait: !!(ev?.date_ceremonie && ev?.lieu_ceremonie), label: t("ed.stepDatePlace"), onglet: 0 },
    { fait: (invites?.length || 0) > 0, label: t("ed.stepGuests"), onglet: 1 },
    { fait: (invites || []).some((i) => i.statut && i.statut !== "en_attente"), label: t("ed.stepGenerate"), onglet: 2 },
    { fait: (stats?.taux_reponse || 0) > 0, label: t("ed.stepBroadcast"), onglet: null },
  ];
  const faits = etapes.filter((e) => e.fait).length;
  const pct = Math.round((faits / etapes.length) * 100);

  if (masque || faits === etapes.length) return null;

  const masquer = () => { localStorage.setItem(cle, "1"); setMasque(true); };

  return (
    <Paper variant="outlined" sx={{ p: 2.5, mb: 2, borderColor: "secondary.light",
      bgcolor: "rgba(37,99,235,0.04)" }}>
      <Stack direction="row" alignItems="center" mb={1}>
        <Typography variant="subtitle1" fontWeight={700} sx={{ flexGrow: 1 }}>
          {t("ed.getStarted", { n: faits, total: etapes.length })}
        </Typography>
        <IconButton size="small" onClick={masquer} aria-label={t("ed.hide")}><CloseIcon fontSize="small" /></IconButton>
      </Stack>
      <LinearProgress variant="determinate" value={pct} sx={{ height: 8, borderRadius: 4, mb: 1.5 }} />
      <Stack spacing={0.5}>
        {etapes.map((e, i) => (
          <Stack key={i} direction="row" spacing={1} alignItems="center"
            sx={{ cursor: e.onglet != null ? "pointer" : "default", py: 0.3 }}
            onClick={() => e.onglet != null ? onAller(e.onglet) : onPartager()}>
            {e.fait
              ? <CheckCircleIcon fontSize="small" color="success" />
              : <RadioButtonUncheckedIcon fontSize="small" color="disabled" />}
            <Typography variant="body2"
              sx={{ textDecoration: e.fait ? "line-through" : "none",
                color: e.fait ? "text.disabled" : "text.primary" }}>
              {e.label}
            </Typography>
          </Stack>
        ))}
      </Stack>
    </Paper>
  );
}

function PartageDialog({ id, ev, ouvert, onClose }) {
  const { t } = useT();
  const toast = useToast();
  const [qr, setQr] = useState("");
  const url = `${window.location.origin}/e/${id}`;
  const urlScan = `${window.location.origin}/scan/${id}`;

  useEffect(() => {
    let actif = true;
    if (ouvert) {
      fetchImageObjectURL(`/api/evenements/${id}/page-qr`)
        .then((u) => actif && setQr(u))
        .catch(() => {});
    }
    return () => { actif = false; };
  }, [ouvert, id]);

  return (
    <Dialog open={ouvert} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{t("ed.publicPageTitle")}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("ed.publicPageDesc")}
        </Typography>
        {qr && (
          <Box textAlign="center" mb={2}>
            <img src={qr} alt={t("ed.qrAlt")} width={180} height={180}
              style={{ borderRadius: 8 }} />
          </Box>
        )}
        <Stack direction="row" spacing={1} alignItems="center">
          <TextField size="small" fullWidth value={url} InputProps={{ readOnly: true }} />
          <BoutonCopier valeur={url} onCopie={() => toast(t("ed.linkCopied"))} />
        </Stack>

        <Divider sx={{ my: 2 }} />
        <Typography variant="subtitle2" gutterBottom>{t("ed.delegateScanner")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={1.5}>
          {t("ed.delegateDesc")}
        </Typography>
        <Stack direction="row" spacing={1} alignItems="center" mb={1}>
          <TextField size="small" fullWidth value={urlScan} InputProps={{ readOnly: true }} />
          <BoutonCopier valeur={urlScan} onCopie={() => toast(t("ed.scanLinkCopied"))} />
        </Stack>
        <Typography variant="body2">
          {t("ed.pinLabel")} <b>{ev?.pin_orga || "—"}</b>
          {/* `pin_faible` vient du serveur (pin_porte.est_faible) : il couvre
              la valeur d'usine mais aussi les suites et les répétitions, et
              reste vrai pour les événements créés avant cette hygiène. */}
          {(!ev?.pin_orga || ev?.pin_faible) && (
            <Typography component="span" variant="caption" color="warning.main" sx={{ ml: 1 }}>
              {t("ed.pinCustomize")}
            </Typography>
          )}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button href={url} target="_blank" rel="noopener" startIcon={<OpenInNewIcon />}>
          {t("ed.open")}
        </Button>
        <Button onClick={onClose}>{t("ed.close")}</Button>
      </DialogActions>
    </Dialog>
  );
}

function OngletInfos({ ev, onSave, onNext }) {
  const { t } = useT();
  const toast = useToast();
  const [form, setForm] = useState(ev);
  const [date, setDate] = useState(ev.date_ceremonie ? dayjs(ev.date_ceremonie) : null);
  const [heure, setHeure] = useState(ev.heure_ceremonie ? dayjs(`1970-01-01T${ev.heure_ceremonie}`) : null);
  const [heureRec, setHeureRec] = useState(ev.heure_reception ? dayjs(`1970-01-01T${ev.heure_reception}`) : null);
  const [err, setErr] = useState("");
  const maj = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const sauver = async () => {
    setErr("");
    try {
      await api.modifierEvenement(ev.id, {
        ...form,
        date_ceremonie: date && date.isValid() ? date.format("YYYY-MM-DD") : "",
        heure_ceremonie: heure && heure.isValid() ? heure.format("HH:mm") : "",
        heure_reception: heureRec && heureRec.isValid() ? heureRec.format("HH:mm") : "",
      });
      toast(t("ed.saved"));
      onSave();
    } catch (e) { setErr(e.message); }
  };

  return (
    <Box>
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      <Grid container spacing={2}>
        {(ev.type || "mariage") === "mariage" ? (
          <>
            <Grid item xs={12} sm={6}>
              <TextField label={t("create.groomFirst")} value={form.nom_marie || ""} onChange={maj("nom_marie")} fullWidth />
            </Grid>
            <Grid item xs={12} sm={6}>
              <TextField label={t("create.brideFirst")} value={form.nom_mariee || ""} onChange={maj("nom_mariee")} fullWidth />
            </Grid>
          </>
        ) : (
          <>
            <Grid item xs={12} sm={6}>
              <TextField label={t("create.titleLabel")} value={form.titre || ""} onChange={maj("titre")} fullWidth />
            </Grid>
            <Grid item xs={12} sm={6}>
              <TextField label={t("create.subtitleOptional")} value={form.sous_titre || ""} onChange={maj("sous_titre")} fullWidth />
            </Grid>
          </>
        )}
        <Grid item xs={12} sm={6}>
          <DatePicker label={t("ed.dateCeremony")} value={date} onChange={setDate}
            format="DD/MM/YYYY" slotProps={{ textField: { fullWidth: true } }} />
        </Grid>
        <Grid item xs={12} sm={6}>
          <TimePicker label={t("create.timeCeremony")} value={heure} onChange={setHeure} ampm={false}
            slotProps={{ textField: { fullWidth: true } }} />
        </Grid>
        <Grid item xs={12}>
          <LieuPicker label={t("ed.venueCeremony")} value={form.lieu_ceremonie || ""}
            onChange={(v) => setForm({ ...form, lieu_ceremonie: v })} />
        </Grid>
        <Grid item xs={12} sm={6}>
          <TimePicker label={t("ed.timeReceptionShort")} value={heureRec} onChange={setHeureRec} ampm={false}
            slotProps={{ textField: { fullWidth: true } }} />
        </Grid>
        <Grid item xs={12} sm={6} />
        <Grid item xs={12}>
          <LieuPicker label={t("ed.venueReception")} value={form.lieu_reception || ""}
            onChange={(v) => setForm({ ...form, lieu_reception: v })} />
        </Grid>
        <Grid item xs={12} sm={6}>
          <TextField label={t("ed.pinSimple")} value={form.pin_orga || ""} onChange={maj("pin_orga")} fullWidth />
        </Grid>
      </Grid>

      <Typography variant="caption" color="text.secondary" sx={{ mt: 2, display: "block" }}>
        {t("ed.infoHint")}
      </Typography>

      <Button variant="contained" sx={{ mt: 3 }} onClick={sauver}>{t("ed.save")}</Button>
      <Box sx={{ mt: 4, pt: 3, borderTop: "1px solid #eee" }}>
        <PhotoUpload eventId={ev.id} />
      </Box>
      <Box sx={{ mt: 4, pt: 2, borderTop: "1px solid #eee", textAlign: "right" }}>
        <Button variant="text" onClick={onNext}>{t("ed.continueGuests")}</Button>
      </Box>
    </Box>
  );
}

function OngletInvites({ id, ev, invites, onChange, onNext }) {
  const { t } = useT();
  const toast = useToast();
  const [ouvert, setOuvert] = useState(false);
  const [form, setForm] = useState({});
  const [err, setErr] = useState("");
  const [aSupprimer, setASupprimer] = useState(null); // invité en attente de confirmation
  const [recherche, setRecherche] = useState("");
  const quotaAtteint = invites.length >= (ev?.quota_invites || 0);
  const estMariage = (ev?.type || "mariage") === "mariage";
  const liste = invites.filter((i) =>
    `${i.nom} ${i.prenom} ${i.code}`.toLowerCase().includes(recherche.trim().toLowerCase()));

  const confirmerSuppression = async () => {
    const inv = aSupprimer;
    setASupprimer(null);
    try {
      await supprimerInvite(id, inv.id);
      toast(t("ed.guestDeleted", { name: `${inv.prenom || ""} ${inv.nom}`.trim() }));
      onChange();
    } catch (e) { toast(e.message, "error"); }
  };

  const ajouter = async () => {
    setErr("");
    try {
      await api.ajouterInvite(id, {
        nom: form.nom, prenom: form.prenom, cote: form.cote,
        telephone: form.telephone, accompagnants_max: form.accompagnants_max || 0,
      });
      setOuvert(false); setForm({}); onChange();
    } catch (e) { setErr(e.message); }
  };

  return (
    <Box>
      <Stack direction="row" justifyContent="space-between" alignItems="center" mb={2} flexWrap="wrap" gap={1}>
        <Typography variant="body2" color="text.secondary">
          {t("ed.guestsCount", { n: invites.length, quota: ev?.quota_invites, plan: ev?.plan })}
        </Typography>
        <Stack direction="row" spacing={1}>
          <Button variant="text" startIcon={<DownloadIcon />} disabled={invites.length === 0}
            onClick={async () => { try { await exporterInvitesCsv(id); } catch (e) { toast(e.message, "error"); } }}>
            {t("ed.csv")}
          </Button>
          {/* Troisième source d'import : le carnet. Ne s'affiche que si le
              compte a déjà un autre événement avec des invités en base. */}
          <ReprendreInvites id={id} onChange={onChange} />
          <ImportInvites id={id} onChange={onChange} />
          <Button variant="contained" startIcon={<AddIcon />} disabled={quotaAtteint}
            onClick={() => setOuvert(true)}>
            {t("ed.addGuest")}
          </Button>
        </Stack>
      </Stack>
      {quotaAtteint && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          {t("ed.quotaReached")}
        </Alert>
      )}
      {invites.length > 5 && (
        <TextField size="small" fullWidth placeholder={t("ed.searchGuest")}
          value={recherche} onChange={(e) => setRecherche(e.target.value)} sx={{ mb: 1.5 }} />
      )}
      <Box sx={{ overflowX: "auto" }}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>{t("ed.colName")}</TableCell><TableCell>{t("ed.colFirst")}</TableCell>
            {estMariage && <TableCell>{t("ed.colSide")}</TableCell>}<TableCell>{t("ed.phone")}</TableCell>
            <TableCell>{t("ed.colCode")}</TableCell><TableCell>{t("ed.colStatus")}</TableCell>
            <TableCell align="right"></TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {liste.map((i) => (
            <TableRow key={i.id}>
              <TableCell>{i.nom}</TableCell><TableCell>{i.prenom}</TableCell>
              {estMariage && <TableCell>{i.cote}</TableCell>}<TableCell>{i.telephone}</TableCell>
              <TableCell><code>{i.code}</code></TableCell>
              <TableCell>
                {(() => {
                  const map = {
                    arrive: { label: t("ed.stArrived"), color: "success" },
                    confirme: { label: `${t("ed.stConfirmed")}${i.rsvp_nb ? ` +${i.rsvp_nb}` : ""}`, color: "secondary" },
                    decline: { label: t("ed.stAbsent"), color: "default" },
                    genere: { label: t("ed.stGenerated"), color: "default" },
                    en_attente: { label: t("ed.stPending"), color: "warning" },
                  };
                  const st = map[i.statut] || { label: i.statut, color: "default" };
                  return <Chip size="small" label={st.label} color={st.color} variant="outlined" />;
                })()}
              </TableCell>
              <TableCell align="right">
                <IconButton size="small" color="error" aria-label="Supprimer"
                  onClick={() => setASupprimer(i)}>
                  <DeleteOutlineIcon fontSize="small" />
                </IconButton>
              </TableCell>
            </TableRow>
          ))}
          {liste.length === 0 && (
            <TableRow><TableCell colSpan={estMariage ? 7 : 6} align="center">
              <Typography color="text.secondary" py={2}>
                {invites.length === 0 ? t("ed.noGuests") : t("dash.noResults")}
              </Typography>
            </TableCell></TableRow>
          )}
        </TableBody>
      </Table>
      </Box>

      <Dialog open={ouvert} onClose={() => setOuvert(false)} fullWidth maxWidth="sm">
        <DialogTitle>{t("ed.addGuest")}</DialogTitle>
        <DialogContent>
          {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
          <Stack spacing={2} mt={1}>
            <TextField label={t("ed.colName")} value={form.nom || ""}
              onChange={(e) => setForm({ ...form, nom: e.target.value })} required />
            <TextField label={t("ed.colFirst")} value={form.prenom || ""}
              onChange={(e) => setForm({ ...form, prenom: e.target.value })} />
            {estMariage && (
              <TextField label={t("ed.fSide")} value={form.cote || ""}
                onChange={(e) => setForm({ ...form, cote: e.target.value })} />
            )}
            <TextField label={t("ed.phone")} value={form.telephone || ""}
              onChange={(e) => setForm({ ...form, telephone: e.target.value })} />
            <TextField label={t("ed.fCompanions")} type="number"
              value={form.accompagnants_max ?? 0}
              helperText={t("ed.fCompanionsHelp")}
              onChange={(e) => setForm({ ...form, accompagnants_max: Math.max(0, parseInt(e.target.value || "0", 10)) })}
              inputProps={{ min: 0 }} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOuvert(false)}>{t("ed.cancel")}</Button>
          <Button variant="contained" onClick={ajouter}>{t("ed.add")}</Button>
        </DialogActions>
      </Dialog>

      <Dialog open={!!aSupprimer} onClose={() => setASupprimer(null)}>
        <DialogTitle>{t("ed.deleteGuestQ")}</DialogTitle>
        <DialogContent>
          <Typography>
            {t("ed.deleteGuestBody", { name: aSupprimer ? `${aSupprimer.prenom || ""} ${aSupprimer.nom}`.trim() : "" })}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setASupprimer(null)}>{t("ed.cancel")}</Button>
          <Button color="error" variant="contained" onClick={confirmerSuppression}>{t("ed.delete")}</Button>
        </DialogActions>
      </Dialog>

      <Box sx={{ mt: 3, pt: 2, borderTop: "1px solid #eee", textAlign: "right" }}>
        <Button variant="text" disabled={invites.length === 0} onClick={onNext}>
          {t("ed.continueInvitations")}
        </Button>
      </Box>
    </Box>
  );
}

function OngletPaiement({ id, ev, onChange, onNext }) {
  const { t } = useT();
  const [err, setErr] = useState("");
  const [charge, setCharge] = useState("");

  if (ev?.statut_paiement === "paye") {
    return (
      <Box>
        <Alert severity="success">
          {t("ed.onPlan", { plan: ev.plan })}
        </Alert>
        <Box sx={{ mt: 3, textAlign: "right" }}>
          <Button variant="text" onClick={onNext}>{t("ed.continueTracking")}</Button>
        </Box>
      </Box>
    );
  }

  const payer = async (planId) => {
    setErr(""); setCharge(planId);
    try {
      const r = await api.payer(id, { plan: planId });
      window.location.href = r.url_paiement;
    } catch (e) { setErr(e.message); setCharge(""); }
  };

  const devise = ev?.devise || "CAD";
  const PRIX = {
    XOF: { essentiel: "20 000 FCFA", prestige: "49 000 FCFA" },
    CAD: { essentiel: "39 $CA", prestige: "99 $CA" },
  };
  const prixAffiche = (planId) => (PRIX[devise] || PRIX.CAD)[planId];

  const plansI18n = [
    { id: "essentiel", nom: t("dash.planEssentiel"), reco: false,
      features: [t("ed.featEss1"), t("ed.featEss2"), t("ed.featEss3"), t("ed.featEss4")] },
    { id: "prestige", nom: t("dash.planPrestige"), reco: true,
      features: [t("ed.featPres1"), t("ed.featPres2"), t("ed.featPres3"), t("ed.featPres4")] },
  ];

  return (
    <Box>
      <Typography variant="body2" color="text.secondary" mb={2}>
        {t("ed.freeCovers")}
      </Typography>
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

      <Grid container spacing={2}>
        {plansI18n.map((p) => (
          <Grid item xs={12} sm={6} md={5} key={p.id}>
            <Card variant="outlined"
              sx={{ height: "100%", position: "relative",
                borderColor: p.reco ? "secondary.main" : "divider",
                borderWidth: p.reco ? 2 : 1 }}>
              {p.reco && (
                <Chip size="small" color="secondary" label={t("ed.recommended")}
                  sx={{ position: "absolute", top: 12, insetInlineEnd: 12 }} />
              )}
              <CardContent>
                <Typography variant="h6">{p.nom}</Typography>
                <Typography variant="h4" color="primary.dark" sx={{ my: 1 }}>{prixAffiche(p.id)}</Typography>
                <Typography variant="caption" color="text.secondary">{t("ed.perEvent")}</Typography>
                <Stack spacing={0.8} sx={{ my: 2 }}>
                  {p.features.map((f) => (
                    <Stack key={f} direction="row" spacing={1} alignItems="center">
                      <CheckIcon fontSize="small" color="success" />
                      <Typography variant="body2">{f}</Typography>
                    </Stack>
                  ))}
                </Stack>
                <Button fullWidth variant={p.reco ? "contained" : "outlined"}
                  onClick={() => payer(p.id)} disabled={!!charge}>
                  {charge === p.id ? t("ed.redirecting") : t("ed.choosePlan")}
                </Button>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>

      <Box sx={{ mt: 3 }}>
        <Typography variant="caption" color="text.secondary">{t("ed.payMethods")}</Typography>
        <Stack direction="row" spacing={1} flexWrap="wrap" gap={1} sx={{ mt: 0.5 }}>
          {[t("ed.payCard"), "Apple Pay", "Google Pay"].map((m) => (
            <Chip key={m} label={m} size="small" variant="outlined" />
          ))}
        </Stack>
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1.5 }}>
          {t("ed.payNote")}
        </Typography>
      </Box>
    </Box>
  );
}

function OngletStats({ stats, id, ev }) {
  const { t } = useT();
  const toast = useToast();
  if (!stats) return <CircularProgress />;
  const taux = Math.round((stats.taux_presence || 0) * 100);
  const tauxRep = Math.round((stats.taux_reponse || 0) * 100);
  // N4 : transparence sur la politique de conservation (purge RGPD).
  const purgeFaite = stats.donnees_purgees;
  const datePurge = ev?.purge_invites_le ? ev.purge_invites_le.slice(0, 10) : "";
  const carte = (label, value, suffix = "") => (
    <Grid item xs={6} sm={4} md={3}>
      <Card variant="outlined"><CardContent>
        <Typography color="text.secondary" variant="body2">{label}</Typography>
        <Typography variant="h4" color="primary.dark">
          <AnimatedNumber value={value} suffix={suffix} />
        </Typography>
      </CardContent></Card>
    </Grid>
  );
  return (
    <Box>
      {purgeFaite && (
        <Alert severity="info" sx={{ mb: 2 }}>
          {t("ed.purgeDone", { d: datePurge })}
        </Alert>
      )}
      <Stack direction="row" justifyContent="flex-end" mb={2}>
        <Button variant="outlined" startIcon={<DownloadIcon />}
          onClick={async () => { try { await telechargerRapportPdf(id); } catch (e) { toast(e.message, "error"); } }}>
          {t("ed.pdfReport")}
        </Button>
      </Stack>
      <Grid container spacing={2}>
        {carte(t("ed.statGuests"), stats.total_invites)}
        {carte(t("ed.statConfirmed"), stats.confirmes ?? 0)}
        {carte(t("ed.statAbsent"), stats.absents ?? 0)}
        {carte(t("ed.statNoReply"), stats.sans_reponse ?? 0)}
        {carte(t("ed.statExpected"), stats.personnes_attendues ?? 0)}
        {carte(t("ed.statArrived"), stats.arrives)}
      </Grid>
      <Grid container spacing={2} mt={0}>
        <Grid item xs={12} sm={6}>
          <Card variant="outlined"><CardContent>
            <Typography color="text.secondary" variant="body2">{t("ed.rateReply")}</Typography>
            <Typography variant="h4" color="primary.dark"><AnimatedNumber value={tauxRep} suffix="%" /></Typography>
            <LinearProgress variant="determinate" value={tauxRep} sx={{ mt: 1.5, height: 8, borderRadius: 5 }} />
          </CardContent></Card>
        </Grid>
        <Grid item xs={12} sm={6}>
          <Card variant="outlined"><CardContent>
            <Typography color="text.secondary" variant="body2">{t("ed.ratePresence")}</Typography>
            <Typography variant="h4" color="primary.dark"><AnimatedNumber value={taux} suffix="%" /></Typography>
            <LinearProgress variant="determinate" value={taux} color="secondary" sx={{ mt: 1.5, height: 8, borderRadius: 5 }} />
          </CardContent></Card>
        </Grid>
      </Grid>
      {!purgeFaite && ev?.purge_invites_prevue && (
        <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 2 }}>
          {t("ed.purgePlanned", { d: ev.purge_invites_prevue, d2: ev.purge_photos_prevue || "—" })}
        </Typography>
      )}
    </Box>
  );
}
