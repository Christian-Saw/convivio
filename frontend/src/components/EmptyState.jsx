import { Box, Typography, Button } from "@mui/material";

// État vide accueillant : icône + message + appel à l'action optionnel.
export default function EmptyState({ icon, title, description, actionLabel, onAction, startIcon }) {
  return (
    <Box sx={{
      textAlign: "center", py: 6, px: 3, borderRadius: 3,
      border: "1px dashed", borderColor: "divider", bgcolor: "background.paper",
    }}>
      {icon && (
        <Box sx={{
          width: 64, height: 64, mx: "auto", mb: 2, borderRadius: "50%",
          bgcolor: "rgba(37,99,235,0.08)", color: "secondary.main",
          display: "flex", alignItems: "center", justifyContent: "center",
          "& svg": { fontSize: 32 },
        }}>{icon}</Box>
      )}
      <Typography variant="h6" gutterBottom>{title}</Typography>
      {description && (
        <Typography variant="body2" color="text.secondary"
          sx={{ maxWidth: 440, mx: "auto", mb: actionLabel ? 2.5 : 0 }}>
          {description}
        </Typography>
      )}
      {actionLabel && (
        <Button variant="contained" startIcon={startIcon} onClick={onAction}>
          {actionLabel}
        </Button>
      )}
    </Box>
  );
}
