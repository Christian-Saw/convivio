import { useNavigate } from "react-router-dom";
import { Box, Typography, Button, Stack } from "@mui/material";
import QrCode2Icon from "@mui/icons-material/QrCode2";
import HomeIcon from "@mui/icons-material/Home";
import { useT } from "../i18n";

export default function NotFound() {
  const { t } = useT();
  const nav = useNavigate();
  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center",
      bgcolor: "#F6F8FB", p: 3, textAlign: "center" }}>
      <Box>
        <Box sx={{ width: 56, height: 56, borderRadius: 2, bgcolor: "primary.main",
          color: "#fff", display: "grid", placeItems: "center", mx: "auto", mb: 2 }}>
          <QrCode2Icon />
        </Box>
        <Typography variant="h2" sx={{ fontFamily: "'Playfair Display', serif", fontWeight: 700 }}>
          404
        </Typography>
        <Typography variant="h6" gutterBottom>{t("nf.title")}</Typography>
        <Typography color="text.secondary" sx={{ maxWidth: 420, mx: "auto", mb: 3 }}>
          {t("nf.desc")}
        </Typography>
        <Stack direction="row" spacing={1.5} justifyContent="center">
          <Button variant="contained" startIcon={<HomeIcon />} onClick={() => nav("/")}>
            {t("nf.home")}
          </Button>
        </Stack>
      </Box>
    </Box>
  );
}
