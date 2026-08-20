import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { LocalizationProvider } from "@mui/x-date-pickers/LocalizationProvider";
import { AdapterDayjs } from "@mui/x-date-pickers/AdapterDayjs";
import dayjs from "dayjs";
import "dayjs/locale/fr";
import ColorModeProvider from "./theme/ColorMode";

dayjs.locale("fr");

// Analytics Umami (respectueux de la vie privée) — chargé seulement si configuré au build.
const _umamiSrc = import.meta.env.VITE_UMAMI_SRC;
const _umamiId = import.meta.env.VITE_UMAMI_WEBSITE_ID;
if (_umamiSrc && _umamiId) {
  const s = document.createElement("script");
  s.defer = true;
  s.src = _umamiSrc;
  s.setAttribute("data-website-id", _umamiId);
  document.head.appendChild(s);
}
import { AuthProvider } from "./auth/AuthContext";
import { ToastProvider } from "./components/Toast";
import ErrorBoundary from "./components/ErrorBoundary";
import { I18nProvider } from "./i18n";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <I18nProvider>
      <ColorModeProvider>
        <ErrorBoundary>
          <LocalizationProvider dateAdapter={AdapterDayjs} adapterLocale="fr">
            <BrowserRouter>
              <AuthProvider>
                <ToastProvider>
                  <App />
                </ToastProvider>
              </AuthProvider>
            </BrowserRouter>
          </LocalizationProvider>
        </ErrorBoundary>
      </ColorModeProvider>
    </I18nProvider>
  </React.StrictMode>
);
