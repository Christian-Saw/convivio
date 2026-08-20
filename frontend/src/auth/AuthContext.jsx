import { createContext, useContext, useState, useCallback } from "react";
import { api, setToken, getToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [compte, setCompte] = useState(() => {
    const raw = localStorage.getItem("compte");
    return raw ? JSON.parse(raw) : null;
  });
  const [pret] = useState(true);

  const _appliquer = useCallback((data) => {
    setToken(data.jeton);
    setCompte(data.compte);
    localStorage.setItem("compte", JSON.stringify(data.compte));
  }, []);

  const connexion = useCallback(async (email, mdp) => {
    _appliquer(await api.connexion({ email, mot_de_passe: mdp }));
  }, [_appliquer]);

  // `don` : jeton « À ton tour » quand le filleul arrive avec un cadeau.
  // Il n'est pas consommé ici — il se pose sur son premier événement.
  const inscription = useCallback(async (email, mdp, nom, don) => {
    _appliquer(await api.inscription({ email, mot_de_passe: mdp, nom, don }));
  }, [_appliquer]);

  const majCompte = useCallback((nouveau) => {
    setCompte(nouveau);
    localStorage.setItem("compte", JSON.stringify(nouveau));
  }, []);

  const deconnexion = useCallback(() => {
    setToken(null);
    setCompte(null);
    localStorage.removeItem("compte");
  }, []);

  const estConnecte = !!getToken() && !!compte;

  return (
    <AuthContext.Provider value={{ compte, estConnecte, pret, connexion, inscription, deconnexion, majCompte }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
