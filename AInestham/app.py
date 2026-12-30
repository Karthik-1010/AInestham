"""Small local server for the static AI Nestham recreation."""

import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
ASSISTANT_API = "https://ragai-production-e692ddd5.up.railway.app/api/public"
ASSISTANT_CHATBOT_ID = "j__DtKWUBlKNbIXhRSsBBTb8V7MMmlWR"
SESSION_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{20,200}")


class SiteHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        if urlsplit(self.path).path.startswith("/api/assistant/"):
            self.proxy_assistant_request("GET")
            return
        clean_path = self.path.split("?", 1)[0].rstrip("/")
        if clean_path in ("/auth/login", "/login"):
            self.path = "/login.html"
        elif clean_path == "/student/dashboard":
            self.path = "/dashboard.html"
        super().do_GET()

    def do_POST(self):
        self.proxy_assistant_request("POST")

    def send_json(self, status, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def read_json_body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"detail": "Invalid request body."})
            return None
        if length <= 0 or length > 10000:
            self.send_json(400, {"detail": "Invalid request body."})
            return None
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"detail": "Invalid request body."})
            return None

    def call_assistant_api(self, method, path, body=None):
        request_body = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(
            f"{ASSISTANT_API}{path}",
            data=request_body,
            method=method,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=30) as response:
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
                payload = response.read()
        except HTTPError as error:
            self.send_response(error.code)
            self.send_header("Content-Type", error.headers.get("Content-Type", "application/json"))
            payload = error.read()
        except URLError:
            self.send_json(502, {"detail": "The chat service is unavailable. Please try again."})
            return
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def proxy_assistant_request(self, method):
        path = urlsplit(self.path).path
        if method == "GET" and path == "/api/assistant/chatbot":
            self.call_assistant_api("GET", f"/chatbots/{ASSISTANT_CHATBOT_ID}")
            return

        if method != "POST":
            self.send_json(405, {"detail": "Method not allowed."})
            return

        body = self.read_json_body()
        if body is None:
            return

        if path == "/api/assistant/sessions":
            self.call_assistant_api(
                "POST",
                f"/chatbots/{ASSISTANT_CHATBOT_ID}/sessions",
                {"channel": "public_url"},
            )
            return

        if not isinstance(body, dict):
            self.send_json(400, {"detail": "Invalid request body."})
            return
        token = body.get("session_token")
        if not isinstance(token, str) or not SESSION_TOKEN_PATTERN.fullmatch(token):
            self.send_json(400, {"detail": "Invalid chat session."})
            return
        encoded_token = token

        if path == "/api/assistant/history":
            self.call_assistant_api("GET", f"/sessions/{encoded_token}/messages")
        elif path == "/api/assistant/messages":
            message = body.get("message")
            if not isinstance(message, str) or not message.strip() or len(message) > 2000:
                self.send_json(400, {"detail": "Enter a message up to 2000 characters."})
                return
            self.call_assistant_api(
                "POST",
                f"/sessions/{encoded_token}/messages",
                {"message": message},
            )
        else:
            self.send_json(404, {"detail": "Not found."})


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), SiteHandler)
    print(f"AI Nestham available at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
