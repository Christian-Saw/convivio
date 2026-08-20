import { Box, Skeleton, Stack, Grid, CircularProgress } from "@mui/material";

// Spinner centré homogène (remplace les CircularProgress isolés).
export function CentreSpinner({ minHeight = "40vh" }) {
  return (
    <Box sx={{ minHeight, display: "grid", placeItems: "center" }}>
      <CircularProgress />
    </Box>
  );
}

// Squelette du détail d'un événement (en-tête + onglets + contenu).
export function SkeletonDetail() {
  return (
    <Box>
      <Skeleton variant="text" width={90} height={36} sx={{ mb: 2 }} />
      <Stack direction="row" spacing={1.5} alignItems="center" mb={2}>
        <Skeleton variant="text" width={240} height={44} />
        <Skeleton variant="rounded" width={70} height={26} />
        <Skeleton variant="rounded" width={70} height={26} />
      </Stack>
      <Skeleton variant="rounded" height={48} sx={{ mb: 2 }} />
      <Grid container spacing={2}>
        {[0, 1, 2, 3].map((i) => (
          <Grid item xs={12} sm={6} key={i}>
            <Skeleton variant="rounded" height={56} />
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}

// Squelette de la page publique (bandeau + cartes).
export function SkeletonPublic() {
  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "#F6F8FB" }}>
      <Skeleton variant="rectangular" height={260} />
      <Box sx={{ maxWidth: 600, mx: "auto", mt: -4, px: 2 }}>
        <Stack spacing={2.5}>
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} variant="rounded" height={120} sx={{ borderRadius: 3 }} />
          ))}
        </Stack>
      </Box>
    </Box>
  );
}

// Squelette générique en grille de cartes.
export function SkeletonCartes({ n = 6, height = 150 }) {
  return (
    <Grid container spacing={2}>
      {Array.from({ length: n }).map((_, i) => (
        <Grid item xs={12} sm={6} md={4} key={i}>
          <Skeleton variant="rounded" height={height} />
        </Grid>
      ))}
    </Grid>
  );
}
