from ontology_pipeline_ops.__main__ import main


def test_python_run_counts(hubs_csv, shipments_csv, capsys) -> None:
    code = main(
        [
            "run",
            "--hubs",
            str(hubs_csv),
            "--shipments",
            str(shipments_csv),
            "--counts",
        ]
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "rows\t4" in out
    assert "on_time\t3" in out
    assert "delayed\t1" in out
    assert "unknown_hub\t1" in out
    assert "sla_breach\t2" in out
    assert "missing_hop\t1" in out
    assert "over_dwell\t2" in out
    assert "ingested\t5" in out
    assert "mapped\t4" in out
    assert "cargo_breach\t2" in out
    assert "congested_hubs\t1" in out
    assert "reefer_breach\t1" in out
    assert "carbon_breach\t1" in out
    assert "top_priority\tSHP-1002" in out
