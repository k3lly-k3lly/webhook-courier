"""A pretend customer app. It prints every webhook it receives.

Run it with:  uv run python demo/receiver.py
"""

from http.server import BaseHTTPRequestHandler, HTTPServer


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        print("Webhook received:", body.decode())
        print("  id:       ", self.headers["Webhook-Id"])
        print("  signature:", self.headers["Webhook-Signature"], flush=True)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("Receiver listening on http://localhost:9000", flush=True)
    HTTPServer(("0.0.0.0", 9000), Receiver).serve_forever()
