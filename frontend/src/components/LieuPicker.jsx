import { useState, useEffect, useRef } from "react";
import {
  Box, TextField, Typography, Autocomplete, CircularProgress, InputAdornment,
} from "@mui/material";
import PlaceIcon from "@mui/icons-material/Place";
import { useT } from "../i18n";

// Champ lieu avec autocomplétion d'adresses (Nominatim / OpenStreetMap, gratuit,
// sans clé) + aperçu carte. Saisie libre possible (free-solo).
// Limite Nominatim ~1 req/s : on débounce les requêtes.
export default function LieuPicker({ label, value, onChange }) {
  const { t, langue } = useT();
  const [options, setOptions] = useState([]);
  const [charge, setCharge] = useState(false);
  const [coords, setCoords] = useState(null);
  const debounce = useRef(null);
  const dernier = useRef("");

  // Recherche débouncée à chaque frappe.
  useEffect(() => {
    const q = (value || "").trim();
    if (q.length < 3 || q === dernier.current) return;
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(async () => {
      setCharge(true);
      try {
        const url = `https://nominatim.openstreetmap.org/search?format=json&addressdetails=0&limit=5&q=${encodeURIComponent(q)}`;
        const res = await fetch(url, { headers: { "Accept-Language": langue || "fr" } });
        const data = await res.json();
        setOptions((data || []).map((d) => ({
          label: d.display_name, lat: +d.lat, lon: +d.lon,
        })));
      } catch { setOptions([]); }
      finally { setCharge(false); }
    }, 450);
    return () => clearTimeout(debounce.current);
  }, [value]);

  const d = 0.008;
  const bbox = coords
    ? `${coords.lon - d}%2C${coords.lat - d}%2C${coords.lon + d}%2C${coords.lat + d}`
    : null;

  return (
    <Box>
      <Autocomplete
        freeSolo
        options={options}
        filterOptions={(x) => x}            // on n'altère pas les résultats du serveur
        getOptionLabel={(o) => (typeof o === "string" ? o : o.label)}
        inputValue={value || ""}
        onInputChange={(_, v) => onChange(v)}
        onChange={(_, sel) => {
          if (sel && typeof sel !== "string") {
            dernier.current = sel.label;
            onChange(sel.label);
            setCoords({ lat: sel.lat, lon: sel.lon });
          }
        }}
        loading={charge}
        renderInput={(params) => (
          <TextField {...params} label={label} fullWidth
            InputProps={{
              ...params.InputProps,
              startAdornment: (
                <InputAdornment position="start"><PlaceIcon color="action" fontSize="small" /></InputAdornment>
              ),
              endAdornment: (
                <>
                  {charge ? <CircularProgress size={16} /> : null}
                  {params.InputProps.endAdornment}
                </>
              ),
            }} />
        )}
      />
      <Typography variant="caption" color="text.secondary">
        {t("lp.hint")}
      </Typography>
      {coords && (
        <Box sx={{ mt: 1, borderRadius: 2, overflow: "hidden", border: "1px solid #eee" }}>
          <iframe
            title={t("lp.mapTitle", { label })}
            width="100%" height="200"
            style={{ border: 0, display: "block" }}
            loading="lazy"
            src={`https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${coords.lat}%2C${coords.lon}`}
          />
        </Box>
      )}
    </Box>
  );
}
