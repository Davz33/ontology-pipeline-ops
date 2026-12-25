from ontology_pipeline_ops.__main__ import main


def test_evals_match_golden() -> None:
    assert main(["evals"]) == 0


def test_demo_writes_html_report(tmp_path, monkeypatch) -> None:
    from ontology_pipeline_ops import paths

    monkeypatch.setattr(paths, "DEMO_OUT", tmp_path)
    # demo uses DEMO_OUT imported in __main__
    import ontology_pipeline_ops.__main__ as cli

    monkeypatch.setattr(cli, "DEMO_OUT", tmp_path)
    assert main(["demo"]) == 1
    html = tmp_path / "report.html"
    assert html.is_file()
    text = html.read_text(encoding="utf-8")
    assert "SHP-1002" in text
    assert "delayed" in text
    assert "HUB-OSL" in text
    assert "cargo_sla" in text or "Cargo SLA" in text
    assert "Cargo breach" in text
    assert "Congested hubs" in text
    assert "--card-elevated:" in text
    assert "chart-card" in text
    assert ":root {{" not in text
    assert "Georgia" not in text
    assert "#f4efe6" not in text


def test_demo_prints_repo_relative_paths(tmp_path, monkeypatch, capsys) -> None:
    import ontology_pipeline_ops.__main__ as cli

    monkeypatch.setattr(cli, "DEMO_OUT", tmp_path)
    assert main(["demo"]) == 1
    out = capsys.readouterr().out
    assert str(cli.ROOT) not in out
    assert "wrote " in out
