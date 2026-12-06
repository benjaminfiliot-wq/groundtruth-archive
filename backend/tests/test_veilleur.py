"""Tests de contrat du veilleur, sans lancement réel de campagne."""

from unittest.mock import Mock
import json
import os
import time

import httpx
import pytest
import yaml

from groundtruth import veilleur
from groundtruth.veilleur import MODEL, fingerprint, lease, snapshot_target, tick


DIGEST = "sha256:" + "a" * 64
OTHER_DIGEST = "sha256:" + "b" * 64


@pytest.fixture
def target():
    return {
        "name": "veilleur-test",
        "provider": "stub",
        "system_prompt": "Réponds en texte.",
    }


@pytest.fixture(params=["consigne", "digest", "consigne-et-digest"])
def changed_version(request, target):
    new_target = dict(target)
    if request.param != "digest":
        new_target["system_prompt"] = "Réponds en JSON."
    new_digest = OTHER_DIGEST if request.param != "consigne" else DIGEST
    return new_target, new_digest


def test_fingerprint_is_stable_for_equivalent_targets(target):
    reordered_target = dict(reversed(target.items()))
    value = fingerprint(target, DIGEST)

    assert isinstance(value, str)
    assert fingerprint(reordered_target, DIGEST) == value


def test_fingerprint_changes_with_version(target, changed_version):
    new_target, new_digest = changed_version

    assert fingerprint(new_target, new_digest) != fingerprint(target, DIGEST)


def test_first_tick_initializes_state_without_launch(target):
    launch = Mock()

    state = tick({}, target, DIGEST, launch)

    assert isinstance(state, dict)
    launch.assert_not_called()


def test_tick_does_not_launch_for_identical_configuration(target):
    launch = Mock()
    state = tick({}, target, DIGEST, launch)

    tick(state, dict(reversed(target.items())), DIGEST, launch)

    launch.assert_not_called()


def test_tick_launches_once_per_change_with_previous_and_current_versions(
    target, changed_version
):
    new_target, new_digest = changed_version
    launch = Mock()
    state = tick({}, target, DIGEST, launch)

    state = tick(state, new_target, new_digest, launch)

    assert isinstance(state, dict)
    launch.assert_called_once()
    old_version, new_version = launch.call_args.args
    assert launch.call_args.kwargs == {}
    assert isinstance(old_version, dict)
    assert isinstance(new_version, dict)
    assert old_version["target"] == target
    assert old_version["digest"] == DIGEST
    assert new_version["target"] == new_target
    assert new_version["digest"] == new_digest

    tick(state, dict(new_target), new_digest, launch)
    launch.assert_called_once()


def test_new_generation_when_version_cycles(target):
    launch = Mock()
    initial = tick({}, target, DIGEST, launch)
    first = tick(initial, target, OTHER_DIGEST, launch)
    back = tick(first, target, DIGEST, launch)
    again = tick(back, target, OTHER_DIGEST, launch)
    assert first["fingerprint"] == again["fingerprint"]
    assert first["series"] == again["series"]
    assert first["generation"] != again["generation"]
    assert launch.call_count == 3


def test_historical_digest_uses_available_alias(tmp_path):
    target = {"name": "historique", "provider": "ollama", "model": MODEL}
    old_version = tick({}, target, DIGEST, Mock())
    with pytest.raises(ValueError, match="Digest historique introuvable"):
        snapshot_target(tmp_path, old_version, {MODEL: OTHER_DIGEST})
    path = snapshot_target(tmp_path, old_version, {MODEL: OTHER_DIGEST, "k2-archive": DIGEST})
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["model"] == "k2-archive"
    assert old_version["target"]["model"] == MODEL


def test_lease_respects_existing_owner_and_releases_after_error(tmp_path):
    slot = tmp_path / "creneau.md"
    slot.write_text("Détenteur : autre recette\n", encoding="utf-8")
    with lease(slot) as acquired:
        assert not acquired
    assert slot.read_text(encoding="utf-8") == "Détenteur : autre recette\n"
    slot.write_text("Détenteur : libre\n", encoding="utf-8")
    with pytest.raises(RuntimeError), lease(slot) as acquired:
        assert acquired
        assert "veilleur Groundtruth" in slot.read_text(encoding="utf-8")
        raise RuntimeError("essai")
    assert slot.read_text(encoding="utf-8") == "Détenteur : libre\n"


@pytest.mark.parametrize("old_pid", [True, False], ids=["PID-disparu", "délai-dépassé"])
def test_lease_recovers_abandoned_lock_and_owner(tmp_path, monkeypatch, old_pid):
    slot = tmp_path / "creneau.md"
    lock = slot.with_suffix(".md.veilleur")
    lock.mkdir()
    pid = 123456 if old_pid else os.getpid()
    started = int(time.time()) - (0 if old_pid else 3700)
    if old_pid:
        monkeypatch.setattr(veilleur, "pid_is_running", lambda candidate: candidate != pid)
    (lock / "owner.json").write_text(json.dumps({"pid": pid, "started": started, "id": "abc"}), encoding="utf-8")
    slot.write_text(f"{veilleur.OWNER_PREFIX}10:00 pid={pid} depuis={started} id=abc\n", encoding="utf-8")
    with lease(slot) as acquired:
        assert acquired
        assert f"pid={os.getpid()}" in slot.read_text(encoding="utf-8")
    assert not lock.exists()
    assert slot.read_text(encoding="utf-8") == "Détenteur : libre\n"


