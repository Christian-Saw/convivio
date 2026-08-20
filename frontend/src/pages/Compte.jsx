import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  Box, Paper, Typography, Button, Stack, Divider, TextField, Alert, Chip,
  Dialog, DialogTitle, DialogContent, DialogActions,
} from "@mui/material";
import DownloadIcon from "@mui/icons-material/Download";
import DeleteForeverIcon from "@mui/icons-material/DeleteForever";
import WorkspacePremiumIcon from "@mui/icons-material/WorkspacePremium";
import { useAuth } from "../auth/AuthContext";
import {
  exporterMesDonnees, supprimerMonCompte, changerEmail,
  voirCompte, souscrireAbonnement,
} from "../api/client";
import { useToast } from "../components/Toast";
import PageHeader from "../components/PageHeader";
import { useT } from "../i18n";

export default function Compte() {
  const { t } = useT();
  const { compte, deconnexion, majCompte } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const [mdp, setMdp] = useState("");
  const [saisie, setSaisie] = useState("");
  const [err, setErr] = useState("");
  const [charge, setCharge] = useState(false);
  // Changement d'adresse e-mail
  const [nouvelEmail, setNouvelEmail] = useState("");
  const [mdpEmail, setMdpEmail] = useState("");
  const [chargeEmail, setChargeEmail] = useState(false);

  const [abonne, setAbonne] = useState(!!compte?.abonnement_actif);
  const [abCharge, setAbCharge] = useState("");

  useEffect(() => {
    // Rafraîchit le statut d'abonnement (notamment au retour de Stripe).
    voirCompte().then((c) => setAbonne(!!c.abonnement_actif)).catch(() => {});
  }, []);

  const souscrire = async (periode) => {
    setAbCharge(periode);
    try {
      const r = await souscrireAbonnement(periode);
      if (r.url_paiement) window.location.href = r.url_paiement;
    } catch (e) { toast(e.message, "error"); setAbCharge(""); }
  };

  const changer = async () => {
    setChargeEmail(true);
    try {
      const c = await changerEmail(nouvelEmail.trim(), mdpEmail);
      majCompte(c);
      setNouvelEmail(""); setMdpEmail("");
      toast(t("cpt.emailUpdated"));
    } catch (e) { toast(e.message, "error"); } finally { setChargeEmail(false); }
  };

  const exporter = async () => {
    try { await exporterMesDonnees(); toast(t("cpt.exportDone")); }
    catch (e) { toast(e.message, "error"); }
  };

  const supprimer = async () => {
    setErr(""); setCharge(true);
    try {
      await supprimerMonCompte(mdp);
      deconnexion();
      nav("/connexion");
    } catch (e) { setErr(e.message); setCharge(false); }
  };

  return (
    <Box>
      <PageHeader title={t("cpt.title")} subtitle={t("cpt.subtitle")} />

      <Paper variant="outlined" sx={{ p: 3, mb: 2, maxWidth: 680 }}>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>{t("cpt.emailTitle")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("cpt.emailCurrent", { email: compte?.email })}
        </Typography>
        <Stack spacing={2} sx={{ maxWidth: 420 }}>
          <TextField size="small" type="email" label={t("cpt.newEmail")}
            value={nouvelEmail} onChange={(e) => setNouvelEmail(e.target.value)} />
          <TextField size="small" type="password" label={t("cpt.yourPassword")}
            value={mdpEmail} onChange={(e) => setMdpEmail(e.target.value)} />
          <Box>
            <Button variant="contained" onClick={changer}
              disabled={chargeEmail || !nouvelEmail.trim() || !mdpEmail}>
              {chargeEmail ? t("cpt.updating") : t("cpt.changeEmail")}
            </Button>
          </Box>
        </Stack>
      </Paper>

      <Paper variant="outlined" sx={{ p: 3, mb: 2, maxWidth: 680,
        borderColor: abonne ? "success.light" : "secondary.light" }}>
        <Stack direction="row" alignItems="center" spacing={1} mb={1}>
          <WorkspacePremiumIcon color={abonne ? "success" : "secondary"} />
          <Typography variant="subtitle1" fontWeight={700}>{t("cpt.subTitle2")}</Typography>
          {abonne && <Chip size="small" color="success" label={t("cpt.active")} />}
        </Stack>
        {abonne ? (
          <Typography variant="body2" color="text.secondary">
            {t("cpt.subActive")}
          </Typography>
        ) : (
          <>
            <Typography variant="body2" color="text.secondary" mb={2}>
              {t("cpt.subPitch")}
            </Typography>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
              <Button variant="contained" disabled={!!abCharge}
                onClick={() => souscrire("mois")}>
                {abCharge === "mois" ? t("cpt.redirecting") : t("cpt.perMonth")}
              </Button>
              <Button variant="outlined" disabled={!!abCharge}
                onClick={() => souscrire("an")}>
                {abCharge === "an" ? t("cpt.redirecting") : t("cpt.perYear")}
              </Button>
            </Stack>
          </>
        )}
      </Paper>

      <Paper variant="outlined" sx={{ p: 3, mb: 2, maxWidth: 680 }}>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>{t("cpt.dataTitle")}</Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("cpt.dataDesc")}
        </Typography>
        <Button variant="outlined" startIcon={<DownloadIcon />} onClick={exporter}>
          {t("cpt.exportBtn")}
        </Button>
      </Paper>

      <Paper variant="outlined" sx={{ p: 3, maxWidth: 680, borderColor: "error.light" }}>
        <Typography variant="subtitle1" fontWeight={700} color="error" gutterBottom>
          {t("cpt.dangerZone")}
        </Typography>
        <Typography variant="body2" color="text.secondary" mb={2}>
          {t("cpt.deleteDesc")}
        </Typography>
        <Button variant="outlined" color="error" startIcon={<DeleteForeverIcon />}
          onClick={() => { setConfirm(true); setErr(""); setMdp(""); setSaisie(""); }}>
          {t("cpt.deleteBtn")}
        </Button>
      </Paper>

      <Dialog open={confirm} onClose={() => !charge && setConfirm(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("cpt.deleteConfirmTitle")}</DialogTitle>
        <DialogContent>
          {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
          <Typography variant="body2" color="text.secondary" mb={2}>
            {t("cpt.deleteConfirmDesc", { word: t("cpt.deleteWord") })}
          </Typography>
          <Stack spacing={2}>
            <TextField type="password" label={t("cpt.password")} value={mdp}
              onChange={(e) => setMdp(e.target.value)} fullWidth />
            <TextField label={t("cpt.typeWord", { word: t("cpt.deleteWord") })} value={saisie}
              onChange={(e) => setSaisie(e.target.value)} fullWidth />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirm(false)} disabled={charge}>{t("cpt.cancel")}</Button>
          <Button color="error" variant="contained" onClick={supprimer}
            disabled={charge || !mdp || saisie !== t("cpt.deleteWord")}>
            {charge ? t("cpt.deleting") : t("cpt.deleteForever")}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
