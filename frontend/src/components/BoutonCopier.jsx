import { useState, useRef, useEffect } from "react";
import { Button, IconButton, Tooltip } from "@mui/material";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import CheckIcon from "@mui/icons-material/Check";
import { motion, AnimatePresence } from "framer-motion";
import { useT } from "../i18n";

/**
 * Bouton « copier » avec confirmation animée (icône qui devient une coche verte).
 * props :
 *   valeur   : texte à copier
 *   label    : libellé (si absent → bouton icône seul)
 *   onCopie  : callback optionnel après copie
 */
export default function BoutonCopier({ valeur, label, onCopie, size = "small", ...rest }) {
  const { t } = useT();
  const [copie, setCopie] = useState(false);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  const copier = async () => {
    try {
      await navigator.clipboard.writeText(valeur);
      setCopie(true);
      onCopie?.();
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopie(false), 1600);
    } catch { /* presse-papiers indisponible */ }
  };

  const Icone = (
    <AnimatePresence mode="wait" initial={false}>
      <motion.span key={copie ? "ok" : "copy"}
        initial={{ scale: 0.5, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        exit={{ scale: 0.5, opacity: 0 }}
        transition={{ type: "spring", stiffness: 500, damping: 18 }}
        style={{ display: "inline-flex" }}>
        {copie ? <CheckIcon fontSize="small" color="success" /> : <ContentCopyIcon fontSize="small" />}
      </motion.span>
    </AnimatePresence>
  );

  if (!label) {
    return (
      <Tooltip title={copie ? t("cp.copied") : t("cp.copy")}>
        <IconButton onClick={copier} size={size} aria-label={t("cp.copy")} {...rest}>
          {Icone}
        </IconButton>
      </Tooltip>
    );
  }

  return (
    <Button onClick={copier} size={size} startIcon={Icone}
      color={copie ? "success" : "primary"} {...rest}>
      {copie ? t("cp.copied") : label}
    </Button>
  );
}
