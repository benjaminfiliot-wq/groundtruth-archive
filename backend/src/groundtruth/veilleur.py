"""Surveiller des cibles locales et comparer les versions via l'API Groundtruth."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid
from urllib.parse import urlsplit

import httpx
import yaml

from groundtruth.models import load_target


MODEL = "ifm/k2-horizon:0.9b"
FREE = "Détenteur : libre"


class LoopbackTransport(httpx.HTTPTransport):
    """Résoudre les noms .localhost en loopback en conservant Host et SNI."""

    def handle_request(self, request):
        if request.url.host.endswith(".localhost"):
            request.extensions["sni_hostname"] = request.url.host
            request.url = request.url.copy_with(host="127.0.0.1")
        return super().handle_request(request)


def fingerprint(target, digest):
    normalized = json.dumps([target, digest], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def tick(state, target, digest, launch):
    key = fingerprint(target, digest)
    if state and state["fingerprint"] == key:
        return state
    version = {
        "target": target, "digest": digest, "fingerprint": key,
        "series": state["series"] if state else uuid.uuid4().hex,
        "generation": state["generation"] + 1 if state else 0,
    }
    if state:
        launch(state, version)
    return version


def write_atomic(path, text):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(text)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def lease(path):
    lock_path = path.with_suffix(path.suffix + ".veilleur")
    try:
        lock_path.mkdir()
    except FileExistsError:
        yield False
        return
    try:
        original = path.read_text(encoding="utf-8-sig")
        if FREE not in original.splitlines():
            yield False
            return
        owner = "Détenteur : veilleur Groundtruth " + datetime.now().strftime("%H:%M")
        write_atomic(path, original.replace(FREE, owner, 1))
        try:
            yield True
        finally:
            current = path.read_text(encoding="utf-8-sig")
            if owner in current.splitlines():
                write_atomic(path, current.replace(owner, FREE, 1))
    finally:
        lock_path.rmdir()


def snapshot_target(catalog, version, models):
    target = dict(version["target"])
    if target["provider"] == "ollama":
        name = target["model"]
        if models.get(name) != version["digest"]:
            available = sorted(alias for alias, digest in models.items() if digest == version["digest"])
            if not available:
                raise ValueError("Digest historique introuvable. Conserver un alias local du modèle avant de changer le tag.")
            target["model"] = available[0]
    key = hashlib.sha256(json.dumps(target, sort_keys=True).encode()).hexdigest()[:12]
    path = catalog / f"veilleur-{version['fingerprint']}-{key}.yaml"
    write_atomic(path, yaml.safe_dump(target, allow_unicode=True, sort_keys=False))
    return path


def campaign_request(api, method, path, **kwargs):
    while True:
        try:
            response = api.request(method, path, **kwargs)
            if response.status_code < 500:
                response.raise_for_status()
                return response.json()
        except httpx.RequestError:
            pass
        print("API indisponible pendant le suivi. Créneau conservé, nouvelle tentative.", flush=True)
        time.sleep(5)


def compare(api, catalog, pack, previous, current, models):
    baseline = snapshot_target(catalog, previous, models)
    candidate = None
    try:
        candidate = snapshot_target(catalog, current, models)
        key = f"veilleur:{pack}:{current['series']}:{current['generation']}"
        payload = {
            "pack": pack, "baseline": baseline.stem, "candidate": candidate.stem,
            "repeats": 1, "no_cache": True, "request_id": key,
        }
        api.get("/health").raise_for_status()
        run_id = campaign_request(api, "POST", "/runs", json=payload)["id"]
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("Identifiant de campagne invalide.")
        print(f"Campagne {run_id} lancée pour {pack}.", flush=True)
        while True:
            run = campaign_request(api, "GET", f"/runs/{run_id}")
            if run["status"] == "error":
                raise ValueError(f"Campagne {run_id} en erreur. État de référence conservé.")
            if run["status"] == "done":
                print(f"Campagne {run_id} : {run['verdict']['decision']}.", flush=True)
                return
            time.sleep(3)
    finally:
        baseline.unlink(missing_ok=True)
        if candidate is not None:
            candidate.unlink(missing_ok=True)


def local_url(value, *, tls=False):
    parsed = urlsplit(value)
    host = parsed.hostname or ""
    if (parsed.scheme not in ({"https"} if tls else {"http", "https"})
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or (host not in {"localhost", "127.0.0.1", "::1"} and not host.endswith(".localhost"))):
        raise ValueError("URL locale attendue.")
    return value.rstrip("/")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--ca-file")
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--slot", type=Path, required=True)
    parser.add_argument("--watch", action="append", required=True, metavar="PACK=CIBLE")
    parser.add_argument("--stub", action="store_true", help="Recette isolée, sans appel à Ollama.")
    args = parser.parse_args(argv)
    token = os.environ.get("GROUNDTRUTH_API_TOKEN")
    if not token:
        parser.error("GROUNDTRUTH_API_TOKEN est requis.")
    try:
        base_url = local_url(args.api, tls=not args.stub)
        verify = True
        if args.ca_file:
            import ssl

            verify = ssl.create_default_context(cafile=args.ca_file)
        args.state.parent.mkdir(parents=True, exist_ok=True)
        with lease(args.slot) as reserved:
            if not reserved:
                print("Créneau occupé. Nouvelle tentative à la prochaine exécution.")
                return 0
            if args.stub:
                models = {}
            else:
                response = httpx.get(local_url(args.ollama) + "/api/tags", trust_env=False, timeout=5)
                response.raise_for_status()
                models = {item["name"]: item["digest"] for item in response.json()["models"]}
            states = json.loads(args.state.read_text(encoding="utf-8")) if args.state.exists() else {}
            with httpx.Client(base_url=base_url, transport=LoopbackTransport(verify=verify),
                              trust_env=False, timeout=15,
                              headers={"Authorization": f"Bearer {token}"}) as api:
                for spec in args.watch:
                    pack, sep, name = spec.partition("=")
                    if not sep or not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", part) for part in (pack, name)):
                        raise ValueError("Surveillance attendue au format PACK=CIBLE, sans extension.")
                    path = args.catalog / f"{name}.yaml"
                    validated = load_target(str(path))
                    target = validated.model_dump(mode="json", exclude_unset=True)
                    if args.stub and validated.provider == "stub":
                        digest = "stub"
                    elif not args.stub and validated.provider == "ollama" and validated.model == MODEL:
                        if validated.base_url:
                            raise ValueError("La cible doit utiliser l’Ollama local configuré par l’API.")
                        digest = models.get(MODEL)
                        if not digest:
                            raise ValueError("K2 Horizon 0.9B est absent du catalogue Ollama.")
                    else:
                        raise ValueError("Seul K2 Horizon 0.9B est autorisé hors recette stub.")
                    states[spec] = tick(
                        states.get(spec, {}), target, digest,
                        lambda old, new: compare(api, args.catalog, pack, old, new, models),
                    )
                    write_atomic(args.state, json.dumps(states, ensure_ascii=False, indent=2) + "\n")
        return 0
    except httpx.HTTPStatusError as exc:
        print(f"Veilleur : HTTP {exc.response.status_code}.", file=sys.stderr)
    except (httpx.RequestError, OSError):
        print("Veilleur : service ou fichier inaccessible.", file=sys.stderr)
    except (ValueError, KeyError) as exc:
        print(f"Veilleur : {exc}.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
