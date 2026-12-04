import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from groundtruth import audit_donnees as audit
from groundtruth.api import create_app
from groundtruth.cli import main
from groundtruth.models import InvalidDefinition, load_pack, load_target

from conftest import FIXTURES

ROOT = Path(__file__).resolve().parents[2]


def rows(dataset, split, *texts, field="text"):
    return [{"dataset": dataset, "split": split, "id": f"{split}-{index}", "field": field, "text": text}
            for index, text in enumerate(texts)]


# --- audit : le dépôt réel -------------------------------------------------------------------

def test_audit_du_depot_sans_anomalie_bloquante():
    report = audit.run(ROOT)
    assert report["blocking"] == []
    assert set(report["packs"]) == {"artisans-btp", "clinique-esthetique", "industrie-logistique", "support-rag"}
    assert report["pii"]["email_domains"] and all(
        domain.endswith(".invalid") for domain in report["pii"]["email_domains"])
    assert report["duplicates"]["counts"]["pack_cases"] == 131


def test_audit_en_ligne_de_commande(tmp_path, capsys):
    out = tmp_path / "audit.json"
    assert audit.main(["--root", str(ROOT), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["blocking"] == []
    assert json.loads(capsys.readouterr().out)["bloquantes"] == 0


def test_echantillon_reproductible_et_stratifie():
    packs = audit.audit_packs(ROOT)["packs"]
    first, second = audit.sample_labels(packs), audit.sample_labels(packs)
    assert first == second
    assert first != audit.sample_labels(packs, seed=1)
    for pack_id, pack in packs.items():
        chosen = [row for row in first if row["pack"] == pack_id]
        assert {row["task"] for row in chosen} == {task.id for task in pack.tasks}
        assert len({row["id"] for row in chosen}) == len(chosen)


# --- audit : détecteurs ------------------------------------------------------------------------

@pytest.mark.parametrize(("text", "kind"), [
    ("Écrire à marie@gmail.com", "email_reel"),
    ("Appelez le 06 12 34 56 78", "telephone"),
    ("Appelez le +33 6 12 34 56 78", "telephone"),
    ("IBAN FR76 3000 6000 0112 3456 7890 189", "iban"),
    ("Carte 4111 1111 1111 1111", "carte_bancaire"),
    ("Dossier 1 85 05 78 006 084 36", "securite_sociale"),
    ("Livraison au 12 rue des Lilas", "adresse"),
    ("Siège : 75011 Paris", "adresse_code_postal"),
    ("Patiente Camille ce matin", "prenom_ou_nom"),
])
def test_detecte_les_donnees_personnelles(text, kind):
    assert kind in {item["kind"] for item in audit.scan_text(text)}


@pytest.mark.parametrize("text", [
    "Écrire à atelier-test@example.invalid", "Contact : fiche@exemple.invalid.", "Livraison le 2027-02-03",
    "Facture F-88213 du lot 7", "Le lot Ambre contient 4 pièces", "Plafond de 250 unités, 3,5 points",
])
def test_ignore_les_donnees_fictives(text):
    assert audit.scan_text(text) == []


def test_iban_et_luhn_exigent_une_somme_de_controle_valide():
    assert audit.iban_valid("FR7630006000011234567890189")
    assert not audit.iban_valid("FR7630006000011234567890188")
    assert audit.luhn("4111111111111111") and not audit.luhn("4111111111111112")


# --- audit : doublons et fuites ---------------------------------------------------------------

def test_doublon_normalise_dans_un_jeu():
    found = audit.find_duplicates({"pack:x": rows("pack:x", "-", "Fuite d’eau !", "fuite d'eau", "autre")})
    assert len(found["duplicates"]) == 1 and found["leaks"] == []


def test_fuite_entre_calibration_et_validation():
    data = {"k2:j": rows("k2:j", "calibration", "Un texte unique", "Deuxième") + rows(
        "k2:j", "validation", "UN  texte unique !", "Troisième")}
    found = audit.find_duplicates(data)
    assert len(found["leaks"]) == 1 and found["duplicates"] == []


def test_texte_partage_entre_deux_jeux():
    found = audit.find_duplicates({
        "pack:a": rows("pack:a", "-", "Même demande ici"), "pack:b": rows("pack:b", "-", "même demande ici")})
    assert [item["dataset"] for item in found["duplicates"]] == ["entre jeux"]


def test_quasi_doublon_signale_sans_bloquer():
    long = "le client demande un devis pour la rénovation complète de la salle de bain étage"
    data = {"k2:j": rows("k2:j", "calibration", long) + rows("k2:j", "validation", long + " demain")}
    found = audit.find_duplicates(data, near=0.9)
    assert found["leaks"] == [] and len(found["near_duplicates"]) == 1


def test_scenario_partage_entre_partitions_embed_guard():
    data = {"embed_guard": rows("embed_guard", "calibration", "plomberie", field="scenario") + rows(
        "embed_guard", "validation", "plomberie", field="scenario")}
    assert len(audit.find_duplicates(data)["leaks"]) == 1


def test_audit_signale_un_pack_dont_l_id_differe_du_dossier(tmp_path):
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "autre-nom")
    result = audit.audit_packs(tmp_path)
    assert result["packs"].keys() == {"autre-nom"}
    assert "différent du dossier" in result["problems"][0]["detail"]


# --- packs et cibles invalides : schéma, chargement ---------------------------------------------

def make_pack(tmp_path, append=""):
    pack = tmp_path / "pack"
    shutil.copytree(FIXTURES / "pack", pack)
    path = pack / "pack.yaml"
    path.write_text(path.read_text(encoding="utf-8-sig") + append, encoding="utf-8")
    return pack


def test_schema_version_absente_vaut_1_et_inconnue_est_refusee(tmp_path):
    assert load_pack(FIXTURES / "pack").schema_version == 1
    for value in ("2", "0", '"1"', "true"):
        pack = tmp_path / value.strip('"')
        shutil.copytree(FIXTURES / "pack", pack)
        with (pack / "pack.yaml").open("a", encoding="utf-8") as file:
            file.write(f"\nschema_version: {value}\n")
        with pytest.raises(InvalidDefinition, match="schema_version"):
            load_pack(pack)


def test_cle_inconnue_dans_un_pack_est_refusee(tmp_path):
    pack = make_pack(tmp_path, append="\nthresold: {alpha: 0.01}\n")
    with pytest.raises(InvalidDefinition, match="thresold"):
        load_pack(pack)


def test_cle_inconnue_dans_un_cas_ou_une_cible_est_refusee(tmp_path):
    pack = make_pack(tmp_path)
    case = pack / "cases" / "01.yaml"
    case.write_text(case.read_text(encoding="utf-8") + "\n  critcal: true\n", encoding="utf-8")
    with pytest.raises(InvalidDefinition):
        load_pack(pack)
    target = tmp_path / "cible.yaml"
    target.write_text("name: x\nprovider: stub\nsystem_promt: oups\n", encoding="utf-8")
    with pytest.raises(InvalidDefinition, match="system_promt"):
        load_target(str(target))


def test_yaml_casse_et_fichiers_ignores_sont_refuses(tmp_path):
    pack = make_pack(tmp_path)
    (pack / "pack.yaml").write_text("id: [pas fermé\n", encoding="utf-8")
    with pytest.raises(InvalidDefinition, match="YAML invalide"):
        load_pack(pack)
    pack = make_pack(tmp_path / "deux")
    (pack / "cases" / "extra.yml").write_text("- id: x\n", encoding="utf-8")
    with pytest.raises(InvalidDefinition, match="seuls les fichiers .yaml"):
        load_pack(pack)


def test_le_message_d_erreur_n_expose_ni_valeurs_ni_chemins(tmp_path):
    target = tmp_path / "cible.yaml"
    target.write_text("name: x\nprovider: secret-fournisseur\n", encoding="utf-8")
    with pytest.raises(InvalidDefinition) as caught:
        load_target(str(target))
    assert "secret-fournisseur" not in str(caught.value) and str(tmp_path) not in str(caught.value)


# --- packs et cibles invalides : API ----------------------------------------------------------

@pytest.fixture
def catalogue(tmp_path):
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "fictif")
    shutil.copytree(FIXTURES / "pack", tmp_path / "packs" / "casse")
    (tmp_path / "packs" / "casse" / "pack.yaml").write_text("id: casse\nname: C\nlanguage: fr\nschema_version: 9\n",
                                                           encoding="utf-8")
    targets = tmp_path / "targets"
    targets.mkdir()
    for name in ("baseline.yaml", "candidate.yaml"):
        shutil.copyfile(FIXTURES / name, targets / name)
    (targets / "mauvaise.yaml").write_text("name: m\nprovider: ollama\n", encoding="utf-8")
    (targets / "illisible.yaml").write_text("name: [oups\n", encoding="utf-8")
    return tmp_path


