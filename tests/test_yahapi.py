"""L'appel HTTP des scripts ne suit pas la redirection de Cloudflare Access vers sa connexion."""
import http.server
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from yahapi import call  # noqa: E402


class ToLogin(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(302)
        self.send_header("Location", "https://equipe.cloudflareaccess.com/login")
        self.end_headers()

    def log_message(self, *args):
        pass


def test_access_redirect_is_an_error_not_a_login_page(monkeypatch):
    server = http.server.HTTPServer(("127.0.0.1", 0), ToLogin)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name, value in {"YAH_URL": f"http://127.0.0.1:{server.server_port}", "YAH_TOKEN": "t",
                            "YAH_SESSION": "s", "YAH_ROLE": "jardin données", "CF_ACCESS_CLIENT_ID": "i",
                            "CF_ACCESS_CLIENT_SECRET": "x"}.items():
            monkeypatch.setenv(name, value)
        status, _, answer = call("GET", "/texts")
        assert status == 302 and "connexion" in answer["detail"]
    finally:
        server.shutdown()
