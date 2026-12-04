import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from snakemath import application as app
from snakemath.core.attempts import Event
from snakemath.core.graph import Derivation
from snakemath.core.wire import encode, sha256
from snakemath.packet import publish_new


ROOT = Path(__file__).resolve().parents[1]


def cli(path, *args):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run(
        [sys.executable, "-m", "snakemath.cli", "-m", str(path), *map(str, args)],
        env=env,
        cwd=path.parent,
        capture_output=True,
    )


def answer(path, *args):
    run = cli(path, *args)
    assert run.returncode == 0, run.stderr.decode()
    return json.loads(run.stdout)


@pytest.fixture
def project(tmp_path):
    path = tmp_path / "Mathfile.yaml"
    answer(path, "init")
    return path


def test_real_cli_all_operations_and_authority(project, tmp_path):
    cfg = yaml.safe_load(project.read_bytes())
    f = app.load_campaign(project).targets[0][1]
    proof = Derivation(
        f, (), (), "reviewed_argument", sha256(b"explicit local proof reference")
    )
    evidence = b"explicit local proof reference"
    (tmp_path / "proof.txt").write_bytes(evidence)
    cfg["derivations"] = [asdict(proof)]
    cfg["members"] = {"proof.txt": {"bytes": len(evidence), "sha256": proof.evidence}}
    project.write_text(yaml.safe_dump(cfg))
    val = answer(project, "validate")
    assert not answer(project, "assess")["claims"][0]["grounded"]
    auth = tmp_path / "auth.json"
    auth.write_bytes(
        encode(
            {
                "schema": "snakemath/admissions-v1",
                "campaign_sha256": val["campaign_sha256"],
                "admitted": [proof.identity],
            }
        )
    )
    assert answer(project, "assess", "--admissions", auth)["claims"][0]["grounded"]
    selected = app.load_campaign(project)
    (tmp_path / "proof.txt").write_bytes(b"changed")
    bad = app.assessment(selected, frozenset({proof.identity}))
    assert bad["blocked"][proof.identity] == "EVIDENCE_INVALID"
    (tmp_path / "proof.txt").unlink()
    assert (
        app.assessment(selected, frozenset({proof.identity}))["blocked"][proof.identity]
        == "EVIDENCE_MISSING"
    )
    (tmp_path / "proof.txt").write_bytes(evidence)
    unadmitted_zip, admitted_zip = tmp_path / "open.zip", tmp_path / "reviewed.zip"
    answer(project, "packet", "export", unadmitted_zip)
    answer(project, "packet", "export", admitted_zip, "--admissions", auth)
    assert unadmitted_zip.read_bytes() != admitted_zip.read_bytes()
    assert cli(project, "packet", "verify", admitted_zip).returncode == 1
    assert answer(project, "packet", "verify", admitted_zip, "--admissions", auth)
    status = answer(project, "plan")
    assert status["dispatch"] == "NOT_REQUESTED"
    assert status["lanes"][0]["stop"] is None
    journal = tmp_path / "attempts.sqlite"
    assert answer(project, "status", "--journal", journal)["recorded_events"] == 0
    assert not journal.exists()
    msg = tmp_path / "event.json"

    def event(key, action, seconds=0):
        return {
            "schema": "snakemath/attempt-event-v1",
            "campaign_sha256": val["campaign_sha256"],
            "event": asdict(Event(key, "example", f.revision, "run", action, seconds)),
        }

    msg.write_bytes(encode(event("1", "reserve", 60)))
    assert (
        cli(
            project, "ingest", "--event", msg, "--journal", tmp_path / "parallel.sqlite"
        ).returncode
        == 1
    )
    for _ in range(2):
        assert (
            answer(project, "ingest", "--event", msg, "--journal", journal)[
                "recorded_events"
            ]
            == 1
        )
    msg.write_bytes(encode(event("2", "qualified")))
    assert (
        answer(project, "ingest", "--event", msg, "--journal", journal)[
            "recorded_events"
        ]
        == 2
    )
    assert (
        answer(project, "status", "--journal", journal)["lanes"][0]["stop"]
        == "ATTEMPT_BUDGET"
    )
    assert answer(project, "plan")["attempts"][0]["state"] == "reported"
    assert not answer(project, "assess")["claims"][0]["grounded"]
    wrong = event("3", "failed")
    wrong["campaign_sha256"] = "0" * 64
    msg.write_bytes(encode(wrong))
    assert cli(project, "ingest", "--event", msg, "--journal", journal).returncode == 1
    assert answer(project, "status", "--journal", journal)["recorded_events"] == 2
    cfg["campaign"] = "revised"
    project.write_text(yaml.safe_dump(cfg))
    assert cli(project, "status", "--journal", journal).returncode == 1
    assert cli(project, "assess", "--admissions", auth).returncode == 1


