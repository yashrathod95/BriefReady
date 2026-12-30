"""Real google-genai SDK against a local stand-in server. No key or internet needed."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from backend import main
from backend.schemas import ClientReplyRequest, CreateBriefRequest
from backend.tests import test_backend


def answer(items):
    text = json.dumps({"items": items})
    return 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}]}


class Handler(BaseHTTPRequestHandler):
    reply, delay = (500, {}), 0

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        time.sleep(Handler.delay)
        status, body = Handler.reply
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
        except OSError:
            pass  # the client already timed out

    def log_message(self, *args):
        pass


class GeminiHttpTests(test_backend.BackendTests):
    def setUp(self):
        super().setUp()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        env = patch.dict("os.environ", {
            "GEMINI_API_KEY": "fake", "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{server.server_port}",
            "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "GEMINI_TIMEOUT_MS": "1000"})
        env.start()
        self.addCleanup(env.stop)
        Handler.delay = 0

    def test_http_create_and_merge(self):
        text = "Budget is 20k."
        Handler.reply = answer([{"category": "budget", "value": "20k", "source_quote": text}])
        brief = main.create_brief(CreateBriefRequest(original_text=text))
        self.assertEqual(brief.extraction_mode, "gemini")
        text = "Actually, make it 30k."
        Handler.reply = answer([{"category": "budget", "value": "30k", "source_quote": text,
                                 "relation": "replaces"}])
        merged = main.merge_client_reply(brief.id, ClientReplyRequest(reply_text=text))
        self.assertEqual(self.item("budget", merged).value, "30k")

    def test_http_failures_change_nothing(self):
        cases = {"server error": ((500, {"error": {"code": 500}}), 0),
                 "rate limit": ((429, {"error": {"code": 429}}), 0),
                 "bad key": ((403, {"error": {"code": 403}}), 0),
                 "empty response": ((200, {}), 0),
                 "bad item": (answer([{"value": "no category"}]), 0),
                 "timeout": (answer([]), 2)}
        before = self.dump()
        for name, (reply, delay) in cases.items():
            Handler.reply, Handler.delay = reply, delay
            for call in (lambda: main.merge_client_reply(self.id, ClientReplyRequest(reply_text="Make it 1k.")),
                         lambda: main.create_brief(CreateBriefRequest(original_text="Make it 1k."))):
                with self.subTest(name), self.assertRaises(main.HTTPException) as ctx:
                    call()
                self.assertEqual(ctx.exception.status_code, 503)
            self.assertEqual(self.dump(), before, name)


# Inherited tests already run in test_backend.
for _name in dir(test_backend.BackendTests):
    if _name.startswith("test_") and not _name.startswith("test_http"):
        setattr(GeminiHttpTests, _name, None)
