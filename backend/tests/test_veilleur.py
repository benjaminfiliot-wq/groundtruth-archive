"""Tests de contrat du veilleur, sans lancement réel de campagne."""

from unittest.mock import Mock

import pytest
import yaml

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
