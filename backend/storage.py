"""
Couche de stockage abstraite pour les fichiers (invitations, photos).

Deux implementations derriere la meme interface :
  - LocalStorage : disque (par defaut, developpement).
  - S3Storage    : stockage objet compatible S3 (AWS S3, Cloudflare R2...).

Le reste de l'application n'appelle JAMAIS le disque ni S3 directement :
il passe par get_storage(). On peut donc changer de backend sans toucher
au code metier (meme principe que la couche paiement).

Les "cles" sont des chemins logiques type "evenementId/code/recto.png".
"""

import io
import os
import posixpath
import shutil

import config


class CleInvalide(ValueError):
    """Clé de stockage refusée : elle sortirait du périmètre autorisé."""


def cle_sure(key: str) -> str:
    """Normalise une clé et REFUSE tout ce qui pourrait s'échapper du dossier.

    Défense en profondeur, à la frontière plutôt qu'au cas par cas
    ---------------------------------------------------------------
    Plusieurs routes construisent une clé à partir d'un morceau d'URL
    (`galerie_image`, `voir_pagne`, `galerie_supprimer`). Aujourd'hui aucune
    n'est exploitable : le routage Werkzeug rejette `%2f` avant d'atteindre le
    handler, et le convertisseur de segment par défaut ne laisse pas passer de
    `/`. Vérifié plutôt que supposé.

    Mais cette sécurité est **accidentelle** : elle tient au convertisseur
    d'URL, pas au stockage. Le jour où quelqu'un écrit `<path:photo>` pour
    permettre des sous-dossiers, la traversée s'ouvre en silence, et rien dans
    le code ne l'aura signalé. On protège donc à l'endroit où la garantie doit
    vivre — la couche de stockage — pour que ce ne soit plus jamais la question
    de l'appelant.

    Refuse : segments `..`, chemins absolus, antislash (Windows), octet nul.
    """
    brut = str(key or "")
    if not brut or "\x00" in brut:
        raise CleInvalide("Clé de stockage vide ou invalide")
    # Un antislash est un séparateur sous Windows : on ne le tolère jamais
    # dans une clé, même « au milieu d'un nom de fichier ».
    if "\\" in brut or brut.startswith("/"):
        raise CleInvalide(f"Clé de stockage refusée : {brut[:60]!r}")

    segments = [s for s in brut.split("/") if s not in ("", ".")]
    if any(s == ".." for s in segments):
        raise CleInvalide(f"Clé de stockage refusée : {brut[:60]!r}")
    propre = posixpath.join(*segments) if segments else ""
    if not propre:
        raise CleInvalide("Clé de stockage vide après normalisation")
    return propre


class Storage:
    def save(self, key: str, data: bytes, content_type: str = "image/png"):
        raise NotImplementedError

    def read(self, key: str):
        """Retourne les octets, ou None si absent."""
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def delete_prefix(self, prefix: str):
        """Supprime tout ce qui commence par ce prefixe (ex. un evenement)."""
        raise NotImplementedError

    def lister_prefix(self, prefix: str):
        """Liste les cles existantes sous ce prefixe (ordre indifferent)."""
        raise NotImplementedError


class LocalStorage(Storage):
    def __init__(self, base_dir: str):
        self.base = base_dir

    def _chemin(self, key: str) -> str:
        # `cle_sure` lève si la clé pourrait sortir du dossier de base. Le
        # contrôle est ici, pas chez l'appelant : c'est le seul endroit par
        # lequel tout passe.
        chemin = os.path.join(self.base, *cle_sure(key).split("/"))
        # Ceinture et bretelles : même après normalisation, on vérifie que le
        # chemin résolu reste bien sous la base (liens symboliques, cas
        # exotiques de casse ou d'Unicode selon le système de fichiers).
        base_reelle = os.path.realpath(self.base)
        if os.path.commonpath([base_reelle, os.path.realpath(chemin)]) != base_reelle:
            raise CleInvalide(f"Clé de stockage hors périmètre : {key[:60]!r}")
        return chemin

    def save(self, key, data, content_type="image/png"):
        p = self._chemin(key)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)

    def read(self, key):
        p = self._chemin(key)
        if not os.path.exists(p):
            return None
        with open(p, "rb") as f:
            return f.read()

    def exists(self, key):
        return os.path.exists(self._chemin(key))

    def delete_prefix(self, prefix):
        p = self._chemin(prefix)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            os.remove(p)

    def lister_prefix(self, prefix):
        dossier = self._chemin(prefix)
        if not os.path.isdir(dossier):
            return []
        cles = []
        for racine, _dirs, fichiers in os.walk(dossier):
            for f in fichiers:
                chemin = os.path.join(racine, f)
                rel = os.path.relpath(chemin, self.base).replace(os.sep, "/")
                cles.append(rel)
        return cles


class S3Storage(Storage):
    """Compatible AWS S3 et Cloudflare R2 (via endpoint_url)."""

    def __init__(self):
        import boto3  # import paresseux : dependance requise seulement en mode S3
        self.bucket = config.S3_BUCKET
        self.client = boto3.client(
            "s3",
            endpoint_url=config.S3_ENDPOINT_URL or None,
            region_name=config.S3_REGION or None,
            aws_access_key_id=config.S3_ACCESS_KEY or None,
            aws_secret_access_key=config.S3_SECRET_KEY or None,
        )

    # Sur S3/R2, « .. » n'est qu'un caractère de nom d'objet : il n'y a pas de
    # traversée de système de fichiers. Mais une clé mal formée créerait des
    # objets fantômes impossibles à purger par préfixe (`delete_prefix` ne les
    # retrouverait pas), et surtout : la même règle des deux côtés évite qu'un
    # comportement diverge selon le backend. On applique donc `cle_sure` ici
    # aussi — la cohérence est une propriété de sécurité.
    def save(self, key, data, content_type="image/png"):
        self.client.put_object(Bucket=self.bucket, Key=cle_sure(key),
                               Body=data, ContentType=content_type)

    def read(self, key):
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=cle_sure(key))
            return obj["Body"].read()
        except CleInvalide:
            raise
        except Exception:
            return None

    def exists(self, key):
        try:
            self.client.head_object(Bucket=self.bucket, Key=cle_sure(key))
            return True
        except CleInvalide:
            raise
        except Exception:
            return False

    def delete_prefix(self, prefix):
        paginator = self.client.get_paginator("list_objects_v2")
        a_supprimer = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                a_supprimer.append({"Key": obj["Key"]})
        for i in range(0, len(a_supprimer), 1000):
            lot = a_supprimer[i:i + 1000]
            if lot:
                self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": lot})

    def lister_prefix(self, prefix):
        paginator = self.client.get_paginator("list_objects_v2")
        cles = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                cles.append(obj["Key"])
        return cles


_instance = None


def get_storage() -> Storage:
    global _instance
    if _instance is None:
        if config.STORAGE_BACKEND == "s3":
            _instance = S3Storage()
        else:
            _instance = LocalStorage(config.STORAGE_DIR)
    return _instance
