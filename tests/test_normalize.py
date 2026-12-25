import pathlib

from fundstar import normalize as n

FX = pathlib.Path(__file__).parent / "fixtures"


def load(name):
    return (FX / name).read_bytes()


def test_bom_and_tab_cleaned():
    rows = n.offshore_basic_rows(load("tdcc_3-2.json"))
    assert rows[0]["as_of"] == "2026-11-15"          # BOM 欄位名稱
    assert rows[0]["risk_level"] == "4"
    assert rows[0]["fund_aum_m"] == 1144.63
    assert rows[0]["class_id"] == "00BD5M6702"


def test_offshore_nav_drops_missing():
    rows = n.offshore_nav_rows(load("tdcc_3-4.json"))
    assert len(rows) == 1                              # N/A 淨值被排除
    assert rows[0] == {"market": "offshore", "class_id": "000AMEEBEI", "date": "2026-11-09",
                       "nav": 31.1516, "currency": "EUR",
                       "name": "天利(盧森堡)-歐洲策略債券基金(歐元)", "isin": "LU0096353940"}


def test_offshore_div_source_pct():
    rows = n.offshore_div_rows(load("tdcc_3-5.json"))
    hsbc, eur = rows
    assert hsbc["ex_date"] == "2026-07-31" and hsbc["dividend"] == 0.029622
    assert hsbc["pct_from_income"] == 100.0 and hsbc["pct_from_principal"] == 0.0
    assert eur["pct_from_principal"] is None           # N/A → 資料不足，不是 0


def test_domestic_csv():
    rows = n.domestic_nav_rows(load("nav.csv"))
    assert [r["class_id"] for r in rows] == ["00512527", "00526748B"]
    assert rows[1]["nav"] == 11.07 and rows[1]["date"] == "2026-11-13"
    assert rows[0]["ticker"] == "00957B"


def test_to_date_invalid():
    assert n.to_date("2026131") is None
    assert n.to_date("N/A") is None


def test_domestic_exact_asterisk_is_missing_only_in_nav(caplog):
    import pytest

    payload = ("基金統編,日期,基金淨值,基金名稱\n"
               "A,20261224, *,Missing\n"
               "B,20261224,12.50,*\n").encode()
    got = n.domestic_nav_rows(payload)
    assert [(r["class_id"], r["nav"], r["name"]) for r in got] == [
        ("B", 12.5, "*")
    ]
    assert "skipped 1 exact '*' marker(s); 1 valid row(s)" in caplog.text
    for corrupt in ("abc", "12.5*", "**"):
        with pytest.raises(ValueError):
            n.domestic_nav_rows(f"基金統編,日期,基金淨值\nA,20261224,{corrupt}\n".encode())
    with pytest.raises(ValueError):
        n.to_float("*")


def test_domestic_missing_header_and_empty_valid_batch():
    import pytest

    with pytest.raises(ValueError, match="missing required columns"):
        n.domestic_nav_rows("基金統編,日期,錯誤淨值\nA,20261224,1\n".encode())
    with pytest.raises(ValueError, match="no valid rows"):
        n.domestic_nav_rows("基金統編,日期,基金淨值\nA,20261224,*\n".encode())
