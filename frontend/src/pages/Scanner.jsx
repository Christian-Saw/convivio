import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Box, AppBar, Toolbar, Typography, Button, Paper, Chip, Stack, Alert,
  TextField, LinearProgress,
} from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import SyncIcon from "@mui/icons-material/Sync";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import CancelIcon from "@mui/icons-material/Cancel";
import ReportProblemIcon from "@mui/icons-material/ReportProblem";
import { motion, AnimatePresence } from "framer-motion";
import { api, verifierQr, confirmerArrivee } from "../api/client";
import { useT } from "../i18n";
import { track } from "../analytics";

// Wrapper « organisateur » : scanner accessible depuis le compte connecté.
export default function Scanner() {
  const { id } = useParams();
  const nav = useNavigate();
  return (
    <ScanneurUI
      id={id}
      onRetour={() => nav(`/evenements/${id}`)}
      fnCodes={() => api.listerInvites(id)}
      fnVerifier={(qr) => verifierQr(id, qr)}
      fnConfirmer={(code, heure, presents, qr) => confirmerArrivee(id, code, heure, presents, qr)}
    />
  );
}

function IconeResultat({ couleur }) {
  const props = { sx: { fontSize: 64, color: "#fff" } };
  if (couleur === "success.main") return <CheckCircleIcon {...props} />;
  if (couleur === "warning.main") return <ReportProblemIcon {...props} />;
  return <CancelIcon {...props} />;
}

// Cle localStorage par evenement
const kQueue = (id) => `scanner_queue_${id}`;
const kDone = (id) => `scanner_done_${id}`;

function lire(cle, def) {
  try { return JSON.parse(localStorage.getItem(cle)) || def; } catch { return def; }
}
function ecrire(cle, val) { localStorage.setItem(cle, JSON.stringify(val)); }

function codeDepuisQr(qr) {
  try {
    const p = JSON.parse(qr);
    if (p && p.d && p.d.c) return p.d.c;
  } catch { /* QR non JSON */ }
  return (qr || "").trim();
}

// Retour sensoriel : un bip (WebAudio) + vibration, pour pointer sans regarder l'écran.
let _audio = null;
function feedback(ok) {
  try {
    _audio = _audio || new (window.AudioContext || window.webkitAudioContext)();
    const o = _audio.createOscillator(), g = _audio.createGain();
    o.connect(g); g.connect(_audio.destination);
    o.frequency.value = ok ? 880 : 220;     // aigu = ok, grave = refus
    g.gain.value = 0.08;
    o.start();
    o.stop(_audio.currentTime + (ok ? 0.12 : 0.3));
  } catch { /* audio indisponible */ }
  try { navigator.vibrate?.(ok ? 80 : [60, 50, 60]); } catch { /* vibration indispo */ }
}

