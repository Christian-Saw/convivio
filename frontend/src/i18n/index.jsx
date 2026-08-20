// Internationalisation — module maison, sans dépendance externe.
//
// Principe : un dictionnaire par langue (clé -> texte), un contexte React qui
// expose `t(clé, variables)`, la langue courante, le sens d'écriture (dir) et
// `setLangue`. La langue est persistée (localStorage) et détectée d'après le
// navigateur au premier passage. Fallback automatique vers le français puis la clé.
//
// Ajouter une langue = 1 entrée dans LANGUES + 1 fichier dans ./locales.
// Ajouter une chaîne = 1 clé dans chaque fichier de ./locales.

import { createContext, useContext, useState, useEffect, useMemo, useCallback } from "react";
import dayjs from "dayjs";
import "dayjs/locale/fr";
import "dayjs/locale/en";
import "dayjs/locale/es";
import "dayjs/locale/pt";
import "dayjs/locale/ar";
import "dayjs/locale/zh-cn";
import { fr } from "./locales/fr";
import { en } from "./locales/en";
import { es } from "./locales/es";
import { pt } from "./locales/pt";
import { ar } from "./locales/ar";
import { zh } from "./locales/zh";

export const LANGUES = [
  { code: "fr", nom: "Français", dir: "ltr" },
  { code: "en", nom: "English", dir: "ltr" },
  { code: "es", nom: "Español", dir: "ltr" },
  { code: "pt", nom: "Português", dir: "ltr" },
  { code: "ar", nom: "العربية", dir: "rtl" },
  { code: "zh", nom: "中文", dir: "ltr" },
];

const DICTS = { fr, en, es, pt, ar, zh };

export function dirDe(code) {
  return (LANGUES.find((l) => l.code === code) || {}).dir || "ltr";
}

function detecter() {
  try {
    const sauv = localStorage.getItem("langue");
    if (sauv && DICTS[sauv]) return sauv;
    const nav = (navigator.language || "fr").slice(0, 2).toLowerCase();
    return DICTS[nav] ? nav : "fr";
  } catch {
    return "fr";
  }
}

const I18nCtx = createContext(null);

export function I18nProvider({ children }) {
  const [langue, setLangueState] = useState(detecter);
  const dir = dirDe(langue);

  useEffect(() => {
    // Niveau HTML : pilote la direction du texte (RTL pour l'arabe) et la langue.
    document.documentElement.lang = langue;
    document.documentElement.dir = dir;
    // Dates : aligne dayjs sur la langue (le chinois simplifié = "zh-cn").
    dayjs.locale(langue === "zh" ? "zh-cn" : langue);
  }, [langue, dir]);

  const setLangue = useCallback((code) => {
    if (!DICTS[code]) return;
    try { localStorage.setItem("langue", code); } catch { /* ignore */ }
    setLangueState(code);
  }, []);

  const t = useCallback((cle, vars) => {
    const d = DICTS[langue] || DICTS.fr;
    let s = (d && d[cle] != null) ? d[cle] : (DICTS.fr[cle] != null ? DICTS.fr[cle] : cle);
    if (vars) for (const k in vars) s = s.split(`{${k}}`).join(String(vars[k]));
    return s;
  }, [langue]);

  const value = useMemo(() => ({ langue, setLangue, t, dir }), [langue, setLangue, t, dir]);
  return <I18nCtx.Provider value={value}>{children}</I18nCtx.Provider>;
}

export function useT() {
  const ctx = useContext(I18nCtx);
  if (!ctx) {
    // Repli sûr si un composant est monté hors du provider (ne casse jamais le rendu).
    return { langue: "fr", dir: "ltr", setLangue: () => {}, t: (c) => (fr[c] ?? c) };
  }
  return ctx;
}
