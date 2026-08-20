import { createContext, useContext, useState, useCallback } from "react";
import { Snackbar, Alert } from "@mui/material";

// Système de retours visuels (toasts). Usage : const toast = useToast(); toast("Enregistré");
const ToastCtx = createContext(() => {});

export function ToastProvider({ children }) {
  const [etat, setEtat] = useState({ open: false, msg: "", sev: "success" });
  const toast = useCallback((msg, sev = "success") => setEtat({ open: true, msg, sev }), []);
  const fermer = () => setEtat((s) => ({ ...s, open: false }));

  return (
    <ToastCtx.Provider value={toast}>
      {children}
      <Snackbar
        open={etat.open}
        autoHideDuration={3500}
        onClose={fermer}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        <Alert severity={etat.sev} variant="filled" onClose={fermer}
          sx={{ borderRadius: 2, boxShadow: "0 8px 24px rgba(0,0,0,0.18)" }}>
          {etat.msg}
        </Alert>
      </Snackbar>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);
