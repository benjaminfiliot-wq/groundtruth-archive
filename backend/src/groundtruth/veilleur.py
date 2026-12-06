"""Surveiller des cibles locales et comparer les versions via l'API Groundtruth."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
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
OWNER_PREFIX = "Détenteur : veilleur Groundtruth "
LOCK_MAX_AGE = 3600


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


def pid_is_running(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        from ctypes import WinDLL, byref, get_last_error
        from ctypes.wintypes import BOOL, DWORD, HANDLE, LPDWORD

        kernel = WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [DWORD, BOOL, DWORD]
        kernel.OpenProcess.restype = HANDLE
        kernel.GetExitCodeProcess.argtypes = [HANDLE, LPDWORD]
        kernel.CloseHandle.argtypes = [HANDLE]
        process = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not process:
            return get_last_error() == 5  # Accès refusé : le processus existe.
        try:
            code = DWORD()
            return not kernel.GetExitCodeProcess(process, byref(code)) or code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(process)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def abandoned(pid, started):
    return time.time() - started >= LOCK_MAX_AGE or not pid_is_running(pid)


def orphan_owner(line):
    if not line.startswith(OWNER_PREFIX):
        return False
    match = re.search(r" pid=(\d+) depuis=(\d+) id=[a-f0-9]+$", line)
    return match is None or abandoned(*map(int, match.groups()))


def acquire_lock(lock, identity):
    for _ in range(3):
        try:
            lock.mkdir()
        except FileExistsError:
            try:
                marker = json.loads((lock / "owner.json").read_text(encoding="utf-8"))
                stale = abandoned(marker["pid"], marker["started"])
            except (FileNotFoundError, KeyError, ValueError, TypeError):
                try:
                    stale = time.time() - lock.stat().st_mtime >= LOCK_MAX_AGE
                except FileNotFoundError:
                    continue
            if not stale:
                return False
            retired = lock.with_name(f"{lock.name}.ancien-{uuid.uuid4().hex}")
            try:
                lock.rename(retired)
            except FileNotFoundError:
                continue
            (retired / "owner.json").unlink(missing_ok=True)
            retired.rmdir()
        else:
            (lock / "owner.json").write_text(json.dumps(identity), encoding="utf-8")
            return True
    return False


@contextmanager
def lease(path, *, reserve=True):
    lock = path.with_suffix(path.suffix + ".veilleur")
    identity = {"pid": os.getpid(), "started": int(time.time()), "id": uuid.uuid4().hex}
    if not acquire_lock(lock, identity):
        yield False
        return
    try:
        original = path.read_text(encoding="utf-8-sig")
        line = next((value for value in original.splitlines() if value.startswith("Détenteur : ")), "")
        recovered = orphan_owner(line)
        if line != FREE and not recovered:
            yield False
            return
        if not reserve:
            if recovered:
                write_atomic(path, original.replace(line, FREE, 1))
            yield True
            return
        hour = datetime.now().strftime("%H:%M")
        owner = f"{OWNER_PREFIX}{hour} pid={identity['pid']} depuis={identity['started']} id={identity['id']}"
        write_atomic(path, original.replace(line, owner, 1))
        try:
            yield True
        finally:
            current = path.read_text(encoding="utf-8-sig")
            if owner in current.splitlines():
                write_atomic(path, current.replace(owner, FREE, 1))
    finally:
        marker = lock / "owner.json"
        try:
            if json.loads(marker.read_text(encoding="utf-8")) == identity:
                marker.unlink()
                lock.rmdir()
        except FileNotFoundError:
            pass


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


def time_left(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("Échéance du veilleur atteinte. État de référence conservé.")
    return remaining


def campaign_request(api, method, path, deadline, **kwargs):
    while True:
        try:
            response = api.request(method, path, timeout=min(15, time_left(deadline)), **kwargs)
            if response.status_code < 500:
                response.raise_for_status()
                return response.json()
        except httpx.RequestError:
            pass
        print("API indisponible pendant le suivi. Créneau conservé, nouvelle tentative.", flush=True)
        time.sleep(min(5, time_left(deadline)))


def compare(api, catalog, pack, previous, current, models, deadline):
    baseline = snapshot_target(catalog, previous, models)
    candidate = None
    try:
        candidate = snapshot_target(catalog, current, models)
        key = f"veilleur:{pack}:{current['series']}:{current['generation']}"
        payload = {
            "pack": pack, "baseline": baseline.stem, "candidate": candidate.stem,
            "repeats": 1, "no_cache": True, "request_id": key,
        }
        api.get("/health", timeout=min(15, time_left(deadline))).raise_for_status()
        run_id = campaign_request(api, "POST", "/runs", deadline, json=payload)["id"]
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("Identifiant de campagne invalide.")
        print(f"Campagne {run_id} lancée pour {pack}.", flush=True)
        while True:
            run = campaign_request(api, "GET", f"/runs/{run_id}", deadline)
            if run["status"] == "error":
                raise ValueError(f"Campagne {run_id} en erreur. État de référence conservé.")
            if run["status"] == "done":
                print(f"Campagne {run_id} : {run['verdict']['decision']}.", flush=True)
                return
            if run["status"] not in {"queued", "running"}:
                raise ValueError(f"Campagne {run_id} dans un état inattendu. État de référence conservé.")
            time.sleep(min(3, time_left(deadline)))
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


def observe_targets(args, models):
    observations = []
    for spec in args.watch:
        pack, sep, name = spec.partition("=")
        if not sep or not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", part) for part in (pack, name)):
            raise ValueError("Surveillance attendue au format PACK=CIBLE, sans extension.")
        validated = load_target(str(args.catalog / f"{name}.yaml"))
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
        observations.append((spec, pack, target, digest))
    return observations


def load_state(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_state(path, states):
    write_atomic(path, json.dumps(states, ensure_ascii=False, indent=2) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--ca-file")
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--slot", type=Path, required=True)
    parser.add_argument("--watch", action="append", required=True, metavar="PACK=CIBLE")
    parser.add_argument("--deadline-seconds", type=int, default=2700, help="Durée maximale du passage avec créneau (2700 s).")
    parser.add_argument("--stub", action="store_true", help="Recette isolée, sans appel à Ollama.")
    args = parser.parse_args(argv)
    if not 1 <= args.deadline_seconds < LOCK_MAX_AGE:
        parser.error("--deadline-seconds doit être compris entre 1 et 3599.")
    token = os.environ.get("GROUNDTRUTH_API_TOKEN")
    if not token:
        parser.error("GROUNDTRUTH_API_TOKEN est requis.")
    try:
        base_url = local_url(args.api, tls=not args.stub)
        verify = ssl.create_default_context(cafile=args.ca_file) if args.ca_file else True
        args.state.parent.mkdir(parents=True, exist_ok=True)
        models = {}
        if not args.stub:
            response = httpx.get(local_url(args.ollama) + "/api/tags", trust_env=False, timeout=5)
            response.raise_for_status()
            models = {item["name"]: item["digest"] for item in response.json()["models"]}
        observations = observe_targets(args, models)
        states = load_state(args.state)
        changed = any(
            spec in states and states[spec]["fingerprint"] != fingerprint(target, digest)
            for spec, _, target, digest in observations
        )
        if not changed:
            initial = {spec: tick({}, target, digest, None)
                       for spec, _, target, digest in observations if spec not in states}
            if initial:
                save_state(args.state, {**states, **initial})
            if any(orphan_owner(line) for line in args.slot.read_text(encoding="utf-8-sig").splitlines()):
                with lease(args.slot, reserve=False):
                    pass
            return 0

        with lease(args.slot) as reserved:
            if not reserved:
                print("Créneau occupé. Nouvelle tentative à la prochaine exécution.")
                return 0
            deadline = time.monotonic() + args.deadline_seconds
            states = load_state(args.state)
            with httpx.Client(base_url=base_url, transport=LoopbackTransport(verify=verify),
                              trust_env=False, timeout=15,
                              headers={"Authorization": f"Bearer {token}"}) as api:
                for spec, pack, target, digest in observations:
                    old = states.get(spec, {})
                    version = tick(
                        old, target, digest,
                        lambda previous, current: compare(api, args.catalog, pack, previous, current, models, deadline),
                    )
                    if version is not old:
                        states[spec] = version
                        save_state(args.state, states)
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
