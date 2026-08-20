import { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Box, Container, Typography, Button, Stack, Alert, CircularProgress,
  TextField, Divider, Chip, ImageList, ImageListItem, ThemeProvider, CssBaseline,
} from "@mui/material";
import { makeTheme } from "../theme.js";
import PlaceIcon from "@mui/icons-material/Place";
import EventIcon from "@mui/icons-material/Event";
import ScheduleIcon from "@mui/icons-material/Schedule";
import CollectionsIcon from "@mui/icons-material/Collections";
import VolunteerActivismIcon from "@mui/icons-material/VolunteerActivism";
import EventAvailableIcon from "@mui/icons-material/EventAvailable";
import IosShareIcon from "@mui/icons-material/IosShare";
import { LinearProgress } from "@mui/material";
import { ToggleButton, ToggleButtonGroup, MenuItem } from "@mui/material";
import { ajouterAuCalendrier, partager } from "../utils/agenda";
import { useT } from "../i18n";
import { track } from "../analytics";
import LangSwitcher from "../components/LangSwitcher";
import { SkeletonPublic } from "../components/Loaders";
import {
  publicEvenement, galerieListe, galerieImageUrl,
  cagnottePublique, cagnotteContribuer, cagnotteDecompte,
  rsvpInfo, rsvpRepondre, publicInviteApercuUrl,
} from "../api/client";

// Compte à rebours simple à partir d'une date "YYYY-MM-DD" (+ heure éventuelle).
function useCompteARebours(dateStr, heureStr) {
  const [maintenant, setMaintenant] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setMaintenant(Date.now()), 60000);
    return () => clearInterval(t);
  }, []);
  return useMemo(() => {
    if (!dateStr) return null;
    const iso = `${dateStr}T${(heureStr || "00:00").slice(0, 5)}:00`;
    const cible = new Date(iso).getTime();
    if (Number.isNaN(cible)) return null;
    const diff = cible - maintenant;
    if (diff <= 0) return { passe: true };
    const jours = Math.floor(diff / 86400000);
    const heures = Math.floor((diff % 86400000) / 3600000);
    return { passe: false, jours, heures };
  }, [dateStr, heureStr, maintenant]);
}

