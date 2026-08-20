import { useState } from "react";
import { IconButton, Menu, MenuItem, Tooltip, ListItemText, Box } from "@mui/material";
import TranslateIcon from "@mui/icons-material/Translate";
import { useT, LANGUES } from "../i18n";

// Sélecteur de langue compact (icône + menu). Réutilisable partout.
export default function LangSwitcher({ couleur }) {
  const { langue, setLangue, t } = useT();
  const [anchor, setAnchor] = useState(null);
  return (
    <Box>
      <Tooltip title={t("nav.language")}>
        <IconButton size="small" onClick={(e) => setAnchor(e.currentTarget)}
          aria-label={t("nav.language")} sx={{ color: couleur || "inherit" }}>
          <TranslateIcon fontSize="small" />
        </IconButton>
      </Tooltip>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        {LANGUES.map((l) => (
          <MenuItem key={l.code} selected={l.code === langue}
            onClick={() => { setLangue(l.code); setAnchor(null); }}>
            <ListItemText primary={l.nom} />
          </MenuItem>
        ))}
      </Menu>
    </Box>
  );
}