// Composant réutilisable : la logique de scan (caméra, hors-ligne, bip, table)
// est paramétrée par les fonctions d'accès aux données (compte ou jeton délégué).
export function ScanneurUI({ id, onRetour, fnCodes, fnVerifier, fnConfirmer }) {
  const { t, langue } = useT();
  const [pret, setPret] = useState(false);
  const [invMap, setInvMap] = useState(new Map()); // code -> { nb, nom }
  const [enAttente, setEnAttente] = useState(null); // {code, heure, nom, table, max, offline}
  const [resultat, setResultat] = useState(null); // {ok, couleur, titre, detail}
  const [enLigne, setEnLigne] = useState(navigator.onLine);
  const [aSync, setASync] = useState(lire(kQueue(id), []).length);
  const [compteur, setCompteur] = useState(0);
  const [total, setTotal] = useState(0);
  const [seq, setSeq] = useState(0); // re-declenche l'animation a chaque scan
  const [manuel, setManuel] = useState("");
  const scannerRef = useRef(null);
  const verrouRef = useRef(false);
  const enAttenteRef = useRef(false); // bloque le scan pendant la confirmation accompagnants
  // Réf stable vers les fonctions d'accès (évite de relancer la caméra à chaque rendu).
  const fnsRef = useRef({});
  fnsRef.current = { fnCodes, fnVerifier, fnConfirmer };

  // Charge la liste des codes pour le mode hors-ligne
  useEffect(() => {
    fnsRef.current.fnCodes()
      .then((invs) => {
        const m = new Map();
        invs.forEach((i) => m.set(i.code, {
          nb: i.rsvp_nb || 0,
          nom: `${i.prenom || ""} ${i.nom || ""}`.trim(),
        }));
        setInvMap(m);
        setTotal(invs.length);
        // Reprend le compteur d'arrivées déjà enregistrées localement.
        setCompteur(Object.keys(lire(kDone(id), {})).length);
      })
      .catch(() => {})
      .finally(() => setPret(true));
  }, [id]);

  // Empêche la mise en veille de l'écran pendant le pointage (Wake Lock).
  useEffect(() => {
    let verrou = null;
    const demander = async () => {
      try { verrou = await navigator.wakeLock?.request("screen"); } catch { /* non supporté */ }
    };
    demander();
    const onVis = () => { if (document.visibilityState === "visible") demander(); };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      try { verrou?.release(); } catch { /* ignore */ }
    };
  }, []);

  useEffect(() => {
    const on = () => setEnLigne(true), off = () => setEnLigne(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);

  // Enregistre l'arrivée pour de bon (en ligne ou hors-ligne), avec le nombre réel de présents.
  // `qr` est la chaîne d'origine : payload signé si la caméra a lu un QR,
  // code nu si l'agent l'a tapé. On la transmet au serveur, qui en DÉDUIT le
  // mode d'admission (SCAN-01). Un simple drapeau « scanné » aurait été une
  // déclaration ; ici, seul un payload correctement signé prouve le scan.
  const finaliser = useCallback(async ({ code, heure, presents, offline, nom, qr }) => {
    if (offline) {
      const done = lire(kDone(id), {});
      done[code] = heure; ecrire(kDone(id), done);
      // La file d'attente garde le QR : au retour du réseau, le serveur peut
      // encore vérifier la signature. Sans lui, une soirée entière pointée
      // hors-ligne serait consignée comme « saisie » alors qu'elle a bien été
      // scannée.
      const q = lire(kQueue(id), []); q.push({ code, heure, presents, qr }); ecrire(kQueue(id), q);
      setASync(q.length);
      setResultat({
        couleur: "success.main", titre: t("scan.authorizedOffline"),
        detail: nom || code, presents, async: true,
      });
    } else {
      await fnsRef.current.fnConfirmer(code, heure, presents, qr);
      setResultat({
        couleur: "success.main", titre: t("scan.entryAuthorized"),
        detail: nom || code, presents,
      });
    }
    setCompteur((c) => c + 1);
    feedback(true);
    track("pointage_arrivee", { mode: offline ? "hors_ligne" : "en_ligne" }); // N2 : usage jour J
  }, [id, t]);

  const traiter = useCallback(async (qr) => {
    if (verrouRef.current || enAttenteRef.current) return;
    verrouRef.current = true;
    setTimeout(() => { verrouRef.current = false; }, 1200); // anti-rebond
    setSeq((s) => s + 1);

    const code = codeDepuisQr(qr);
    const heure = new Date().toLocaleTimeString(langue || "fr", { hour: "2-digit", minute: "2-digit" });

    if (navigator.onLine) {
      try {
        const r = await fnsRef.current.fnVerifier(qr);
        const nom = r.invite ? `${r.invite.prenom} ${r.invite.nom}`.trim() : code;
        if (r.autorise) {
          const nb = r.accompagnants || 0;
          if (nb > 0) {
            // On demande à l'agent combien de personnes entrent réellement.
            enAttenteRef.current = true;
            setEnAttente({ code, heure, nom, table: r.table, max: nb + 1, offline: false, qr });
            feedback(true);
          } else {
            await finaliser({ code, heure, presents: 1, offline: false, nom, qr });
          }
        } else if (r.raison === "deja_scanne") {
          setResultat({ couleur: "warning.main", titre: t("scan.alreadyChecked"), detail: nom });
          feedback(false);
        } else {
          setResultat({ couleur: "error.main", titre: t("scan.refused"), detail: r.raison || t("scan.invalidQr") });
          feedback(false);
        }
        return;
      } catch {
        // bascule en mode hors-ligne si le reseau a coupe
      }
    }
    // --- Mode hors-ligne : verification par liste cachee + file d'attente ---
    const done = lire(kDone(id), {});
    const info = invMap.get(code);
    if (!info) {
      setResultat({ couleur: "error.main", titre: t("scan.unknownOffline"), detail: code });
      feedback(false);
      return;
    }
    if (done[code]) {
      setResultat({ couleur: "warning.main", titre: t("scan.alreadyCheckedOffline"), detail: info.nom || code });
      feedback(false);
      return;
    }
    if ((info.nb || 0) > 0) {
      enAttenteRef.current = true;
      setEnAttente({ code, heure, nom: info.nom, table: null, max: info.nb + 1, offline: true, qr });
      feedback(true);
    } else {
      await finaliser({ code, heure, presents: 1, offline: true, nom: info.nom, qr });
    }
  }, [id, invMap, finaliser, t, langue]);

  // L'agent choisit le nombre réel de personnes entrées sous ce QR.
  const choisirPresents = async (n) => {
    const e = enAttente;
    setEnAttente(null);
    enAttenteRef.current = false;
    if (!e) return;
    await finaliser({ code: e.code, heure: e.heure, presents: n, offline: e.offline, nom: e.nom, qr: e.qr });
  };

  // Demarre la camera
  useEffect(() => {
    if (!pret) return;
    let actif = true;
    // La caméra exige un contexte sécurisé (HTTPS), sauf sur localhost.
    const hote = window.location.hostname;
    const sesur = window.isSecureContext || hote === "localhost" || hote === "127.0.0.1";
    if (!sesur) {
      setResultat({ couleur: "error.main", titre: t("scan.httpsRequired"),
        detail: t("scan.httpsDetail") });
      return;
    }
    import("html5-qrcode").then(async ({ Html5Qrcode, Html5QrcodeSupportedFormats }) => {
      if (!actif) return;
      // On ne décode QUE les QR codes (pas les autres codes-barres) → bien plus rapide.
      const sc = new Html5Qrcode("lecteur-qr", {
        formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
        // Utilise le décodeur natif du navigateur (BarcodeDetector) s'il existe :
        // décodage quasi instantané sur Chrome/Android, sinon repli JS automatique.
        experimentalFeatures: { useBarCodeDetectorIfSupported: true },
      });
      scannerRef.current = sc;
      const cfg = {
        fps: 24,                       // plus d'images analysées par seconde
        // Zone de visée large (70 % du côté le plus court) : pas besoin de viser précisément.
        qrbox: (w, h) => { const m = Math.floor(Math.min(w, h) * 0.7); return { width: m, height: m }; },
        aspectRatio: 1.0,
        disableFlip: true,             // on n'essaie pas l'image miroir → 2× moins de calcul
        videoConstraints: {
          facingMode: "environment",
          width: { ideal: 1280 }, height: { ideal: 720 },
        },
      };
      try {
        // 1) caméra arrière de préférence
        await sc.start({ facingMode: "environment" }, cfg, (txt) => traiter(txt), () => {});
      } catch {
        // 2) repli : première caméra disponible (utile sur PC / webcam frontale)
        try {
          const cams = await Html5Qrcode.getCameras();
          if (!cams || !cams.length) throw new Error(t("scan.noCamera"));
          await sc.start(cams[cams.length - 1].id, cfg, (txt) => traiter(txt), () => {});
        } catch (e2) {
          setResultat({ couleur: "error.main", titre: t("scan.cameraUnavailable"),
            detail: String(e2.message || e2) });
        }
      }
    });
    return () => {
      actif = false;
      const sc = scannerRef.current;
      if (sc) sc.stop().then(() => sc.clear()).catch(() => {});
    };
  }, [pret, traiter]);

  const synchroniser = async () => {
    const q = lire(kQueue(id), []);
    const restants = [];
    for (const item of q) {
      try { await fnConfirmer(item.code, item.heure, item.presents || 1, item.qr); }
      catch { restants.push(item); }
    }
    ecrire(kQueue(id), restants);
    setASync(restants.length);
  };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "#111" }}>
      <AppBar position="static">
        <Toolbar>
          <Button color="inherit" startIcon={<ArrowBackIcon />} onClick={onRetour}>
            {t("scan.back")}
          </Button>
          <Typography sx={{ flexGrow: 1, ml: 1, fontWeight: 700 }}>{t("scan.title")}</Typography>
          <Chip size="small" label={enLigne ? t("scan.online") : t("scan.offline")}
            color={enLigne ? "success" : "warning"} />
        </Toolbar>
      </AppBar>

      <Box sx={{ p: 2, maxWidth: 480, mx: "auto" }}>
        <Box id="lecteur-qr" sx={{ width: "100%", borderRadius: 2, overflow: "hidden", bgcolor: "#000" }} />

        <AnimatePresence mode="wait">
          {resultat && (
            <motion.div
              key={seq}
              initial={{ opacity: 0, scale: 0.8, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ type: "spring", stiffness: 320, damping: 22 }}
            >
              <Paper sx={{ mt: 2, p: 3, textAlign: "center", bgcolor: resultat.couleur, color: "#fff" }}>
                <motion.div
                  initial={{ scale: 0, rotate: -20 }}
                  animate={{ scale: 1, rotate: 0 }}
                  transition={{ type: "spring", stiffness: 400, damping: 14, delay: 0.05 }}
                >
                  <IconeResultat couleur={resultat.couleur} />
                </motion.div>
                <Typography variant="h6" fontWeight={800} mt={1}>{resultat.titre}</Typography>
                <Typography>{resultat.detail}</Typography>
                {resultat.table && (
                  <Chip label={t("scan.table", { t: resultat.table })}
                    sx={{ mt: 1.2, bgcolor: "rgba(255,255,255,0.25)", color: "#fff", fontWeight: 700 }} />
                )}
                {resultat.presents > 1 && (
                  <Typography variant="body2" sx={{ mt: 0.5, opacity: 0.9 }}>
                    {t("scan.peopleIn", { n: resultat.presents })}
                  </Typography>
                )}
              </Paper>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Confirmation du nombre réel de personnes présentes sous ce QR */}
        <AnimatePresence>
          {enAttente && (
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.97 }}
              transition={{ type: "spring", stiffness: 320, damping: 24 }}
            >
              <Paper sx={{ mt: 2, p: 2.5, textAlign: "center", bgcolor: "#1e293b", color: "#fff",
                border: "2px solid", borderColor: "success.main", borderRadius: 3 }}>
                <Typography variant="h6" fontWeight={800}>{enAttente.nom}</Typography>
                {enAttente.table && (
                  <Chip label={t("scan.table", { t: enAttente.table })} size="small"
                    sx={{ mt: 0.5, bgcolor: "rgba(255,255,255,0.18)", color: "#fff", fontWeight: 700 }} />
                )}
                <Typography variant="body2" sx={{ mt: 1.2, opacity: 0.9 }}>
                  {t("scan.announced", { n: enAttente.max - 1 })}
                </Typography>
                <Stack direction="row" spacing={1} justifyContent="center" flexWrap="wrap" useFlexGap mt={1.5}>
                  {Array.from({ length: enAttente.max }, (_, i) => i + 1).map((n) => (
                    <Button key={n} variant={n === enAttente.max ? "contained" : "outlined"}
                      color="success" onClick={() => choisirPresents(n)}
                      sx={{ minWidth: 52, fontWeight: 800,
                        color: n === enAttente.max ? undefined : "#fff",
                        borderColor: "rgba(255,255,255,0.5)" }}>
                      {n}
                    </Button>
                  ))}
                </Stack>
                <Typography variant="caption" sx={{ display: "block", mt: 1, opacity: 0.6 }}>
                  {t("scan.totalHint")}
                </Typography>
              </Paper>
            </motion.div>
          )}
        </AnimatePresence>

        <Box mt={2}>
          <Stack direction="row" justifyContent="space-between" alignItems="center">
            <Typography variant="body2" sx={{ color: "#fff" }}>
              {t("scan.arrivals")} : <b>{compteur}</b>{total ? ` / ${total}` : ""}
            </Typography>
            {aSync > 0 && (
              <Button variant="contained" color="warning" startIcon={<SyncIcon />} size="small"
                onClick={synchroniser} disabled={!enLigne}>
                {t("scan.sync", { n: aSync })}
              </Button>
            )}
          </Stack>
          {total > 0 && (
            <LinearProgress variant="determinate"
              value={Math.min(100, Math.round((compteur / total) * 100))}
              sx={{ mt: 1, height: 8, borderRadius: 4 }} color="success" />
          )}
        </Box>

        {/* Saisie manuelle : repli si le QR est illisible */}
        <Stack direction="row" spacing={1} mt={2}>
          <TextField size="small" fullWidth placeholder={t("scan.manualPlaceholder")}
            value={manuel} onChange={(e) => setManuel(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && manuel.trim()) { traiter(manuel.trim()); setManuel(""); } }}
            sx={{ bgcolor: "#1c1c1c", borderRadius: 1, input: { color: "#fff" },
              "& .MuiOutlinedInput-notchedOutline": { borderColor: "#444" } }} />
          <Button variant="outlined" sx={{ color: "#fff", borderColor: "#555" }}
            disabled={!manuel.trim()}
            onClick={() => { traiter(manuel.trim()); setManuel(""); }}>
            {t("scan.validate")}
          </Button>
        </Stack>

        {!enLigne && (
          <Alert severity="info" sx={{ mt: 2 }}>
            {t("scan.offlineInfo")}
          </Alert>
        )}
      </Box>
    </Box>
  );
}
