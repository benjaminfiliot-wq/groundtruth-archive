"""Récepteur de webhook minimal pour tester les alertes de Groundtruth.

Ne dépend que de la bibliothèque standard (démarrage instantané, image
légère). Accepte les POST d'alerte (format verdict JSON, §4.1 de
docs/ARCHITECTURE.md), les journalise en mémoire et sur disque, et les
restitue pour vérification dans les tests.

Routes :
  POST /webhook   -> enregistre le corps JSON reçu, répond {"received": true}
  GET  /alerts    -> renvoie la liste des alertes reçues (JSON)
  GET  /health    -> {"status": "ok"}
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG_PATH = os.environ.get("WEBHOOK_LOG", "/data/alerts.log")
PORT = int(os.environ.get("PORT", "8910"))


def _append_alert(payload: bytes) -> None:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "ab") as f:
        f.write(payload.strip() + b"\n")


def _read_alerts() -> list:
    if not os.path.exists(LOG_PATH):
        return []
    alertes = []
    with open(LOG_PATH, "rb") as f:
        for ligne in f:
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                alertes.append(json.loads(ligne))
            except json.JSONDecodeError:
                alertes.append({"raw": ligne.decode("utf-8", "replace")})
    return alertes


class Handler(BaseHTTPRequestHandler):
    def _json(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802 (nom imposé par BaseHTTPRequestHandler)
        if self.path == "/health":
            self._json(200, {"status": "ok"})
        elif self.path == "/alerts":
            self._json(200, _read_alerts())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path != "/webhook":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b"{}"
        _append_alert(body)
        self._json(200, {"received": True})

    def log_message(self, format, *args):  # noqa: A002 - silence l'accès par défaut
        pass


if __name__ == "__main__":
    serveur = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"webhook de test Groundtruth en écoute sur :{PORT}")
    serveur.serve_forever()
