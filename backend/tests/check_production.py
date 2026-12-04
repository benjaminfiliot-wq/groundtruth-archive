"""Vérification HTTP sur une base Postgres jetable et vide."""

import asyncio
import os
import shutil
import socket
import subprocess
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter

import httpx
from prometheus_client.parser import text_string_to_metric_families

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REQUEST = {"pack": "fictif", "baseline": "baseline", "candidate": "candidate", "repeats": 1}


class ModelServer(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Model)
        self.release = Event()
        self.received = Event()


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.set()
        if not self.server.release.wait(25):
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"message":{"content":"{}"}}')


@contextmanager
def api_process(root, port, log, env):
    with log.open("ab") as output:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "groundtruth.api:app", "--port", str(port),
             "--no-access-log"], cwd=root, env=env, stdout=output, stderr=output,
        )
        try:
            yield process
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)


async def get(client, path):
    response = await client.get(path)
    response.raise_for_status()
    return response


async def wait_api(client):
    async with asyncio.timeout(30):
        while True:
            try:
                return await get(client, "/health")
            except httpx.TransportError:
                await asyncio.sleep(.1)


async def submit(client, **values):
    response = await client.post("/runs", json={**REQUEST, **values})
    response.raise_for_status()
    body = response.json()
    assert body["status"] == "queued" and not body["duplicate"], body
    return body["id"]


async def wait_run(client, run_id, statuses):
    async with asyncio.timeout(30):
        while True:
            run = (await get(client, f"/runs/{run_id}")).json()
            if run["status"] in statuses:
                return run
            await asyncio.sleep(.04)


async def read_during_load(client, stopped):
    count = 0
    while not stopped.is_set() or count == 0:
        for path in ("/runs?limit=20", "/reviews/queue?limit=10", "/metrics"):
            await get(client, path)
            count += 1
        await asyncio.sleep(.02)
    return count


async def load(client):
    start = perf_counter()
    stopped = asyncio.Event()
    async with asyncio.TaskGroup() as group:
        readers = [group.create_task(read_during_load(client, stopped)) for _ in range(4)]
        try:
            ids = await asyncio.gather(*(submit(client, request_id=f"charge-{i}") for i in range(20)))
            assert len(set(ids)) == 20
            async with asyncio.timeout(60):
                while True:
                    rows = (await get(client, "/runs?status=done,error&limit=20")).json()
                    if len(rows) == 20:
                        break
                    await asyncio.sleep(.2)
            assert {run["id"] for run in rows} == set(ids)
            assert all(run["status"] == "done" and run["decision"] == "BLOCK" for run in rows)
        finally:
            stopped.set()
    samples = [sample for metric in text_string_to_metric_families((await get(client, "/metrics")).text)
               for sample in metric.samples]

    def value(name, **labels):
        return next(sample.value for sample in samples if sample.name == name and sample.labels == labels)

    assert value("groundtruth_decisions_total", decision="BLOCK") == 20
    assert value("groundtruth_campaign_seconds_count", pack="fictif", target="Veille fictive") == 20
    assert value("groundtruth_queue_runs", status="queued") == value("groundtruth_queue_runs", status="running") == 0
    print(f"Charge : 20 BLOCK, {sum(reader.result() for reader in readers)} lectures concurrentes, "
          f"{perf_counter() - start:.2f} s, compteurs vérifiés")


async def check(root, log, model):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    env = {**os.environ, "GROUNDTRUTH_DATABASE_URL": os.environ["GROUNDTRUTH_TEST_POSTGRES_URL"],
           "GROUNDTRUTH_VECTOR_BACKEND": "memory", "OLLAMA_BASE_URL": "http://127.0.0.1:1",
           "GROUNDTRUTH_AGENTS": "off", "GROUNDTRUTH_MODEL_TIMEOUT": "20"}
    for key in ("GROUNDTRUTH_WEBHOOKS", "OTEL_EXPORTER_OTLP_ENDPOINT", "GROUNDTRUTH_API_TOKEN"):
        env.pop(key, None)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
        with api_process(root, port, log, env) as first:
            await wait_api(client)
            assert (await get(client, "/runs")).json() == []
            await load(client)
            running = await submit(client, candidate="lent", no_cache=True)
            await wait_run(client, running, {"running"})
            assert await asyncio.to_thread(model.received.wait, 5)
            queued = await submit(client, candidate="lent", no_cache=True)
            assert (await get(client, f"/runs/{queued}")).json()["status"] == "queued"
            print(f"Arrêt forcé : PID {first.pid}, running={running}, queued={queued}")

        model.release.set()
        with api_process(root, port, log, env) as second:
            await wait_api(client)
            orphan = await wait_run(client, running, {"error"})
            assert orphan["finished_at"] and "redémarrage" in orphan["failure_reason"]
            resumed = await wait_run(client, queued, {"done", "error"})
            assert resumed["status"] == "done" and resumed["verdict"]
            assert len((await get(client, "/runs")).json()) == 22
            print(f"Reprise : PID {second.pid}, running → error, queued → done, 22 campagnes conservées")


def main():
    with TemporaryDirectory(prefix="gt-prod-http-") as directory:
        root = Path(directory)
        shutil.copytree(FIXTURES / "pack", root / "packs" / "fictif")
        targets = root / "targets"
        targets.mkdir()
        for name in ("baseline.yaml", "candidate.yaml"):
            shutil.copyfile(FIXTURES / name, targets / name)
        log = root / "api.log"
        with ModelServer() as model:
            (targets / "lent.yaml").write_text(
                f"name: lent\nprovider: ollama\nmodel: fictif\nbase_url: http://127.0.0.1:{model.server_port}\n",
                encoding="utf-8",
            )
            server = Thread(target=model.serve_forever)
            server.start()
            try:
                asyncio.run(check(root, log, model))
                lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
                completed = [line for line in lines if '"event": "run_completed"' in line]
                assert len(completed) == 21
                print(completed[-1])
            except Exception:
                print(log.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
                raise
            finally:
                model.release.set()
                model.shutdown()
                server.join()


if __name__ == "__main__":
    main()
