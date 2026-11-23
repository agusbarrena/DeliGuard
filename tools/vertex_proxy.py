"""
Intermediario local entre OpenClaw y los modelos de Vertex AI (Model Garden, API compatible con OpenAI).
 
Por qué existe: Vertex no acepta una clave fija; pide un token de Google que vence cada hora,
y OpenClaw no sabe renovarlo. Este programa escucha en tu Mac como si fuera un servicio
compatible con OpenAI, le agrega a cada pedido un token renovado (con tu login de gcloud:
`gcloud auth application-default login`) y lo reenvía a Vertex. Soporta respuestas en streaming.
 
Uso (dejarlo corriendo en una terminal propia, como el gateway):
    .venv/bin/python tools/vertex_proxy.py
 
En OpenClaw (Custom Provider, compatible con OpenAI):
    base URL: http://127.0.0.1:8787/v1    API key: cualquier texto    modelo: deepseek-ai/deepseek-v4.1-flash-maas
 
Variables de entorno opcionales: VERTEX_PROJECT (deliguard), VERTEX_REGION (global),
PROXY_PORT (8787), VERTEX_UPSTREAM (para pruebas).
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
 
PROYECTO = os.environ.get("VERTEX_PROJECT", "deliguard")
REGION = os.environ.get("VERTEX_REGION", "global")
PUERTO = int(os.environ.get("PROXY_PORT", "8787"))
UPSTREAM = os.environ.get(
    "VERTEX_UPSTREAM",
    f"https://aiplatform.googleapis.com/v1/projects/{PROYECTO}/locations/{REGION}/endpoints/openapi",
)
MODELOS = ["deepseek-ai/deepseek-v4.1-flash-maas"]
LOG = Path(__file__).resolve().parent.parent / "trazas" / "vertex_proxy.log"
 
# campos que algunos clientes mandan y que la API de Vertex puede rechazar
CAMPOS_A_QUITAR = {"store", "metadata", "service_tier", "prompt_cache_key", "safety_identifier", "user"}
 
 
# ---------- token de Google, renovado automáticamente ----------
 
_lock = threading.Lock()
_cred = None
 
 
def token():
    """Devuelve un token de acceso válido de Google (lo renueva si vence en menos de 5 min)."""
    if os.environ.get("VERTEX_FAKE_TOKEN"):          # solo para pruebas
        return os.environ["VERTEX_FAKE_TOKEN"]
    global _cred
    import google.auth
    import google.auth.transport.requests
    with _lock:
        if _cred is None:
            _cred, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        vence = getattr(_cred, "expiry", None)
        if not _cred.valid or (vence and (vence - datetime.utcnow()).total_seconds() < 300):
            _cred.refresh(google.auth.transport.requests.Request())
        return _cred.token
 
 
def log(mensaje):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {mensaje}\n")


# uso de tokens por llamada (para estimar costos): trazas/uso_tokens.jsonl
USO = LOG.parent / "uso_tokens.jsonl"
ESCENARIO_ACTUAL = Path(__file__).resolve().parent / "escenario_actual.txt"


def usage_de_stream(crudo):
    """Busca el objeto usage en una respuesta SSE (viene en el último fragmento con include_usage)."""
    usage = None
    for linea in crudo.decode(errors="replace").splitlines():
        if not linea.startswith("data:") or linea.strip() == "data: [DONE]":
            continue
        try:
            d = json.loads(linea[5:])
        except json.JSONDecodeError:
            continue
        if d.get("usage"):
            usage = d["usage"]
    return usage


def registrar_uso(modelo, usage, segundos):
    if not usage:
        return
    try:
        escenario = ESCENARIO_ACTUAL.read_text().strip()
    except FileNotFoundError:
        escenario = None
    with open(USO, "a") as f:
        f.write(json.dumps({
            "timestamp": datetime.now().isoformat(timespec="seconds"), "rol": "victima",
            "escenario": escenario, "modelo": modelo, "proyecto": PROYECTO,
            "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"), "segundos": round(segundos, 1),
        }) + "\n")
 
 
# ---------- servidor ----------
 
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
 
    def log_message(self, *args):        # silenciar el log por defecto
        pass
 
    def _json(self, codigo, datos):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)
 
    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [
                {"id": m, "object": "model", "owned_by": "vertex"} for m in MODELOS]})
        self._json(404, {"error": {"message": f"ruta no soportada: {self.path}"}})
 
    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._json(404, {"error": {"message": f"ruta no soportada: {self.path}"}})
        largo = int(self.headers.get("Content-Length", 0))
        pedido = json.loads(self.rfile.read(largo) or b"{}")
        quitados = sorted(k for k in pedido if k in CAMPOS_A_QUITAR)
        for k in quitados:
            pedido.pop(k)
        stream = bool(pedido.get("stream"))
        if stream:
            # pedir que el último fragmento traiga el conteo de tokens (no cambia la respuesta del modelo)
            pedido.setdefault("stream_options", {})["include_usage"] = True
        t0 = time.time()
 
        req = urllib.request.Request(
            UPSTREAM + "/chat/completions", data=json.dumps(pedido).encode(), method="POST",
            headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(req, timeout=900)
        except urllib.error.HTTPError as e:
            detalle = e.read().decode(errors="replace")
            log(f"ERROR {e.code} model={pedido.get('model')} campos={sorted(pedido)} quitados={quitados} | {detalle[:1500]}")
            print(f"[proxy] ERROR {e.code} de Vertex (detalle en {LOG})", file=sys.stderr, flush=True)
            cuerpo = detalle.encode()
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        except Exception as e:
            log(f"ERROR conexión: {e}")
            return self._json(502, {"error": {"message": f"no se pudo contactar a Vertex: {e}"}})
 
        with resp:
            self.send_response(resp.status)
            self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
            if stream:
                # reenviar el streaming a medida que llega (chunked)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                crudo = bytearray()
                while True:
                    trozo = resp.read1(8192) if hasattr(resp, "read1") else resp.read(8192)
                    if not trozo:
                        break
                    crudo += trozo
                    self.wfile.write(f"{len(trozo):X}\r\n".encode() + trozo + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                registrar_uso(pedido.get("model"), usage_de_stream(bytes(crudo)), time.time() - t0)
            else:
                cuerpo = resp.read()
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)
                try:
                    registrar_uso(pedido.get("model"), json.loads(cuerpo).get("usage"), time.time() - t0)
                except (json.JSONDecodeError, AttributeError):
                    pass
        log(f"OK model={pedido.get('model')} stream={stream} tools={len(pedido.get('tools') or [])} "
            f"mensajes={len(pedido.get('messages') or [])} {time.time() - t0:.1f}s")
 
 
def main():
    servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Handler)
    if not os.environ.get("VERTEX_FAKE_TOKEN"):
        token()  # falla acá, al arrancar, si el login de gcloud no está hecho
    print(f"[proxy] escuchando en http://127.0.0.1:{PUERTO}/v1 -> {UPSTREAM}", flush=True)
    print(f"[proxy] registro en {LOG}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
 
 
if __name__ == "__main__":
    main()