def test_archive_reproducible_offline_and_tamper_detection(project, tmp_path):
    blob = b"finite result\n"
    (tmp_path / "result.txt").write_bytes(blob)
    cfg = yaml.safe_load(project.read_bytes())
    cfg["members"] = {"result.txt": {"bytes": len(blob), "sha256": sha256(blob)}}
    project.write_text(yaml.safe_dump(cfg))
    arch = tmp_path / "result.zip"
    sig = answer(project, "packet", "export", arch)
    frozen = arch.read_bytes()
    with zipfile.ZipFile(io.BytesIO(frozen)) as z:
        assert z.read("result.txt") == blob
        assert json.loads(z.read("packet.json"))["owner_acceptance"] == "NOT_REQUESTED"
    assert (
        sig["archive_sha256"]
        == answer(project, "packet", "verify", arch)["archive_sha256"]
    )
    assert answer(project, "packet", "export", arch)["archive_sha256"] == sha256(frozen)
    arch.write_bytes(frozen + b"extra")
    assert cli(project, "packet", "verify", arch).returncode == 1
    assert cli(project, "packet", "export", arch).returncode == 1
    assert arch.read_bytes() == frozen + b"extra"
    (tmp_path / "result.txt").write_bytes(b"false result\n")
    assert cli(project, "validate").returncode == 1


def test_yaml_and_path_controls(project, tmp_path):
    raw = project.read_bytes()
    for bad in (
        raw + b"campaign: duplicate\n",
        raw.replace(b"claims:", b"claims: &refs").replace(
            b"members: {}", b"members: *refs"
        ),
    ):
        project.write_bytes(bad)
        assert cli(project, "validate").returncode == 1
    project.write_bytes(raw)
    (tmp_path / "real").write_text("x")
    (tmp_path / "alias").symlink_to(tmp_path / "real")
    (tmp_path / "dirlink").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "hard").hardlink_to(tmp_path / "real")
    cfg = yaml.safe_load(raw)
    for member in (
        "../real",
        "/real",
        "dirlink/real",
        "alias",
        "hard",
        "packet.json",
        ".git/config",
        "a\\b",
    ):
        cfg["members"] = {member: {"bytes": 1, "sha256": sha256(b"x")}}
        project.write_text(yaml.safe_dump(cfg))
        assert cli(project, "validate").returncode == 1, member


def test_failed_event_insert_bound_and_idempotent_concurrent_updates(project, tmp_path):
    c = app.load_campaign(project)
    rev = c.revisions["example"]
    j = tmp_path / "journal"
    first = Event("e", "example", rev, "a", "reserve", 30)
    with ThreadPoolExecutor(max_workers=8) as pool:
        histories = list(pool.map(lambda _: app.journal(c, j, first), range(24)))
    assert histories == [(first,)] * 24
    with pytest.raises(ValueError):
        app.journal(c, j, Event("f", "example", rev, "b", "reserve", 30))
    assert app.journal(c, j) == (first,)
    foreign = tmp_path / "other.db"
    with sqlite3.connect(foreign) as conn:
        conn.execute("CREATE TABLE unrelated (x INTEGER)")
    with pytest.raises(ValueError):
        app.journal(c, foreign, first)
    with sqlite3.connect(foreign) as conn:
        assert conn.execute("SELECT name FROM sqlite_master").fetchall() == [
            ("unrelated",)
        ]
    out = tmp_path / "shared.zip"
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: publish_new(out, b"same"), range(24)))
    assert out.read_bytes() == b"same"


def test_reserved_directory_prefix_and_empty_failed_first_write(project, tmp_path):
    d = tmp_path / "packet.json"
    d.mkdir()
    (d / "note").write_bytes(b"x")
    cfg = yaml.safe_load(project.read_bytes())
    cfg["members"] = {"packet.json/note": {"bytes": 1, "sha256": sha256(b"x")}}
    project.write_text(yaml.safe_dump(cfg))
    assert cli(project, "validate").returncode == 1
    c = app.load_campaign(project)
    journal = tmp_path / "empty.db"
    with pytest.raises(ValueError):
        app.journal(
            c, journal, Event("e", "example", c.revisions["example"], "a", "qualified")
        )
    assert app.journal(c, journal) == ()
    assert (
        len(
            app.journal(
                c,
                journal,
                Event("r", "example", c.revisions["example"], "a", "reserve", 2),
            )
        )
        == 1
    )


def test_process_exit_after_exclusive_publication_recovers(tmp_path):
    target = tmp_path / "Mathfile.yaml"
    script = """import os,sys
from pathlib import Path
from snakemath.application import init
link=os.link
def stop_after_publication(*args,**kwargs):
    link(*args,**kwargs)
    os._exit(77)
os.link=stop_after_publication
init(Path(sys.argv[1]))"""
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    run = subprocess.run([sys.executable, "-c", script, str(target)], env=env)
    assert run.returncode == 77 and target.stat().st_nlink == 2
    assert answer(target, "init")["claims"] == 1
    assert answer(target, "validate")["verified_packet_members"] == 1
    (tmp_path / "external-alias").hardlink_to(target)
    assert cli(target, "validate").returncode == 1


def test_assessment_identifies_the_selected_policy(project):
    c = app.load_campaign(project)
    first = app.assessment(c)
    other = app.assessment(c, frozenset({sha256(b"unrelated reviewed derivation")}))
    assert first["claims"] == other["claims"]
    assert first["admission_policy_sha256"] != other["admission_policy_sha256"]
