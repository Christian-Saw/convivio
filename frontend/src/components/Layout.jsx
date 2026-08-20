import { useState } from "react";
import { useNavigate, useOutlet, useLocation } from "react-router-dom";
import {
  AppBar, Toolbar, Typography, Container, Box, Avatar, IconButton,
  Menu, MenuItem, ListItemIcon, Divider, Tooltip,
} from "@mui/material";
import QrCode2Icon from "@mui/icons-material/QrCode2";
import LogoutIcon from "@mui/icons-material/Logout";
import DashboardIcon from "@mui/icons-material/GridView";
import ManageAccountsIcon from "@mui/icons-material/ManageAccounts";
import LightModeIcon from "@mui/icons-material/LightMode";
import DarkModeIcon from "@mui/icons-material/DarkMode";
import { AnimatePresence } from "framer-motion";
import { useAuth } from "../auth/AuthContext";
import { useColorMode } from "../theme/ColorMode";
import { useT } from "../i18n";
import LangSwitcher from "./LangSwitcher";
import PageTransition from "./PageTransition";
import AnimatedBackground from "./AnimatedBackground";

function initiales(compte) {
  const src = (compte?.nom || compte?.email || "?").trim();
  const parts = src.split(/[ @.]/).filter(Boolean);
  return ((parts[0]?.[0] || "") + (parts[1]?.[0] || "")).toUpperCase() || "?";
}

export default function Layout() {
  const { t } = useT();
  const { compte, deconnexion } = useAuth();
  const { mode, basculer } = useColorMode();
  const nav = useNavigate();
  const outlet = useOutlet();
  const location = useLocation();
  const [menu, setMenu] = useState(null);

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default", position: "relative" }}>
      <AnimatedBackground />
      <AppBar position="sticky" elevation={0} sx={{ position: "sticky", zIndex: 2 }}>
        <Toolbar sx={{ gap: 1 }}>
          <Box onClick={() => nav("/")}
            sx={{ display: "flex", alignItems: "center", gap: 1.2, cursor: "pointer" }}>
            <Box sx={{
              width: 34, height: 34, borderRadius: 2, bgcolor: "primary.main",
              color: "#fff", display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <QrCode2Icon fontSize="small" />
            </Box>
            <Box sx={{ lineHeight: 1 }}>
              <Typography sx={{ fontFamily: '"Playfair Display", serif', fontWeight: 700, fontSize: 18 }}>
                Convivio
              </Typography>
              <Typography variant="caption" color="text.secondary" sx={{ display: { xs: "none", sm: "block" } }}>
                {t("nav.tagline")}
              </Typography>
            </Box>
          </Box>

          <Box sx={{ flexGrow: 1 }} />

          <LangSwitcher />

          <Tooltip title={mode === "dark" ? t("nav.lightMode") : t("nav.darkMode")}>
            <IconButton onClick={basculer} size="small"
              aria-label={t("nav.toggleTheme")}>
              {mode === "dark" ? <LightModeIcon fontSize="small" /> : <DarkModeIcon fontSize="small" />}
            </IconButton>
          </Tooltip>

          <Tooltip title={t("nav.myAccount")}>
            <IconButton onClick={(e) => setMenu(e.currentTarget)} size="small">
              <Avatar sx={{ width: 34, height: 34, bgcolor: "secondary.main", fontSize: 14, fontWeight: 700 }}>
                {initiales(compte)}
              </Avatar>
            </IconButton>
          </Tooltip>
          <Menu anchorEl={menu} open={!!menu} onClose={() => setMenu(null)}
            anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
            transformOrigin={{ vertical: "top", horizontal: "right" }}
            slotProps={{ paper: { sx: { mt: 1, minWidth: 220, borderRadius: 2 } } }}>
            <Box sx={{ px: 2, py: 1 }}>
              <Typography variant="body2" fontWeight={700} noWrap>{compte?.nom || t("nav.organizer")}</Typography>
              <Typography variant="caption" color="text.secondary" noWrap>{compte?.email}</Typography>
            </Box>
            <Divider />
            <MenuItem onClick={() => { setMenu(null); nav("/"); }}>
              <ListItemIcon><DashboardIcon fontSize="small" /></ListItemIcon>
              {t("dash.myEvents")}
            </MenuItem>
            <MenuItem onClick={() => { setMenu(null); nav("/compte"); }}>
              <ListItemIcon><ManageAccountsIcon fontSize="small" /></ListItemIcon>
              {t("nav.myAccount")}
            </MenuItem>
            <MenuItem onClick={deconnexion}>
              <ListItemIcon><LogoutIcon fontSize="small" /></ListItemIcon>
              {t("nav.logout")}
            </MenuItem>
          </Menu>
        </Toolbar>
      </AppBar>

      <Container maxWidth="lg" sx={{ py: 4, perspective: 1200, position: "relative", zIndex: 1 }}>
        <AnimatePresence mode="wait">
          <PageTransition key={location.pathname}>{outlet}</PageTransition>
        </AnimatePresence>
      </Container>
    </Box>
  );
}
