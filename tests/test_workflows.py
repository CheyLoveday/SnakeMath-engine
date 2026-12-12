import json
import os
from pathlib import Path

import pytest
import yaml

from snakemath import application, cli, workflow
from snakemath.core.wire import sha256


def test_discovery_returns_shipped_workflows_without_a_mathfile(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rows = {row["name"]: row for row in workflow.catalogue()["workflows"]}
    assert set(rows) == {"campaign", "round"}
    for name, row in rows.items():
        assert Path(row["snakefile"]).name == name + ".smk"
        assert "rule all:" in Path(row["snakefile"]).read_text()
    assert rows["campaign"]["command"] == "snakemath run"
    assert "--round ROUND" in rows["round"]["command"]


def test_runtime_failure_does_not_require_or_create_a_campaign(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(workflow, "_engine_version", lambda: None)
    assert cli.main(["workflows", "--check"]) == 1
    row = json.loads(capsys.readouterr().out)
    assert row["ready"] is False and row["snakemake_installed"] is None
    assert "found missing" in row["error"]
    assert cli.main(["workflows"]) == 0
    assert not list(tmp_path.iterdir())


def test_output_selection_binds_source_bytes_and_admissions(tmp_path):
    path = tmp_path / "Mathfile.yaml"
    application.init(path)
    c = application.load_campaign(path)
    original = workflow.campaign_selection(c, frozenset())
    assert original != workflow.campaign_selection(c, frozenset({"a" * 64}))
    path.write_bytes(path.read_bytes() + b"# owner annotation\n")
    other = application.load_campaign(path)
    assert c.identity == other.identity
    assert original != workflow.campaign_selection(other, frozenset())


def test_installed_engine_replays_project_and_refuses_conflicting_cache(tmp_path):
    pytest.importorskip("snakemake")
    project = tmp_path / "second project"
    project.mkdir()
    mathfile = project / "Mathfile.yaml"
    application.init(mathfile)
    settings = yaml.safe_load(mathfile.read_bytes())
    statement = b"2 * 3 = 6\n"
    (project / "statement.txt").write_bytes(statement)
    settings["campaign"] = "local-factors"
    settings["members"]["statement.txt"] = {
        "bytes": len(statement),
        "sha256": sha256(statement),
    }
    mathfile.write_text(yaml.safe_dump(settings))
    first = workflow.campaign_run(mathfile, tmp_path / "shared results", None, False)
    working = Path(first["directory"])
    expected = application.packet_bytes(application.load_campaign(mathfile))
    assert (working / "research.zip").read_bytes() == expected
    assert first["outputs"]["research.zip"] == sha256(expected)
    selection = first["selection"]
    assert selection["admissions"]["admitted"] == []
    assert all(row["disposition"] == "OPEN" for row in selection["claims"])
    for name in ("checkpoint", "admissions"):
        frozen = Path(selection[name]["path"])
        assert frozen.parent == working
        assert sha256(frozen.read_bytes()) == selection[name]["sha256"]
    args = cli._parser().parse_args(
        [
            "--mathfile",
            str(mathfile),
            "packet",
            "verify",
            selection["archive"],
            "--checkpoint",
            selection["checkpoint"]["path"],
            "--admissions",
            selection["admissions"]["path"],
        ]
    )
    assert cli.run(args)["selection"] == selection
    assert (
        json.loads((working / "plan.json").read_bytes())["campaign"] == "local-factors"
    )
    assert (
        workflow.campaign_run(mathfile, tmp_path / "shared results", None, False)
        == first
    )
    # Preserve timestamps to ensure the independently checked default rule runs on a warm cache.
    packet = working / "research.zip"
    stat = packet.stat()
    packet.write_bytes(b"changed" + expected[7:])
    os.utime(packet, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    with pytest.raises(ValueError, match="Snakemake exited"):
        workflow.campaign_run(mathfile, tmp_path / "shared results", None, False)
    assert (project / "statement.txt").read_bytes() == statement


def test_existing_selection_directory_alias_rejected_before_output(tmp_path):
    pytest.importorskip("snakemake")
    mathfile = tmp_path / "Mathfile.yaml"
    application.init(mathfile)
    c = application.load_campaign(mathfile)
    results = tmp_path / "results"
    outside = tmp_path / "other project"
    results.mkdir()
    outside.mkdir()
    (results / workflow.campaign_selection(c, frozenset())).symlink_to(
        outside, target_is_directory=True
    )
    with pytest.raises(ValueError, match="symbolic link"):
        workflow.campaign_run(mathfile, results, None, False)
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("linked", ["work", "work/snakemath"])
def test_implicit_results_root_stays_in_project(tmp_path, linked):
    project = tmp_path / "math"
    project.mkdir()
    mathfile = project / "Mathfile.yaml"
    application.init(mathfile)
    outside = tmp_path / "outside"
    outside.mkdir()
    target = project / linked
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="inside the project"):
        workflow.campaign_run(mathfile, None, None, True)
    assert list(outside.iterdir()) == []


def test_cached_engine_log_alias_cannot_write_into_a_second_project(tmp_path):
    pytest.importorskip("snakemake")
    mathfile = tmp_path / "Mathfile.yaml"
    application.init(mathfile)
    c = application.load_campaign(mathfile)
    results = tmp_path / "results"
    cache = results / workflow.campaign_selection(c, frozenset()) / ".snakemake"
    cache.mkdir(parents=True)
    outside = tmp_path / "another project"
    outside.mkdir()
    (cache / "log").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="unaliased local Snakemake metadata"):
        workflow.campaign_run(mathfile, results, None, True)
    assert list(outside.iterdir()) == []
