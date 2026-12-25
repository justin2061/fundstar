import duckdb

from fundstar import store


def test_merge_dedupes_and_prefers_new(tmp_path):
    rows1 = [{"market": "offshore", "class_id": "A", "date": "2026-11-09", "nav": 1.0, "currency": "USD"},
             {"market": "offshore", "class_id": "A", "date": "2026-11-10", "nav": 2.0, "currency": "USD"}]
    rows2 = [{"market": "offshore", "class_id": "A", "date": "2026-11-10", "nav": 2.5, "currency": "USD"},
             {"market": "offshore", "class_id": "A", "date": "2026-11-11", "nav": 3.0, "currency": "USD"}]
    assert store.merge(tmp_path, "nav_offshore", rows1) == 2
    assert store.merge(tmp_path, "nav_offshore", rows2) == 3
    got = duckdb.sql(f"SELECT date, nav FROM read_parquet('{tmp_path}/nav_offshore.parquet') ORDER BY date").fetchall()
    assert [g[1] for g in got] == [1.0, 2.5, 3.0]


def test_domestic_build_missing_marker_preserves_history_and_backfills(tmp_path):
    import datetime as dt

    from fundstar import cli, sources

    def build(day, rows):
        payload = ("基金統編,日期,基金淨值,幣別\n" + rows).encode()
        sources.archive(tmp_path, "fsc_domestic_nav", payload, dt.date.fromisoformat(day))
        assert cli.main(["--root", str(tmp_path), "build", "--day", day]) == 0
        return duckdb.sql(
            f"SELECT class_id, date, nav FROM read_parquet('{tmp_path}/curated/nav_domestic.parquet') "
            "ORDER BY class_id, date"
        ).fetchall()

    assert build("2026-12-23", "A,20261223,10,TWD\n") == [("A", "2026-12-23", 10.0)]
    assert build("2026-12-24", "A,20261223,*,TWD\nA,20261224, *,TWD\nB,20261224,20,TWD\n") == [
        ("A", "2026-12-23", 10.0), ("B", "2026-12-24", 20.0)
    ]
    assert build("2026-12-25", "A,20261223,10.5,TWD\nA,20261224,11,TWD\n") == [
        ("A", "2026-12-23", 10.5), ("A", "2026-12-24", 11.0), ("B", "2026-12-24", 20.0)
    ]