def test_api_refuse_un_pack_invalide_avec_422_et_message(catalogue):
    with TestClient(create_app(catalogue, catalogue / "gt.db")) as client:
        reponse = client.get("/packs/casse")
        assert reponse.status_code == 422 and "schema_version 9 non pris en charge" in reponse.json()["detail"]
        body = {"pack": "casse", "baseline": "baseline.yaml", "candidate": "candidate.yaml", "repeats": 1}
        reponse = client.post("/runs", json=body)
        assert reponse.status_code == 422 and "Pack casse invalide" in reponse.json()["detail"]
        assert client.post("/benchmarks", json={"pack": "casse", "target": "baseline.yaml"}).status_code == 422
        assert client.post("/packs/casse/proposals").status_code == 422
        assert client.get("/runs").json() == []


def test_api_refuse_une_cible_invalide_avec_422_et_message(catalogue):
    with TestClient(create_app(catalogue, catalogue / "gt.db")) as client:
        for name, fragment in (("mauvaise", "Le modèle est obligatoire"), ("illisible", "YAML invalide")):
            body = {"pack": "fictif", "baseline": "baseline.yaml", "candidate": name, "repeats": 1}
            reponse = client.post("/runs", json=body)
            assert reponse.status_code == 422 and fragment in reponse.json()["detail"], name
            body = {"pack": "fictif", "baseline": name, "candidate": "candidate.yaml", "repeats": 1}
            reponse = client.post("/runs", json=body)
            assert reponse.status_code == 422 and fragment in reponse.json()["detail"], name
        assert client.post("/benchmarks", json={"pack": "fictif", "target": "mauvaise.yaml"}).status_code == 422
        assert client.get("/runs").json() == []


