import { Box, Stack, Typography } from "@mui/material";

// En-tête de page uniforme : titre serif + sous-titre + action à droite.
export default function PageHeader({ title, subtitle, action }) {
  return (
    <Stack direction="row" justifyContent="space-between" alignItems="flex-end"
      mb={3} flexWrap="wrap" gap={2}>
      <Box>
        <Typography variant="h4">{title}</Typography>
        {subtitle && (
          <Typography variant="body2" color="text.secondary" mt={0.5}>{subtitle}</Typography>
        )}
      </Box>
      {action}
    </Stack>
  );
}
