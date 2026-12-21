"""Minimal local web UI for testing the OptiBot assistant."""

from __future__ import annotations

import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.config import get_settings
from src.uploader import VectorStoreUploader

logger = logging.getLogger(__name__)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OptiBot Mini-Clone</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: system-ui, -apple-system, sans-serif;
      background: #0f172a; color: #e2e8f0;
      display: flex; justify-content: center; padding: 32px 16px;
    }
    .card {
      width: 100%; max-width: 720px; background: #1e293b;
      border: 1px solid #334155; border-radius: 12px; overflow: hidden;
      box-shadow: 0 12px 32px rgba(0,0,0,0.35);
    }
    .header {
      background: #059669; color: #fff; padding: 16px 20px;
      display: flex; justify-content: space-between; align-items: center;
    }
    .header h1 { margin: 0; font-size: 18px; }
    .header span { font-size: 12px; opacity: 0.9; }
    .messages {
      padding: 20px; min-height: 320px; max-height: 520px;
      overflow-y: auto; display: flex; flex-direction: column; gap: 14px;
    }
    .msg {
      padding: 12px 14px; border-radius: 10px; line-height: 1.5;
      white-space: pre-wrap; font-size: 14px;
    }
    .msg.user { background: #2563eb; color: #fff; align-self: flex-end; max-width: 82%; }
    .msg.bot { background: #0f172a; border: 1px solid #334155; align-self: flex-start; max-width: 92%; }
    .msg.bot a { color: #34d399; }
    .presets {
      padding: 0 20px 12px; display: flex; gap: 8px; flex-wrap: wrap;
    }
    .preset-btn {
      background: #334155; color: #e2e8f0; border: none; border-radius: 999px;
      padding: 6px 12px; font-size: 12px; cursor: pointer;
    }
    .preset-btn:hover { background: #475569; }
    form {
      display: flex; gap: 10px; padding: 14px 20px;
      border-top: 1px solid #334155; background: #0f172a;
    }
    input {
      flex: 1; padding: 10px 14px; border-radius: 8px; border: 1px solid #334155;
      background: #1e293b; color: #f8fafc; font-size: 14px; outline: none;
    }
    button[type="submit"] {
      background: #059669; color: #fff; border: none; border-radius: 8px;
      padding: 10px 18px; font-weight: 600; cursor: pointer;
    }
    button[type="submit"]:disabled { opacity: 0.6; cursor: wait; }
  </style>
</head>
<body>
  <div class="card">
    <div class="header">
      <h1>OptiBot Mini-Clone</h1>
      <span>Gemini File Search RAG</span>
    </div>
    <div id="messages" class="messages">
      <div class="msg bot">Hi! Ask me anything about OptiSigns using the synced knowledge base.</div>
    </div>
    <div class="presets">
      <button class="preset-btn" onclick="askPreset('How do I add a YouTube video?')">How do I add a YouTube video?</button>
      <button class="preset-btn" onclick="askPreset('How do I set up an Outlook Calendar app?')">Outlook Calendar setup</button>
    </div>
    <form id="chat-form">
      <input id="question" type="text" placeholder="Type your question..." required />
      <button id="send-btn" type="submit">Send</button>
    </form>
  </div>
  <script>
    const messages = document.getElementById('messages');
    const form = document.getElementById('chat-form');
    const input = document.getElementById('question');
    const sendBtn = document.getElementById('send-btn');

    function linkify(text) {
      const escaped = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      return escaped.replace(/(https?:\\/\\/[^\\s)]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
    }

    function appendMsg(text, role) {
      const div = document.createElement('div');
      div.className = 'msg ' + role;
      if (role === 'bot') div.innerHTML = linkify(text);
      else div.textContent = text;
      messages.appendChild(div);
      messages.scrollTop = messages.scrollHeight;
      return div;
    }

    function askPreset(q) {
      input.value = q;
      form.requestSubmit();
    }

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const q = input.value.trim();
      if (!q) return;
      input.value = '';
      appendMsg(q, 'user');
      const thinking = appendMsg('Searching knowledge base...', 'bot');
      sendBtn.disabled = true;
      try {
        const res = await fetch('/api/ask', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: q })
        });
        const data = await res.json();
        thinking.innerHTML = linkify(data.answer || data.error || 'No response.');
      } catch (err) {
        thinking.textContent = 'Error: ' + err.message;
      } finally {
        sendBtn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


class ChatHandler(BaseHTTPRequestHandler):
    """HTTP handler serving the chat UI and /api/ask endpoint."""

    uploader: VectorStoreUploader
    vector_store_id: str

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = HTML_PAGE.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if self.path != "/api/ask":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            question = (payload.get("question") or "").strip()
            if not question:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Question is required."})
                return
            answer = self.uploader.ask(self.vector_store_id, question)
            self._send_json(HTTPStatus.OK, {"answer": answer})
        except Exception as exc:
            logger.exception("Error handling /api/ask")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the local OptiBot chat UI server."""
    settings = get_settings()
    if not settings.vector_store_id:
        raise ValueError("VECTOR_STORE_ID is required in .env to start the chat UI.")

    ChatHandler.uploader = VectorStoreUploader(api_key=settings.api_key)
    ChatHandler.vector_store_id = settings.vector_store_id

    server = ThreadingHTTPServer((host, port), ChatHandler)
    print(f"OptiBot UI running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_server()
