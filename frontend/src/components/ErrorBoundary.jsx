import { Component } from "react";
import { Box, Typography, Button } from "@mui/material";

// Empêche qu'une erreur React n'affiche une page blanche : on montre
// un message propre + un bouton pour recharger.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { erreur: null };
  }

  static getDerivedStateFromError(erreur) {
    return { erreur };
  }

  componentDidCatch(erreur, info) {
    // eslint-disable-next-line no-console
    console.error("Erreur interface :", erreur, info);
  }

  render() {
    if (this.state.erreur) {
      return (
        <Box sx={{ minHeight: "100vh", display: "flex", flexDirection: "column",
          alignItems: "center", justifyContent: "center", textAlign: "center", p: 3, gap: 1 }}>
          <Typography variant="h5">Une erreur est survenue</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 420 }}>
            Désolé, quelque chose s'est mal passé. Vous pouvez recharger la page.
          </Typography>
          <Button variant="contained" sx={{ mt: 1 }} onClick={() => window.location.reload()}>
            Recharger
          </Button>
        </Box>
      );
    }
    return this.props.children;
  }
}