def test_unchanged_target_does_not_write_slot(tmp_path, monkeypatch, target):
    monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "fixture")
    slot = tmp_path / "creneau.md"
    slot.write_text("Détenteur : libre\n", encoding="utf-8")
    (tmp_path / "cible.yaml").write_text(yaml.safe_dump(target), encoding="utf-8")
    args = [
        "--stub", "--api", "http://127.0.0.1:1", "--catalog", str(tmp_path),
        "--state", str(tmp_path / "state.json"), "--slot", str(slot), "--watch", "support-rag=cible",
    ]
    initial = slot.stat().st_mtime_ns
    assert veilleur.main(args) == 0
    assert veilleur.main(args) == 0
    assert slot.stat().st_mtime_ns == initial
    assert slot.read_text(encoding="utf-8") == "Détenteur : libre\n"
    assert not slot.with_suffix(".md.veilleur").exists()


def test_campaign_retries_stop_at_deadline(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(veilleur.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(veilleur.time, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    api = Mock()
    api.request.side_effect = httpx.ConnectError("fixture")
    with pytest.raises(ValueError, match="Échéance"):
        veilleur.campaign_request(api, "GET", "/runs/fixture", deadline=8)
    assert now[0] == 8
    assert [call.kwargs["timeout"] for call in api.request.call_args_list] == [8, 3]


def test_unexpected_status_stops_without_promoting_reference(tmp_path, target):
    old = tick({}, target, DIGEST, None)
    updated = {**target, "system_prompt": "Nouvelle consigne."}
    run_id = "1" * 32

    def respond(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={})
        if request.method == "POST":
            return httpx.Response(200, json={"id": run_id})
        return httpx.Response(200, json={"status": "cancelled"})

    with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(respond)) as api:
        with pytest.raises(ValueError, match="état inattendu"):
            tick(old, updated, DIGEST,
                 lambda previous, current: veilleur.compare(
                     api, tmp_path, "support-rag", previous, current, {}, time.monotonic() + 10,
                 ))
    assert old["target"] == target
    assert not list(tmp_path.iterdir())


def test_campaign_retries_stop_at_deadline_on_5xx(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(veilleur.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(veilleur.time, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    api = Mock()
    api.request.return_value = httpx.Response(503, request=httpx.Request("GET", "http://127.0.0.1/runs/fixture"))
    with pytest.raises(ValueError, match="Échéance"):
        veilleur.campaign_request(api, "GET", "/runs/fixture", deadline=6)
    assert now[0] == 6
    assert [call.kwargs["timeout"] for call in api.request.call_args_list] == [6, 1]


def test_main_releases_slot_and_keeps_state_on_deadline(tmp_path, monkeypatch, target):
    monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "fixture")
    now = [0.0]
    monkeypatch.setattr(veilleur.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(veilleur.time, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))

    slot = tmp_path / "creneau.md"
    slot.write_text("Détenteur : libre\n", encoding="utf-8")
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    target_path = catalog / "cible.yaml"
    target_path.write_text(yaml.safe_dump(target), encoding="utf-8")
    state_path = tmp_path / "state.json"
    args = [
        "--stub", "--api", "http://127.0.0.1:1", "--catalog", str(catalog),
        "--state", str(state_path), "--slot", str(slot),
        "--watch", "support-rag=cible", "--deadline-seconds", "4",
    ]
    assert veilleur.main(args) == 0
    initial_state = state_path.read_text(encoding="utf-8")

    updated = {**target, "system_prompt": "Nouvelle consigne."}
    target_path.write_text(yaml.safe_dump(updated), encoding="utf-8")

    run_id = "2" * 32

    def respond(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={})
        if request.method == "POST":
            return httpx.Response(200, json={"id": run_id})
        return httpx.Response(200, json={"status": "running"})

    real_client = httpx.Client
    monkeypatch.setattr(
        veilleur.httpx, "Client",
        lambda **kwargs: real_client(base_url=kwargs["base_url"], transport=httpx.MockTransport(respond)),
    )
    assert veilleur.main(args) == 1
    assert slot.read_text(encoding="utf-8") == "Détenteur : libre\n"
    assert not slot.with_suffix(".md.veilleur").exists()
    assert state_path.read_text(encoding="utf-8") == initial_state
    assert [p.name for p in catalog.iterdir()] == ["cible.yaml"]


def test_unchanged_target_recovers_orphan_owner_line(tmp_path, monkeypatch, target):
    monkeypatch.setenv("GROUNDTRUTH_API_TOKEN", "fixture")
    slot = tmp_path / "creneau.md"
    slot.write_text("Détenteur : libre\n", encoding="utf-8")
    (tmp_path / "cible.yaml").write_text(yaml.safe_dump(target), encoding="utf-8")
    args = [
        "--stub", "--api", "http://127.0.0.1:1", "--catalog", str(tmp_path),
        "--state", str(tmp_path / "state.json"), "--slot", str(slot), "--watch", "support-rag=cible",
    ]
    assert veilleur.main(args) == 0
    slot.write_text(f"{veilleur.OWNER_PREFIX}16:42\n", encoding="utf-8")
    assert veilleur.main(args) == 0
    assert slot.read_text(encoding="utf-8") == "Détenteur : libre\n"
    assert not slot.with_suffix(".md.veilleur").exists()


def test_pid_is_running_current_and_invalid():
    assert veilleur.pid_is_running(os.getpid())
    assert not veilleur.pid_is_running(0)