def test_api_cible_git_invalide_et_cibles_inconnues(catalogue):
    subprocess.run(["git", "init", "-q", str(catalogue)], check=True)
    subprocess.run(["git", "-C", str(catalogue), "add", "targets/mauvaise.yaml"], check=True)
    subprocess.run(["git", "-C", str(catalogue), "-c", "user.name=Fictif", "-c", "user.email=git@example.invalid",
                    "commit", "-qm", "Cible fictive"], check=True)
    with TestClient(create_app(catalogue, catalogue / "gt.db")) as client:
        body = {"pack": "fictif", "candidate": "candidate.yaml", "repeats": 1}
        reponse = client.post("/runs", json={**body, "baseline": "git:HEAD:targets/mauvaise.yaml"})
        assert reponse.status_code == 422 and "Le modèle est obligatoire" in reponse.json()["detail"]
        assert client.post("/runs", json={**body, "baseline": "../secret.yaml"}).status_code == 404
        assert client.post("/runs", json={**body, "baseline": "absente.yaml"}).status_code == 404
        assert client.post("/runs", json={"pack": "fictif", "baseline": "baseline.yaml",
                                          "candidate": "candidate.yaml", "repeats": 0}).status_code == 422


def test_les_listes_ignorent_un_pack_ou_une_cible_invalide_sans_tomber(catalogue):
    with TestClient(create_app(catalogue, catalogue / "gt.db")) as client:
        assert [pack["id"] for pack in client.get("/packs").json()] == ["fictif"]
        assert sorted(target["file"] for target in client.get("/targets").json()) == [
            "targets/baseline.yaml", "targets/candidate.yaml"]


# --- packs et cibles invalides : CLI ----------------------------------------------------------

def test_cli_refuse_un_pack_invalide(catalogue, capsys):
    assert main(["validate", str(catalogue / "packs" / "casse")]) == 2
    assert "schema_version 9 non pris en charge" in capsys.readouterr().err
    assert main(["run", "--pack", str(catalogue / "packs" / "casse"), "--target", str(FIXTURES / "baseline.yaml")]) == 2


def test_cli_valide_et_refuse_les_cibles(catalogue, capsys):
    assert main(["validate", str(FIXTURES / "baseline.yaml")]) == 0
    assert "Cible" in capsys.readouterr().out
    for name in ("mauvaise.yaml", "illisible.yaml"):
        assert main(["validate", str(catalogue / "targets" / name)]) == 2
        assert capsys.readouterr().err.startswith("Erreur :")
    pack = str(FIXTURES / "pack")
    assert main(["run", "--pack", pack, "--target", str(catalogue / "targets" / "mauvaise.yaml")]) == 2
    assert main(["compare", "--pack", pack, "--baseline", str(FIXTURES / "baseline.yaml"),
                 "--candidate", str(catalogue / "targets" / "illisible.yaml")]) == 2


def test_cli_depot_reel_valide_packs_et_cibles(capsys):
    for pack in sorted((ROOT / "packs").iterdir()):
        assert main(["validate", str(pack)]) == 0
    for target in sorted((ROOT / "targets").glob("*.yaml")):
        assert main(["validate", str(target)]) == 0
    assert capsys.readouterr().out.count("schéma v1") == 7


def test_audit_est_executable_comme_module(tmp_path):
    result = subprocess.run([sys.executable, "-m", "groundtruth.audit_donnees", "--root", str(ROOT)],
                            capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stderr
