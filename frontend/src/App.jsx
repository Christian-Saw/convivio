import { lazy, Suspense, useEffect } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { Box, CircularProgress } from "@mui/material";
import { useAuth } from "./auth/AuthContext";
import Layout from "./components/Layout";
import { importeurs, prechargerToutesLesRoutes, installerPrefetchAuSurvol } from "./routes/prefetch";

// Chargement à la demande (code-splitting). Les fonctions d'import vivent dans
// ./routes/prefetch.js (source unique), ce qui permet aussi de précharger les chunks.
const Login = lazy(importeurs.Login);
const Register = lazy(importeurs.Register);
const ForgotPassword = lazy(importeurs.ForgotPassword);
const ResetPassword = lazy(importeurs.ResetPassword);
const Dashboard = lazy(importeurs.Dashboard);
const EventCreate = lazy(importeurs.EventCreate);
const EventDetail = lazy(importeurs.EventDetail);
const Scanner = lazy(importeurs.Scanner);
const PaiementRetour = lazy(importeurs.PaiementRetour);
const Rsvp = lazy(importeurs.Rsvp);
const Galerie = lazy(importeurs.Galerie);
const EventPublic = lazy(importeurs.EventPublic);
const NotFound = lazy(importeurs.NotFound);
const Compte = lazy(importeurs.Compte);
const Confidentialite = lazy(importeurs.Confidentialite);
const Conditions = lazy(importeurs.Conditions);
const Landing = lazy(importeurs.Landing);
const ScannerAcces = lazy(importeurs.ScannerAcces);
const Livraison = lazy(importeurs.Livraison);
const ATonTour = lazy(importeurs.ATonTour);
const ClePorte = lazy(importeurs.ClePorte);


function Protected({ children }) {
  const { estConnecte } = useAuth();
  return estConnecte ? children : <Navigate to="/connexion" replace />;
}

// Racine : page d'accueil marketing pour les visiteurs, app pour les connectés.
function Racine() {
  const { estConnecte } = useAuth();
  return estConnecte ? <Layout /> : <Landing />;
}

function Chargement() {
  return (
    <Box sx={{ minHeight: "60vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <CircularProgress />
    </Box>
  );
}

export default function App() {
  // Navigation instantanée : warm-up de tous les chunks à l'inactivité,
  // + préchargement au survol des liens (filet de sécurité).
  useEffect(() => {
    prechargerToutesLesRoutes();
    return installerPrefetchAuSurvol();
  }, []);
  return (
    <Suspense fallback={<Chargement />}>
      <Routes>
        <Route path="/connexion" element={<Login />} />
        <Route path="/inscription" element={<Register />} />
        <Route path="/mot-de-passe-oublie" element={<ForgotPassword />} />
        <Route path="/reinitialiser" element={<ResetPassword />} />
        <Route path="/paiement/retour" element={<PaiementRetour />} />
        <Route path="/rsvp/:id/:code" element={<Rsvp />} />
        <Route path="/galerie/:id" element={<Galerie />} />
        <Route path="/e/:id" element={<EventPublic />} />
        <Route path="/e/:id/:code" element={<EventPublic />} />
        <Route path="/confidentialite" element={<Confidentialite />} />
        <Route path="/conditions" element={<Conditions />} />
        <Route path="/scan/:id" element={<ScannerAcces />} />
        {/* Le lien de livraison confié au photographe. */}
        <Route path="/livraison/:jeton" element={<Livraison />} />
        {/* « À ton tour » : le cadeau d'un couple à un proche. */}
        <Route path="/a-ton-tour/:jeton" element={<ATonTour />} />
        {/* Le trousseau : l'agent arrive ici en scannant le QR tendu. */}
        <Route path="/cle/:id" element={<ClePorte />} />
        <Route
          path="/evenements/:id/scanner"
          element={
            <Protected>
              <Scanner />
            </Protected>
          }
        />
        {/* Racine : landing pour les visiteurs, tableau de bord pour les connectés */}
        <Route path="/" element={<Racine />}>
          <Route index element={<Dashboard />} />
        </Route>
        <Route
          element={
            <Protected>
              <Layout />
            </Protected>
          }
        >
          <Route path="/evenements/nouveau" element={<EventCreate />} />
          <Route path="/evenements/:id" element={<EventDetail />} />
          <Route path="/compte" element={<Compte />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}
