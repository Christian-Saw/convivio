import { useEffect, useRef, useState, useCallback } from "react";
import { useParams } from "react-router-dom";
import {
  Box, Typography, Button, Alert, ImageList, ImageListItem, Stack, Paper, Chip, Skeleton,
} from "@mui/material";
import PhotoCameraIcon from "@mui/icons-material/PhotoCamera";
import FavoriteIcon from "@mui/icons-material/Favorite";
import FavoriteBorderIcon from "@mui/icons-material/FavoriteBorder";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import { motion, AnimatePresence, useReducedMotion } from "framer-motion";
import { galerieListe, galerieUpload, galerieImageUrl, galerieInteractions,
  galerieLike, galeriePouls, empreinteVisiteur, galerieSignaler } from "../api/client";
import Lightbox from "../components/Lightbox";
import CommentairesDialog from "../components/CommentairesDialog";
import { useT } from "../i18n";
import { track } from "../analytics";
import LangSwitcher from "../components/LangSwitcher";

export default function Galerie() {
  const { t } = useT();
  const { id } = useParams();
  const reduce = useReducedMotion();        // respect de prefers-reduced-motion
  const inputRef = useRef(null);
  const tapRef = useRef({ nom: null, timer: null }); // détection simple/double tap
  const [photos, setPhotos] = useState([]);
  const [charge, setCharge] = useState(false);
  const [pret, setPret] = useState(false);   // première charge terminée (squelettes avant)
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [actif, setActif] = useState(-1);    // index ouvert dans la visionneuse
  const [active, setActive] = useState(true); // N5 : interrupteur organisateur
  const [inter, setInter] = useState(null);  // P3 : compteurs + mes likes (null si flag éteint)
  const [commentairesDe, setCommentairesDe] = useState(null);
  const [burst, setBurst] = useState(null);  // { nom, key } — le cœur d'Instagram

  const rafraichir = useCallback(async () => {
    try {
      const r = await galerieListe(id);
      setPhotos(r.photos || []);
      setActive(r.galerie_active !== false);
      const i = await galerieInteractions(id, empreinteVisiteur(id));
      setInter("mes_likes" in i ? i : null); // clé absente = fonction inactive
    } catch { /* silencieux */ }
    finally { setPret(true); }
  }, [id]);

  // Mise à jour optimiste : le cœur réagit tout de suite, le serveur confirme ensuite.
  const majLikeLocal = (nom, liked) => setInter((prev) => {
    if (!prev) return prev;
    const compteurs = { ...prev.compteurs };
    const c = { ...(compteurs[nom] || { likes: 0, commentaires: 0 }) };
    c.likes = Math.max(0, (c.likes || 0) + (liked ? 1 : -1));
    compteurs[nom] = c;
    const mes = liked
      ? [...(prev.mes_likes || []), nom]
      : (prev.mes_likes || []).filter((x) => x !== nom);
    return { ...prev, compteurs, mes_likes: mes };
  });

  const basculerLike = async (nom) => {
    const dejaAime = inter?.mes_likes?.includes(nom);
    majLikeLocal(nom, !dejaAime);            // optimiste
    try {
      await galerieLike(id, nom, empreinteVisiteur(id));
      track("photo_like");
    } catch { majLikeLocal(nom, dejaAime); } // revert en cas d'échec
  };

  const coeurBurst = (nom) => setBurst({ nom, key: Date.now() });

  // Double-tap = like + cœur (jamais un unlike, comme Instagram). Simple tap = visionneuse.
  const onTapPhoto = (i, nom) => {
    const st = tapRef.current;
    if (st.nom === nom && st.timer) {
      clearTimeout(st.timer);
      tapRef.current = { nom: null, timer: null };
      if (inter) {                              // like seulement si la fonction est active
        if (!inter.mes_likes?.includes(nom)) basculerLike(nom);
        coeurBurst(nom);
      }
    } else {
      if (st.timer) clearTimeout(st.timer);
      const timer = setTimeout(() => {
        tapRef.current = { nom: null, timer: null };
        setActif(i);
      }, 260);
      tapRef.current = { nom, timer };
    }
  };

  // Quasi-live : battement léger toutes les 3 s, recharge seulement si changement.
  useEffect(() => {
    rafraichir();
    let sig = null, tick = 0;
    const iv = setInterval(async () => {
      try {
        const p = await galeriePouls(id);
        if (p.actif) {
          const s = `${p.n}:${p.i}`;
          if (sig !== null && s !== sig) rafraichir();
          sig = s;
        } else if (++tick % 5 === 0) {
          rafraichir();
        }
      } catch { /* silencieux */ }
    }, 3000);
    return () => clearInterval(iv);
  }, [id, rafraichir]);

  const onFichiers = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    if (!files.length) return;
    setCharge(true); setErr(""); setMsg("");
    let ok = 0;
    for (const f of files) {
      try { await galerieUpload(id, f); ok++; } catch (x) { setErr(x.message); }
    }
    setCharge(false);
    if (ok) {
      track("photo_deposee", { n: ok });
      setMsg(t("gal.added", { n: ok }));
      rafraichir();
    }
  };

  const entree = reduce
    ? {}
    : { initial: { opacity: 0, scale: 0.94 }, animate: { opacity: 1, scale: 1 } };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default" }}>
      <Box sx={{ position: "sticky", top: 0, zIndex: 2, bgcolor: "rgba(255,255,255,0.9)",
        backdropFilter: "blur(8px)", borderBottom: "1px solid", borderColor: "divider",
        p: 2, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1 }}>
        <Box>
          <Typography variant="h6">{t("gal.title")}</Typography>
          {photos.length > 0 && (
            <Typography variant="caption" color="text.secondary">
              {t("gal.count", { n: photos.length })}
            </Typography>
          )}
        </Box>
        <Stack direction="row" spacing={1} alignItems="center">
          <LangSwitcher />
          {active && (
            <Button variant="contained" startIcon={<PhotoCameraIcon />}
              onClick={() => inputRef.current?.click()} disabled={charge}>
              {charge ? t("gal.uploading") : t("gal.add")}
            </Button>
          )}
        </Stack>
        <input ref={inputRef} type="file" accept="image/*" capture="environment" multiple hidden onChange={onFichiers} />
      </Box>

      <Box sx={{ p: 2 }}>
        {!active && <Alert severity="info" sx={{ mb: 2 }}>{t("gal.disabled")}</Alert>}
        {active && (
          <Typography variant="caption" color="text.secondary" component="p" sx={{ mb: 2 }}>
            {t("gal.consent")}
          </Typography>
        )}
        {msg && <Alert severity="success" sx={{ mb: 2 }}>{msg}</Alert>}
        {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}

        {!active ? null : !pret ? (
          /* Squelettes shimmer pendant la première charge */
          <ImageList variant="masonry" cols={3} gap={8}>
            {[220, 160, 200, 180, 240, 150, 190, 210, 170].map((h, k) => (
              <ImageListItem key={k}>
                <Skeleton variant="rounded" width="100%" height={h} sx={{ borderRadius: 2 }} />
              </ImageListItem>
            ))}
          </ImageList>
        ) : photos.length === 0 ? (
          <Box sx={{ textAlign: "center", py: 8, color: "text.secondary" }}>
            <PhotoCameraIcon sx={{ fontSize: 48, opacity: 0.4 }} />
            <Typography mt={1}>{t("gal.empty")}</Typography>
          </Box>
        ) : (
          <ImageList variant="masonry" cols={3} gap={8}>
            {photos.map((p, i) => {
              const c = inter?.compteurs?.[p] || {};
              const aime = inter?.mes_likes?.includes(p);
              return (
                <ImageListItem key={p} sx={{ position: "relative" }}>
                  <motion.div
                    {...entree}
                    transition={{ duration: 0.4, ease: "easeOut", delay: Math.min(i * 0.03, 0.5) }}
                    whileHover={reduce ? undefined : { scale: 1.015 }}
                    onClick={() => onTapPhoto(i, p)}
                    style={{ position: "relative", cursor: "pointer",
                      borderRadius: 8, overflow: "hidden" }}>
                    <img src={galerieImageUrl(id, p)} alt="" loading="lazy"
                      style={{ display: "block", width: "100%" }} />

                    {/* Cœur d'Instagram sur double-tap */}
                    <AnimatePresence>
                      {burst?.nom === p && (
                        <motion.div key={burst.key}
                          initial={{ opacity: 0, scale: 0.3 }}
                          animate={reduce
                            ? { opacity: [0, 1, 0] }
                            : { opacity: [0, 1, 1, 0], scale: [0.3, 1.25, 1.1, 1.5] }}
                          transition={{ duration: 0.8, times: [0, 0.2, 0.5, 1] }}
                          onAnimationComplete={() => setBurst(null)}
                          style={{ position: "absolute", inset: 0, display: "flex",
                            alignItems: "center", justifyContent: "center", pointerEvents: "none" }}>
                          <FavoriteIcon sx={{ fontSize: 88, color: "#fff",
                            filter: "drop-shadow(0 2px 12px rgba(0,0,0,0.45))" }} />
                        </motion.div>
                      )}
                    </AnimatePresence>

                    {inter && (
                      <Stack direction="row" spacing={0.5}
                        sx={{ position: "absolute", bottom: 6, left: 6 }}>
                        <motion.div whileTap={{ scale: 0.82 }}>
                          <Chip size="small"
                            onClick={(e) => { e.stopPropagation(); basculerLike(p); }}
                            icon={aime
                              ? <FavoriteIcon sx={{ fontSize: 14, color: "#e0245e !important" }} />
                              : <FavoriteBorderIcon sx={{ fontSize: 14, color: "#fff !important" }} />}
                            label={c.likes || 0} aria-label={t("gal.like")}
                            sx={{ bgcolor: "rgba(0,0,0,0.55)", color: "#fff", fontWeight: 700 }} />
                        </motion.div>
                        <motion.div whileTap={{ scale: 0.82 }}>
                          <Chip size="small"
                            onClick={(e) => { e.stopPropagation(); setCommentairesDe(p); }}
                            icon={<ChatBubbleOutlineIcon sx={{ fontSize: 14, color: "#fff !important" }} />}
                            label={c.commentaires || 0} aria-label={t("gal.comments")}
                            sx={{ bgcolor: "rgba(0,0,0,0.55)", color: "#fff", fontWeight: 700 }} />
                        </motion.div>
                      </Stack>
                    )}
                  </motion.div>
                </ImageListItem>
              );
            })}
          </ImageList>
        )}
      </Box>

      {/* Boucle virale : chaque invité qui vit la galerie peut devenir organisateur. */}
      <Paper elevation={0} sx={{ mt: 4, p: 3, textAlign: "center",
        bgcolor: "action.hover", borderRadius: 3 }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1.5 }}>
          {t("gal.viralHook")}
        </Typography>
        <Button variant="contained" href="/?ref=galerie"
          onClick={() => track("viral_cta_clic", { source: "galerie" })}>
          {t("pub.viralCta")}
        </Button>
      </Paper>

      {/* `onSignaler` n'est fourni QUE sur la page invité. L'organisateur, lui,
          a le bouton « supprimer » : il n'a pas à se signaler à lui-même.
          On ne rafraîchit PAS la galerie après un signalement — une photo qui
          disparaîtrait sous les yeux de celui qui vient de la signaler lui
          confirmerait son effet, et l'auteur assis à côté le verrait aussi. */}
      <Lightbox photos={photos} index={actif} setIndex={setActif}
        srcFor={(nom) => galerieImageUrl(id, nom)}
        onSignaler={(nom) => galerieSignaler(id, nom, empreinteVisiteur(id))} />
      <CommentairesDialog id={id} photo={commentairesDe}
        onClose={() => { setCommentairesDe(null); rafraichir(); }} />
    </Box>
  );
}
