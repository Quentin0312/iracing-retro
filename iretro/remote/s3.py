"""Stockage en ligne compatible S3 (Backblaze B2, ou un autre) : des adresses signées, valables un temps.

Le VPS seul connaît la clé. Il signe une adresse pour chaque geste (lire, déposer, effacer un fichier) : le
téléphone lit la vidéo et le PC la dépose directement dans le stockage, sans passer par le VPS et sans la clé.
Signature AWS version 4 dans l'adresse (« presigned URL »), chemin de la forme /<seau>/<fichier>.
"""
from __future__ import annotations

import hashlib
import hmac
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

MAX_EXPIRY_S = 7 * 24 * 3600    # limite de la signature version 4
TIMEOUT_S = 30


class StorageError(OSError):
    """Le stockage a refusé, ou ne répond pas."""


@dataclass(frozen=True)
class Bucket:
    endpoint: str      # https://s3.eu-central-003.backblazeb2.com
    name: str
    key_id: str
    secret: str
    region: str = ""   # vide : lue dans l'adresse (s3.<région>.…)

    @property
    def signing_region(self) -> str:
        if self.region:
            return self.region
        parts = (urlsplit(self.endpoint).hostname or "").split(".")
        return parts[1] if len(parts) > 2 and parts[0] == "s3" else "us-east-1"

    def url(self, method: str, key: str = "", expires_s: int = 3600, query: dict[str, str] | None = None,
            now: datetime | None = None) -> str:
        """L'adresse signée d'un fichier (ou du seau, `key` vide), pour cette seule méthode."""
        if not 1 <= expires_s <= MAX_EXPIRY_S:
            raise ValueError(f"durée hors limites : {expires_s} s")
        now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
        scope = f"{day}/{self.signing_region}/s3/aws4_request"
        parts = urlsplit(self.endpoint)
        path = quote(f"/{self.name}" + (f"/{key}" if key else ""), safe="/-_.~")
        params = {**(query or {}), "X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": f"{self.key_id}/{scope}",
                  "X-Amz-Date": stamp, "X-Amz-Expires": str(expires_s), "X-Amz-SignedHeaders": "host"}
        canonical_query = "&".join(f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted(params.items()))
        request = "\n".join([method, path, canonical_query, f"host:{parts.netloc}\n", "host", "UNSIGNED-PAYLOAD"])
        to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(request.encode()).hexdigest()])
        key_bytes = f"AWS4{self.secret}".encode()
        for step in (day, self.signing_region, "s3", "aws4_request"):
            key_bytes = hmac.new(key_bytes, step.encode(), hashlib.sha256).digest()
        signature = hmac.new(key_bytes, to_sign.encode(), hashlib.sha256).hexdigest()
        return f"{parts.scheme}://{parts.netloc}{path}?{canonical_query}&X-Amz-Signature={signature}"

    def _send(self, method: str, key: str, data: bytes | None = None, query: dict[str, str] | None = None) -> bytes:
        request = urllib.request.Request(self.url(method, key, query=query), data=data, method=method)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            detail = e.read(500).decode("utf-8", "replace")
            raise StorageError(f"stockage : {method} {key or self.name} refusé ({e.code}) {detail}") from e
        except OSError as e:
            raise StorageError(f"stockage injoignable : {e}") from e

    def put(self, key: str, data: bytes) -> None:
        self._send("PUT", key, data)

    def get(self, key: str) -> bytes:
        return self._send("GET", key)

    def delete(self, key: str) -> None:
        """Efface un fichier. Chez Backblaze, il est d'abord caché : la règle « garder seulement la dernière
        version » du seau rend la place le lendemain (docs/acces-distance.md)."""
        self._send("DELETE", key)