function lienCarte(lieu) {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(lieu)}`;
}

// Page publique invité : thème clair forcé (lisible même en mode sombre),
// avec la direction d'écriture courante (RTL pour l'arabe).
export default function EventPublic() {
  const { dir } = useT();
  const themeClair = useMemo(() => makeTheme("light", dir), [dir]);
  return (
    <ThemeProvider theme={themeClair}>
      <CssBaseline />
      <EventPublicInner />
    </ThemeProvider>
  );
}

function EventPublicInner() {
  const { t } = useT();
  const { id, code: codeInvite } = useParams();
  const navigate = useNavigate();
  const [ev, setEv] = useState(null);
  const [erreur, setErreur] = useState("");
  const [photos, setPhotos] = useState([]);
  const [code, setCode] = useState("");
  const [cagnotte, setCagnotte] = useState(null);
  const [invite, setInvite] = useState(null); // données de l'invité (mode personnalisé)
  const [inviteErreur, setInviteErreur] = useState("");

  useEffect(() => {
    if (codeInvite) {
      rsvpInfo(id, codeInvite)
        .then((d) => setInvite(d.invite ? { ...d.invite, questions: d.evenement?.questions_rsvp || [] } : null))
        .catch(() => setInviteErreur(t("pub.inviteNotFound")));
    }
  }, [id, codeInvite]);

  useEffect(() => {
    publicEvenement(id).then(setEv).catch((e) => setErreur(e.message));
  }, [id]);

  useEffect(() => {
    if (ev?.galerie_active) {
      galerieListe(id).then((d) => setPhotos(d.photos || [])).catch(() => {});
    }
    if (ev?.cagnotte_active) {
      cagnottePublique(id).then(setCagnotte).catch(() => {});
    }
  }, [ev, id]);

  const rebours = useCompteARebours(ev?.date, ev?.heure);

  if (erreur) {
    return (
      <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", p: 2 }}>
        <Alert severity="error">{erreur}</Alert>
      </Box>
    );
  }
  if (!ev) return <SkeletonPublic />;

  const primaire = ev.couleur_primaire || "#2563EB";
  const secondaire = ev.couleur_secondaire || "#0F172A";
  const allerRsvp = () => {
    if (code.trim()) navigate(`/e/${id}/${encodeURIComponent(code.trim())}`);
  };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "#F6F8FB", pb: 8 }}>
      {/* Bandeau d'en-tête */}
      <Box
        sx={{
          position: "relative",
          backgroundColor: secondaire,
          backgroundImage: `linear-gradient(135deg, ${secondaire} 0%, ${primaire} 100%)`,
          color: "#fff", textAlign: "center", py: { xs: 7, md: 10 }, px: 2,
        }}
      >
        <Box sx={{ position: "absolute", top: 8, insetInlineEnd: 8 }}>
          <LangSwitcher couleur="#fff" />
        </Box>
        <Typography sx={{ fontSize: 54, lineHeight: 1, mb: 1 }}>{ev.motif || "✦"}</Typography>
        <Typography variant="h3" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700 }}>
          {ev.titre}
        </Typography>
        {ev.sous_titre && (
          <Typography variant="h6" sx={{ mt: 1, opacity: 0.92, fontWeight: 400 }}>
            {ev.sous_titre}
          </Typography>
        )}
        {invite && (
          <Typography sx={{ mt: 1.5, opacity: 0.95 }}>
            {t("pub.hello", { name: invite.prenom || invite.nom })}
          </Typography>
        )}
        {ev.date && (
          <Chip
            icon={<EventIcon sx={{ color: "#fff !important" }} />}
            label={`${ev.date}${ev.heure ? ` · ${ev.heure}` : ""}`}
            sx={{ mt: 2.5, color: "#fff", bgcolor: "rgba(255,255,255,0.18)", fontWeight: 600 }}
          />
        )}
        {rebours && !rebours.passe && (
          <Typography sx={{ mt: 2, opacity: 0.95 }}>
            {rebours.jours < 2
              ? t("pub.countdownSoon", { d: rebours.jours, h: rebours.heures })
              : t("pub.countdownDays", { d: rebours.jours })}
          </Typography>
        )}
        {rebours?.passe && (
          <Typography sx={{ mt: 2, opacity: 0.9, fontStyle: "italic" }}>
            {t("pub.passed")}
          </Typography>
        )}
        <Stack direction="row" spacing={1.5} justifyContent="center" mt={3} flexWrap="wrap">
          {ev.date && (
            <Button size="small" startIcon={<EventAvailableIcon />}
              onClick={() => ajouterAuCalendrier({
                titre: ev.titre, date: ev.date, heure: ev.heure,
                lieu: ev.lieu_ceremonie, description: ev.mot_hotes,
              })}
              sx={{ color: "#fff", borderColor: "rgba(255,255,255,0.6)" }} variant="outlined">
              {t("pub.addCalendar")}
            </Button>
          )}
          <Button size="small" startIcon={<IosShareIcon />} variant="outlined"
            onClick={() => partager({ titre: ev.titre, texte: ev.titre, url: window.location.href })}
            sx={{ color: "#fff", borderColor: "rgba(255,255,255,0.6)" }}>
            {t("pub.share")}
          </Button>
        </Stack>
      </Box>

      <Container maxWidth="sm" sx={{ mt: -4 }}>
        <Stack spacing={2.5}>
          {/* Mot des hôtes */}
          {ev.mot_hotes && (
            <Carte>
              <Typography sx={{ fontStyle: "italic", fontSize: 18, lineHeight: 1.6, textAlign: "center" }}>
                « {ev.mot_hotes} »
              </Typography>
            </Carte>
          )}

          {/* Programme & lieux */}
          {(ev.lieu_ceremonie || ev.lieu_reception) && (
            <Carte>
              <Titre icon={<ScheduleIcon />} couleur={primaire}>{t("pub.program")}</Titre>
              <Stack spacing={2} mt={1}>
                {ev.lieu_ceremonie && (
                  <Lieu nom={t("pub.ceremony")} lieu={ev.lieu_ceremonie} heure={ev.heure} couleur={primaire} />
                )}
                {ev.lieu_reception && (
                  <Lieu nom={t("pub.reception")} lieu={ev.lieu_reception} heure={ev.heure_reception} couleur={primaire} />
                )}
              </Stack>
            </Carte>
          )}

          {/* RSVP — personnalisé si on a le code de l'invité, sinon saisie du code */}
          <Carte>
            <Titre couleur={primaire}>{t("pub.rsvpTitle")}</Titre>
            {codeInvite ? (
              <RsvpInline id={id} code={codeInvite} invite={invite} erreur={inviteErreur}
                ev={ev} couleur={primaire} />
            ) : (
              <>
                <Typography variant="body2" color="text.secondary" mt={0.5} mb={2}>
                  {t("pub.enterCodePrompt")}
                </Typography>
                <Stack direction="row" spacing={1}>
                  <TextField
                    size="small" fullWidth placeholder={t("pub.codePlaceholder")} value={code}
                    onChange={(e) => setCode(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && allerRsvp()}
                  />
                  <Button variant="contained" onClick={allerRsvp}
                    sx={{ bgcolor: primaire, "&:hover": { bgcolor: primaire, filter: "brightness(0.92)" } }}>
                    {t("pub.respond")}
                  </Button>
                </Stack>
              </>
            )}
          </Carte>

          {/* Message complémentaire */}
          {ev.message && (
            <Carte>
              <Typography variant="body2" sx={{ whiteSpace: "pre-line", textAlign: "center" }}>
                {ev.message}
              </Typography>
            </Carte>
          )}

          {/* Cagnotte */}
          {ev.cagnotte_active && cagnotte && (
            <Carte>
              <Titre icon={<VolunteerActivismIcon />} couleur={primaire}>
                {cagnotte.titre}
              </Titre>
              {cagnotte.message && (
                <Typography variant="body2" color="text.secondary" mt={0.5}>
                  {cagnotte.message}
                </Typography>
              )}
              <CagnotteContenu id={id} cagnotte={cagnotte} couleur={primaire} />
            </Carte>
          )}

          {/* Galerie live */}
          {ev.galerie_active && photos.length > 0 && (
            <Carte>
              <Titre icon={<CollectionsIcon />} couleur={primaire}>{t("pub.gallery")}</Titre>
              <ImageList cols={3} gap={6} sx={{ mt: 1, mb: 0 }}>
                {photos.slice(0, 12).map((p) => (
                  <ImageListItem key={p}>
                    <img src={galerieImageUrl(id, p)} alt="" loading="lazy"
                      style={{ borderRadius: 8, aspectRatio: "1", objectFit: "cover" }} />
                  </ImageListItem>
                ))}
              </ImageList>
              <Button fullWidth sx={{ mt: 1, color: primaire }}
                onClick={() => navigate(`/galerie/${id}`)}>
                {t("pub.viewGallery")}
              </Button>
            </Carte>
          )}

          <Divider sx={{ pt: 1 }} />
          <Box sx={{ textAlign: "center", py: 1 }}>
            <Typography variant="caption" color="text.secondary" display="block">
              {t("pub.poweredBy")} <b>Convivio</b>
            </Typography>
            <Button size="small" href="/?ref=page" sx={{ mt: 0.5 }}
              onClick={() => track("viral_cta_clic", { source: "page_publique" })}>
              {t("pub.viralCta")}
            </Button>
          </Box>
        </Stack>
      </Container>
    </Box>
  );
}

function RsvpInline({ id, code, invite, erreur, ev, couleur }) {
  const { t } = useT();
  const [reponse, setReponse] = useState("");
  const [nb, setNb] = useState(0);
  const [message, setMessage] = useState("");
  const [extra, setExtra] = useState({});
  const [envoye, setEnvoye] = useState(false);
  const [charge, setCharge] = useState(false);
  const [err, setErr] = useState("");
  const [table, setTable] = useState(null);

  useEffect(() => {
    if (invite) {
      setReponse(invite.rsvp_reponse || "");
      setNb(invite.rsvp_nb || 0);
      setExtra(invite.rsvp_extra || {});
      setTable(invite.table || null);
    }
  }, [invite]);

  if (erreur) return <Alert severity="error" sx={{ mt: 1 }}>{erreur}</Alert>;
  if (!invite) return <CircularProgress size={22} sx={{ display: "block", mx: "auto", my: 2 }} />;

  const envoyer = async () => {
    if (!reponse) return;
    setCharge(true); setErr("");
    try {
      const r = await rsvpRepondre(id, code, { reponse, nb, message, extra });
      setTable(r?.table || null);
      setEnvoye(true);
    } catch (e) { setErr(e.message); } finally { setCharge(false); }
  };

  const questions = invite.questions || [];

  if (envoye) {
    return (
      <Box textAlign="center" mt={1}>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>{t("rsvp.thanks")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {reponse === "present" ? t("rsvp.confirmedMsg") : t("rsvp.savedMsg")}
        </Typography>
        {reponse === "present" && table && (
          <Box sx={{ mb: 2, p: 1.5, borderRadius: 2, display: "inline-block",
            bgcolor: "rgba(0,0,0,0.04)", border: "1px solid", borderColor: "divider" }}>
            <Typography variant="caption" color="text.secondary" display="block">{t("rsvp.yourSeat")}</Typography>
            <Typography variant="h6" fontWeight={800} sx={{ color: couleur }}>
              {table}
            </Typography>
          </Box>
        )}
        {reponse === "present" && (
          <Stack spacing={1.5} alignItems="center">
            <Box component="img" src={publicInviteApercuUrl(id, code)} alt="Votre invitation"
              onError={(e) => { e.target.style.display = "none"; }}
              sx={{ maxWidth: 260, width: "100%", borderRadius: 2, border: "1px solid #eee" }} />
            <Stack direction="row" spacing={1} flexWrap="wrap" justifyContent="center" useFlexGap>
              <Button size="small" variant="outlined"
                onClick={() => window.open(publicInviteApercuUrl(id, code), "_blank")}>
                {t("rsvp.viewInvitation")}
              </Button>
              <Button size="small" variant="contained"
                component="a" href={publicInviteApercuUrl(id, code)}
                download={`invitation_${code}.png`}
                sx={{ bgcolor: couleur, "&:hover": { bgcolor: couleur, filter: "brightness(0.92)" } }}>
                {t("rsvp.download")}
              </Button>
              {ev?.date && (
                <Button size="small" startIcon={<EventAvailableIcon />}
                  onClick={() => ajouterAuCalendrier({
                    titre: ev.titre, date: ev.date, heure: ev.heure, lieu: ev.lieu_ceremonie })}>
                  {t("rsvp.calendarShort")}
                </Button>
              )}
            </Stack>
            <Button size="small" onClick={() => setEnvoye(false)}>{t("rsvp.edit")}</Button>
          </Stack>
        )}
      </Box>
    );
  }

  return (
    <Box mt={1}>
      {err && <Alert severity="error" sx={{ mb: 1.5 }}>{err}</Alert>}
      <ToggleButtonGroup exclusive value={reponse} onChange={(_, v) => v && setReponse(v)}
        fullWidth sx={{ mb: 2 }}>
        <ToggleButton value="present" color="success">{t("rsvp.yes")}</ToggleButton>
        <ToggleButton value="absent" color="error">{t("rsvp.no")}</ToggleButton>
      </ToggleButtonGroup>

      {reponse === "present" && (
        <Stack spacing={2}>
          {(invite.accompagnants_max || 0) > 0 && (
            <TextField label={t("rsvp.companions", { n: invite.accompagnants_max })} type="number"
              value={nb} size="small" helperText={t("rsvp.companionsHelp", { n: invite.accompagnants_max })}
              onChange={(e) => setNb(Math.min(invite.accompagnants_max,
                Math.max(0, parseInt(e.target.value || "0", 10))))}
              inputProps={{ min: 0, max: invite.accompagnants_max }} />
          )}
          {questions.map((q) => (
            <TextField key={q.id} label={q.label} size="small"
              select={q.type === "choix"} value={extra[q.id] || ""}
              onChange={(e) => setExtra((x) => ({ ...x, [q.id]: e.target.value }))}>
              {q.type === "choix" && (q.options || []).map((o) => (
                <MenuItem key={o} value={o}>{o}</MenuItem>
              ))}
            </TextField>
          ))}
        </Stack>
      )}

      <TextField label={t("rsvp.messageLabel")} value={message} size="small"
        onChange={(e) => setMessage(e.target.value)} fullWidth multiline minRows={2} sx={{ my: 2 }} />

      <Button variant="contained" fullWidth disabled={!reponse || charge} onClick={envoyer}
        sx={{ bgcolor: couleur, "&:hover": { bgcolor: couleur, filter: "brightness(0.92)" } }}>
        {charge ? t("rsvp.sending") : t("rsvp.send")}
      </Button>
    </Box>
  );
}

function CagnotteContenu({ id, cagnotte, couleur }) {
  const { t } = useT();
  const [donateur, setDonateur] = useState("");
  const [montant, setMontant] = useState("");
  const [message, setMessage] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [err, setErr] = useState("");

  const fmt = (n) => `${Math.round(n).toLocaleString("fr-FR")} ${cagnotte.devise}`;
  const pct = cagnotte.objectif > 0
    ? Math.min(100, Math.round((cagnotte.total / cagnotte.objectif) * 100)) : null;

  // Décompte en direct : le donateur doit voir ce qu'il paie AVANT de cliquer.
  // Un écart découvert sur un relevé bancaire est une trahison, même de 4 $.
  const [decompte, setDecompte] = useState(null);
  const minimum = decompte?.minimum
    ?? (["XOF", "XAF"].includes(cagnotte.devise) ? 1000 : 5);

  useEffect(() => {
    const m = parseFloat(montant || "0");
    if (!m) { setDecompte(null); return undefined; }
    // On laisse le temps de finir de taper avant d'interroger le serveur.
    const t0 = setTimeout(() => {
      cagnotteDecompte(id, m).then(setDecompte).catch(() => setDecompte(null));
    }, 350);
    return () => clearTimeout(t0);
  }, [id, montant]);

  const contribuer = async () => {
    const m = parseFloat(montant || "0");
    if (!m || m < minimum) { setErr(t("cagnotte.minError", { min: minimum, devise: cagnotte.devise })); return; }
    setEnvoi(true); setErr("");
    try {
      const r = await cagnotteContribuer(id, { donateur, montant: m, message });
      if (r.url_paiement) window.location.href = r.url_paiement;
    } catch (e) { setErr(e.message); setEnvoi(false); }
  };

  return (
    <Box mt={2}>
      <Stack direction="row" justifyContent="space-between" alignItems="baseline">
        <Typography variant="h5" fontWeight={700} sx={{ color: couleur }}>
          {fmt(cagnotte.total)}
        </Typography>
        {cagnotte.objectif > 0 && (
          <Typography variant="caption" color="text.secondary">
            {t("cagnotte.goal", { x: fmt(cagnotte.objectif) })}
          </Typography>
        )}
      </Stack>
      {pct !== null && (
        <LinearProgress variant="determinate" value={pct}
          sx={{ height: 8, borderRadius: 4, my: 1,
            "& .MuiLinearProgress-bar": { bgcolor: couleur } }} />
      )}
      <Typography variant="caption" color="text.secondary">
        {t("cagnotte.contributions", { n: cagnotte.nb_contributions })}
      </Typography>

      {err && <Alert severity="error" sx={{ my: 1 }}>{err}</Alert>}

      <Stack spacing={1.5} mt={2}>
        <TextField size="small" label={t("cagnotte.name")} value={donateur}
          onChange={(e) => setDonateur(e.target.value)} />
        <TextField size="small" type="number" value={montant}
          label={decompte?.frais_donateur === false
            ? t("cagnotte.amount", { devise: cagnotte.devise })
            : t("cagnotte.amountToCouple", { devise: cagnotte.devise })}
          onChange={(e) => setMontant(e.target.value)} inputProps={{ min: minimum }} />

        {/* Le décompte, en clair. Trois lignes, aucune surprise possible. */}
        {decompte?.paye > 0 && (
          <Box sx={{ px: 1.5, py: 1, bgcolor: "action.hover", borderRadius: 2 }}>
            <Stack direction="row" justifyContent="space-between">
              <Typography variant="caption" color="text.secondary">
                {t("cagnotte.breakdownCouple")}
              </Typography>
              <Typography variant="caption" fontWeight={700}>{fmt(decompte.net)}</Typography>
            </Stack>
            <Stack direction="row" justifyContent="space-between">
              <Typography variant="caption" color="text.secondary">
                {t("cagnotte.breakdownFees")}
              </Typography>
              <Typography variant="caption">{fmt(decompte.frais)}</Typography>
            </Stack>
            <Stack direction="row" justifyContent="space-between"
              sx={{ mt: 0.5, pt: 0.5, borderTop: "1px solid", borderColor: "divider" }}>
              <Typography variant="body2" fontWeight={700}>
                {t("cagnotte.breakdownYouPay")}
              </Typography>
              <Typography variant="body2" fontWeight={700} sx={{ color: couleur }}>
                {fmt(decompte.paye)}
              </Typography>
            </Stack>
          </Box>
        )}
        <TextField size="small" label={t("cagnotte.note")} value={message} multiline minRows={2}
          onChange={(e) => setMessage(e.target.value)} />
        <Button variant="contained" disabled={envoi} onClick={contribuer}
          sx={{ bgcolor: couleur, "&:hover": { bgcolor: couleur, filter: "brightness(0.92)" } }}>
          {envoi ? t("cagnotte.redirecting") : t("cagnotte.contribute")}
        </Button>
      </Stack>

      {cagnotte.contributions.length > 0 && (
        <Stack spacing={1} mt={2}>
          {cagnotte.contributions.slice(0, 8).map((c) => (
            <Box key={c.id} sx={{ borderTop: "1px solid #eee", pt: 1 }}>
              <Stack direction="row" justifyContent="space-between">
                <Typography variant="body2" fontWeight={600}>{c.donateur}</Typography>
                <Typography variant="body2" sx={{ color: couleur }}>{fmt(c.montant)}</Typography>
              </Stack>
              {c.message && (
                <Typography variant="caption" color="text.secondary">« {c.message} »</Typography>
              )}
            </Box>
          ))}
        </Stack>
      )}
    </Box>
  );
}

function Carte({ children }) {
  return (
    <Box sx={{ bgcolor: "#fff", borderRadius: 3, p: 3, boxShadow: "0 6px 24px rgba(15,23,42,0.06)" }}>
      {children}
    </Box>
  );
}

function Titre({ children, icon, couleur }) {
  return (
    <Stack direction="row" spacing={1} alignItems="center">
      {icon && <Box sx={{ color: couleur, display: "flex" }}>{icon}</Box>}
      <Typography variant="h6" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700 }}>
        {children}
      </Typography>
    </Stack>
  );
}

function Lieu({ nom, lieu, heure, couleur }) {
  const { t } = useT();
  return (
    <Box>
      <Typography sx={{ fontWeight: 700 }}>{nom}{heure ? ` · ${heure}` : ""}</Typography>
      <Stack direction="row" spacing={0.5} alignItems="flex-start" mt={0.3}>
        <PlaceIcon sx={{ fontSize: 18, color: couleur, mt: "2px" }} />
        <Typography variant="body2" color="text.secondary">{lieu}</Typography>
      </Stack>
      <Button size="small" href={lienCarte(lieu)} target="_blank" rel="noopener"
        sx={{ mt: 0.5, color: couleur, pl: 0 }}>
        {t("pub.directions")}
      </Button>
    </Box>
  );
}
