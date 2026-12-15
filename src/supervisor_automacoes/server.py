"""Servidor local do ARA 678 — somente 127.0.0.1, sem rede externa."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import core
from .web import PAGINA


def fazer_handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _enviar(self, codigo, corpo, tipo="application/json; charset=utf-8"):
            dados = corpo.encode("utf-8") if isinstance(corpo, str) else corpo
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            if self.path == "/":
                self._enviar(200, PAGINA, "text/html; charset=utf-8")
            elif self.path == "/api/health":
                self._enviar(200, json.dumps(
                    {"ok": True, "agente": "ara678", "porta": 6780},
                    ensure_ascii=False))
            elif self.path == "/api/demo":
                self._enviar(200, json.dumps(core.demo(), ensure_ascii=False))
            else:
                self._enviar(404, json.dumps(
                    {"erro": "rota não encontrada"}, ensure_ascii=False))

        def do_POST(self):
            if self.path != "/api/painel":
                self._enviar(404, json.dumps(
                    {"erro": "rota não encontrada"}, ensure_ascii=False))
                return
            try:
                tamanho = int(self.headers.get("Content-Length", 0))
                bruto = self.rfile.read(tamanho) or b"{}"
                dados = json.loads(bruto.decode("utf-8"))
                # aceita também {"texto": "<json colado>"}
                if isinstance(dados, dict) and isinstance(dados.get("texto"), str):
                    dados = json.loads(dados["texto"])
                resultado = core.painel(dados)
                self._enviar(200, json.dumps(resultado, ensure_ascii=False))
            except (ValueError, core.ErroSupervisor) as exc:
                self._enviar(400, json.dumps(
                    {"erro": str(exc)}, ensure_ascii=False))

    return Handler


def servir(porta=6780):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), fazer_handler())
    print(f"ARA 678 Supervisor de Automações em http://127.0.0.1:{porta} "
          "(Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
