"""Mémoire chargée de qwen3-embedding:0.6b selon num_ctx (/api/ps). Créneau Ollama requis ; décharge seulement ce modèle."""
import httpx, json, time
U = "http://localhost:11434"
M = "qwen3-embedding:0.6b"


def ps():
    for e in httpx.get(U + "/api/ps").json()["models"]:
        if e["name"] == M:
            return e["size"], e["context_length"]


out = {}
for ctx in (2048, 4096, 8192):
    httpx.post(U + "/api/embed", json={"model": M, "input": [], "keep_alive": 0}, timeout=30)
    for _ in range(30):
        if ps() is None:
            break
        time.sleep(1)
    httpx.post(U + "/api/embed", json={"model": M, "input": ["texte fictif"], "options": {"num_ctx": ctx}}, timeout=120)
    out[ctx] = ps()
print(json.dumps(out))
httpx.post(U + "/api/embed", json={"model": M, "input": [], "keep_alive": 0}, timeout=30)
