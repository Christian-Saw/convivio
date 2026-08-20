import { Box, Typography } from "@mui/material";
import AnimatedNumber from "./AnimatedNumber";

// Petite carte de statistique avec compteur animé et icône.
export default function StatCard({ label, value, suffix = "", icon }) {
  return (
    <Box sx={{
      bgcolor: "background.paper", border: "1px solid", borderColor: "divider",
      borderRadius: 3, p: 2, display: "flex", alignItems: "center", gap: 1.5, height: "100%",
    }}>
      {icon && (
        <Box sx={{
          width: 44, height: 44, borderRadius: 2, flexShrink: 0,
          bgcolor: "rgba(37,99,235,0.10)", color: "secondary.dark",
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>{icon}</Box>
      )}
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="h5" color="primary.dark" lineHeight={1.1}>
          <AnimatedNumber value={value} suffix={suffix} />
        </Typography>
        <Typography variant="caption" color="text.secondary" noWrap>{label}</Typography>
      </Box>
    </Box>
  );
}
