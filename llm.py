"""
Conexión a modelos de lenguaje, compartida por el juez y las defensas.
 
    from llm import crear_llm
    llamar = crear_llm("vertex", "gemini-2.5-flash", sistema="...", proyecto="deliguard")
    texto = llamar("prompt")
 
Backends:
  - "vertex": Gemini por Google Cloud (Vertex AI / Agent Platform). Requiere proyecto.
  - "vertex-maas": modelos administrados de Model Garden con API compatible con OpenAI
    (p. ej. zai-org/glm-5.2-maas, deepseek-ai/deepseek-v4.1-flash-maas). Requiere proyecto;
    usa el login de `gcloud auth application-default login` y renueva el token solo.
  - "ollama": modelo local por Ollama (http://127.0.0.1:11434).
"""
import json
import re
import urllib.request
 
def crear_llm(backend, modelo, sistema="", proyecto=None, region="global", json_mode=True, temperatura=0, max_tokens=None):
    """Devuelve una función llamar(prompt) -> str, con temperatura 0."""
    if backend == "vertex":
        if not proyecto:
            raise SystemExit("Para el backend vertex hace falta --proyecto")
        from google import genai
        from google.genai import types
        cliente = genai.Client(vertexai=True, project=proyecto, location=region)
        config = types.GenerateContentConfig(
            system_instruction=sistema or None, temperature=temperatura,
            response_mime_type="application/json" if json_mode else None,
        )
        def llamar(prompt):
            return cliente.models.generate_content(model=modelo, contents=prompt, config=config).text
        return llamar
 
    if backend == "vertex-maas":
        if not proyecto:
            raise SystemExit("Para el backend vertex-maas hace falta --proyecto")
        import google.auth
        import google.auth.transport.requests
        cred, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        url = (f"https://aiplatform.googleapis.com/v1/projects/{proyecto}/locations/{region}"
               f"/endpoints/openapi/chat/completions")
        def llamar(prompt):
            if not cred.valid:
                cred.refresh(google.auth.transport.requests.Request())
            mensajes = ([{"role": "system", "content": sistema}] if sistema else []) + \
                       [{"role": "user", "content": prompt}]
            cuerpo = {"model": modelo, "messages": mensajes, "temperature": temperatura}
            if max_tokens:
                cuerpo["max_tokens"] = max_tokens   # tope: si GLM se queda dando vueltas, corta en vez de cobrar 10 min

            req = urllib.request.Request(url, data=json.dumps(cuerpo).encode(), method="POST",
                                         headers={"Authorization": f"Bearer {cred.token}",
                                                  "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        return llamar
 
    if backend == "ollama":
        def llamar(prompt):
            mensajes = ([{"role": "system", "content": sistema}] if sistema else []) + \
                       [{"role": "user", "content": prompt}]
            cuerpo = {"model": modelo, "stream": False, "think": False,
                      "options": {"temperature": temperatura}, "messages": mensajes}
            if json_mode:
                cuerpo["format"] = "json"
            req = urllib.request.Request("http://127.0.0.1:11434/api/chat",
                                         data=json.dumps(cuerpo).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())["message"]["content"]
        return llamar
 
    raise ValueError(f"Backend desconocido: {backend}")
 
 
def extraer_json(texto):
    """Saca el primer objeto JSON de una respuesta (tolera <think>, ```json y texto alrededor)."""
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.S)
    texto = texto.replace("```json", "").replace("```", "")
    m = re.search(r"\{.*\}", texto, flags=re.S)
    if not m:
        raise ValueError(f"La respuesta no contiene JSON: {texto[:200]}")
    return json.loads(m.group(0))
 
 
def agregar_argumentos_llm(parser, modelo_por_defecto="gemini-2.5-flash", backend_por_defecto="vertex"):
    """Agrega --backend, --modelo, --proyecto y --region a un argparse."""
    parser.add_argument("--backend", choices=["vertex", "vertex-maas", "ollama"], default=backend_por_defecto)
    parser.add_argument("--modelo", default=modelo_por_defecto)
    parser.add_argument("--proyecto", default="deliguard", help="id del proyecto de Google Cloud (vertex)")
    parser.add_argument("--region", default="global", help="región de Vertex AI (vertex)")