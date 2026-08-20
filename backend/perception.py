"""
Perception d'images en Pillow pur — zéro dépendance nouvelle (ADR-003 Phase 1).

- dhash_image()   : hash perceptuel « difference hash » 64 bits. Deux photos
  quasi identiques (rafale, léger recadrage, recompression) ont des hash
  proches ; la distance de Hamming mesure cette proximité.
- distance_hamming() : nombre de bits qui diffèrent entre deux dHash.
- score_nettete() : proxy de netteté (variance des contours) — sert à choisir
  la meilleure photo d'une rafale. Approximation du Laplacien via FIND_EDGES.

Choix assumé : pas de dépendance `imagehash` (qui tire numpy + PyWavelets)
pour ~20 lignes de Pillow. Si un besoin plus fin apparaît (pHash DCT),
réévaluer à ce moment-là.
"""

from PIL import Image, ImageFilter

_TAILLE = 8  # grille 8x8 -> 64 bits


def dhash_image(img: Image.Image) -> str:
    """dHash 64 bits d'une image PIL, en hexadécimal (16 caractères)."""
    gris = img.convert("L").resize((_TAILLE + 1, _TAILLE), Image.LANCZOS)
    px = list(gris.getdata())
    bits = 0
    for y in range(_TAILLE):
        base = y * (_TAILLE + 1)
        for x in range(_TAILLE):
            bits = (bits << 1) | (1 if px[base + x] > px[base + x + 1] else 0)
    return f"{bits:016x}"


def distance_hamming(hash_a: str, hash_b: str) -> int:
    """Nombre de bits différents entre deux dHash hexadécimaux."""
    try:
        return ((int(hash_a, 16) ^ int(hash_b, 16))).bit_count()
    except (ValueError, TypeError):
        return 64  # hash illisible = « très différent »


def score_nettete(img: Image.Image) -> float:
    """Variance des contours (0 = uniforme/floue, grand = nette et détaillée).

    Taille normalisée pour que le score soit comparable entre photos.
    """
    gris = img.convert("L").resize((256, 256), Image.LANCZOS)
    contours = list(gris.filter(ImageFilter.FIND_EDGES).getdata())
    moyenne = sum(contours) / len(contours)
    return sum((p - moyenne) ** 2 for p in contours) / len(contours)
