"""Un faux stockage en ligne, pour essayer l'accès à distance sans compte Backblaze (test_remote*.py).

Il range les fichiers en mémoire et refuse, comme le vrai, toute adresse dont la signature n'est pas juste, qui a
expiré ou qui sert à un autre geste que celui signé. Il sait rendre un morceau de fichier (Range).

    python -m tests.remote_fakes <port>      un stockage qui tourne, pour un essai dans un vrai navigateur
"""
import re
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from iretro.remote.s3 import Bucket

NAME, KEY_ID, SECRET = "seau-essai", "cle-essai", "secret-essai"


class FakeStorage:
    def __init__(self, port: int = 0):
        self.files: dict[str, bytes] = {}
        self.types: dict[str, str] = {}
        self.requests: list[tuple[str, str]] = []
        self.refuse = False                          # une panne du stockage
        self.wait: threading.Event | None = None     # un stockage lent à effacer
        storage = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def answer(self, status, body=b"", headers=None):
                self.send_response(status)
                for k, v in {"Content-Length": str(len(body)), **(headers or {})}.items():
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def handle_one(self):
                parts = urlsplit(self.path)
                key = unquote(parts.path).removeprefix(f"/{NAME}/")
                length = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(length)
                if len(data) < length:               # dépôt coupé en route : comme le vrai, rien n'est gardé
                    self.close_connection = True
                    return None
                if storage.refuse or not storage.signed(self.command, key, parts.query):
                    return self.answer(403, b"SignatureDoesNotMatch")
                storage.requests.append((self.command, key))
                if self.command == "PUT":
                    storage.files[key], storage.types[key] = data, self.headers.get("Content-Type")
                    return self.answer(200)
                if self.command == "DELETE":
                    if storage.wait:
                        storage.wait.wait(10)
                    storage.files.pop(key, None)
                    return self.answer(204)
                body = storage.files.get(key)
                if body is None:
                    return self.answer(404)
                kind = {"Content-Type": storage.types[key] or "application/octet-stream", "Accept-Ranges": "bytes"}
                m = re.match(r"bytes=(\d+)-(\d*)$", self.headers.get("Range") or "")
                if m:
                    start, end = int(m[1]), min(int(m[2] or len(body) - 1), len(body) - 1)
                    return self.answer(206, body[start:end + 1], {**kind, "Content-Range": f"bytes {start}-{end}/{len(body)}"})
                return self.answer(200, body, kind)

            do_GET = do_HEAD = do_PUT = do_DELETE = handle_one

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.bucket = Bucket(f"http://127.0.0.1:{self.server.server_address[1]}", NAME, KEY_ID, SECRET)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def signed(self, method: str, key: str, query: str) -> bool:
        q = {k: v[0] for k, v in parse_qs(query).items()}
        try:
            when = datetime.strptime(q["X-Amz-Date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            expected = self.bucket.url(method, key, int(q["X-Amz-Expires"]), now=when)
        except (KeyError, ValueError):
            return False
        age_s = time.time() - when.timestamp()       # noqa: TID251  (l'âge d'une adresse à peine signée)
        return urlsplit(expected).query == query and age_s < int(q["X-Amz-Expires"])

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    print(FakeStorage(int(sys.argv[1])).bucket)
    threading.Event().wait()
