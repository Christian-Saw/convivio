import { createTheme } from "@mui/material/styles";

// Palette inspirée du template SignatureCrafter : clair et épuré.
const INK = "#0F172A";        // titres / encre (slate-900)
const INK2 = "#1E293B";       // primaire (slate-800)
const SLATE = "#475569";      // texte secondaire (slate-600, meilleur contraste sur blanc)
const LINE = "#E2E8F0";       // bordures
const BG = "#F6F8FB";         // fond de page
const BLUE = "#2563EB";       // accent

const SERIF = '"Playfair Display", Georgia, serif';
const SANS = '"Inter", "Segoe UI", Roboto, sans-serif';

// Jetons par mode (clair / sombre).
const TOKENS = {
  light: {
    primary: { main: INK2, dark: INK, light: "#475569", contrastText: "#fff" },
    bgDefault: BG, bgPaper: "#FFFFFF",
    textPrimary: INK, textSecondary: SLATE, line: LINE,
    appBar: "rgba(255,255,255,0.85)", appBarText: INK,
    cardShadow: "0 10px 30px rgba(15,23,42,0.05)",
  },
  dark: {
    primary: { main: "#E2E8F0", dark: "#CBD5E1", light: "#F1F5F9", contrastText: "#0F172A" },
    bgDefault: "#0B1220", bgPaper: "#131A2A",
    textPrimary: "#E8EDF5", textSecondary: "#94A3B8", line: "#243049",
    appBar: "rgba(11,18,32,0.85)", appBarText: "#E8EDF5",
    cardShadow: "0 10px 30px rgba(0,0,0,0.35)",
  },
};

export function makeTheme(mode = "light", dir = "ltr") {
  const t = TOKENS[mode] || TOKENS.light;
  return createTheme({
    direction: dir,
    palette: {
      mode,
      primary: t.primary,
      secondary: { main: BLUE, dark: "#1D4ED8", light: "#60A5FA", contrastText: "#fff" },
      background: { default: t.bgDefault, paper: t.bgPaper },
      text: { primary: t.textPrimary, secondary: t.textSecondary },
      success: { main: "#16A34A" },
      warning: { main: "#D97706" },
      error: { main: "#DC2626" },
      divider: t.line,
    },
    shape: { borderRadius: 14 },
    typography: {
      fontFamily: SANS,
      h1: { fontFamily: SERIF, fontWeight: 600 },
      h2: { fontFamily: SERIF, fontWeight: 600 },
      h3: { fontFamily: SERIF, fontWeight: 600 },
      h4: { fontFamily: SERIF, fontWeight: 600, letterSpacing: "0.2px" },
      h5: { fontFamily: SERIF, fontWeight: 600 },
      h6: { fontFamily: SANS, fontWeight: 700 },
      button: { textTransform: "none", fontWeight: 600, letterSpacing: "0.2px" },
      subtitle2: { fontWeight: 600 },
    },
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          html: { WebkitFontSmoothing: "antialiased", scrollBehavior: "smooth" },
          body: { textRendering: "optimizeLegibility" },
          "::selection": { background: "rgba(37,99,235,0.18)" },
          "*:focus-visible": {
            outline: `2px solid ${BLUE}`,
            outlineOffset: "2px",
            borderRadius: "6px",
          },
          "@media (prefers-reduced-motion: reduce)": {
            "*, *::before, *::after": {
              animationDuration: "0.001ms !important",
              animationIterationCount: "1 !important",
              transitionDuration: "0.001ms !important",
              scrollBehavior: "auto !important",
            },
          },
        },
      },
      MuiLink: {
        styleOverrides: {
          root: { color: BLUE, textDecorationColor: "rgba(37,99,235,0.4)", fontWeight: 600 },
        },
      },
      MuiButton: {
        defaultProps: { disableElevation: true },
        styleOverrides: {
          root: { borderRadius: 12, paddingInline: 18, paddingBlock: 9 },
          containedPrimary: {
            boxShadow: "0 6px 18px rgba(15,23,42,0.18)",
            "&:hover": { boxShadow: "0 8px 22px rgba(15,23,42,0.24)" },
          },
        },
      },
      MuiPaper: {
        styleOverrides: {
          rounded: { borderRadius: 18 },
          outlined: { borderColor: t.line },
        },
      },
      MuiCard: {
        styleOverrides: {
          root: { borderRadius: 18, border: `1px solid ${t.line}`, boxShadow: t.cardShadow },
        },
      },
      MuiAppBar: {
        styleOverrides: {
          root: {
            backgroundColor: t.appBar,
            backdropFilter: "blur(10px)",
            color: t.appBarText,
            borderBottom: `1px solid ${t.line}`,
          },
        },
        defaultProps: { elevation: 0, color: "default" },
      },
      MuiChip: { styleOverrides: { root: { borderRadius: 9, fontWeight: 600 } } },
      MuiTab: { styleOverrides: { root: { textTransform: "none", fontWeight: 600, fontSize: 15 } } },
      MuiTextField: { defaultProps: { variant: "outlined" } },
      MuiOutlinedInput: {
        styleOverrides: {
          root: {
            borderRadius: 12,
            "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderColor: BLUE },
          },
        },
      },
      MuiTooltip: { styleOverrides: { tooltip: { backgroundColor: INK, fontSize: 12 } } },
    },
  });
}

// Thème par défaut (clair) — compatibilité avec les imports existants.
const theme = makeTheme("light");
export default theme;
