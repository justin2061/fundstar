import json
import pathlib

import pytest

from fundstar import site, store, textutil


def test_norm_and_base_name():
    assert textutil.norm("兆豐 ESG（台美）永續基金") == "兆豐esg台美永續"
    a = textutil.base_name("紐約梅隆美國股票收益基金-美元A配息")
    b = textutil.base_name("紐約梅隆美國股票收益基金-美元A累積")
    assert a == b == "紐約梅隆美國股票收益"
    assert textutil.base_name("兆豐ESG台美永續雙盈多重資產基金(新台幣)-累積型") == \
        textutil.base_name("兆豐ESG台美永續雙盈多重資產基金(美元)-配息型")


def test_div_and_type_from_name():
    assert textutil.is_div_name("某某收益基金-月配息") and not textutil.is_div_name("某某基金-不配息")
    assert textutil.domestic_type_from_name("兆豐美國企業優選投資級公司債ETF基金") == "ETF"
    assert textutil.domestic_type_from_name("某某貨幣市場基金") == "貨幣市場型"
    assert textutil.domestic_type_from_name("某某基金") is None   # 判斷不出 → 資料不足


def _curated(tmp_path):
    cur = tmp_path / "curated"
    navs = [{"market": "offshore", "class_id": "A1", "date": f"2026-{m:02d}-{d:02d}", "nav": 10 + (d % 5) * 0.1,
             "currency": "USD", "name": "測試全球收益基金-美元A配息", "isin": "LU1"}
            for m in (9, 10) for d in range(1, 29)]
    navs += [{"market": "offshore", "class_id": "A2", "date": "2026-11-10", "nav": 9.0, "currency": "EUR",
              "name": "測試全球收益基金-歐元A累積", "isin": "LU2"}]
    store.merge(cur, "nav_offshore", navs)
    store.merge(cur, "div_offshore", [{"market": "offshore", "class_id": "A1", "ex_date": "2026-10-15",
                                       "record_date": None, "pay_date": None, "dividend": 0.05, "currency": "美元",
                                       "frequency": "每月", "pct_from_income": 60.0, "pct_from_principal": 40.0,
                                       "name": "x"}])
    store.merge(cur, "nav_domestic", [
        {"market": "domestic", "class_id": "D1B", "date": "2026-11-13", "nav": 11.07, "currency": "TWD",
         "name": "測試多重資產基金(新台幣)-配息型", "fund_code": "X", "company": "測試投信", "type_code": "AJ2",
         "ticker": "T1"},
        {"market": "domestic", "class_id": "D2", "date": "2026-11-13", "nav": 20.0, "currency": "TWD",
         "name": "全球穩定月收益基金", "fund_code": "Y", "company": "測試投信", "type_code": "", "ticker": ""},
        {"market": "domestic", "class_id": "D3", "date": "2026-11-13", "nav": 21.0, "currency": "TWD",
         "name": "穩定月收益基金", "fund_code": "Z", "company": "測試投信", "type_code": "", "ticker": ""}])
    store.merge(cur, "funds_offshore", [{"class_id": "A1", "isin": "LU1", "name": "測試", "name_en": None,
                                         "category": "債券型-一般型", "region": "全球-已開發市場", "currency": "美元",
                                         "risk_level": "2", "agent": "測試總代理", "manager": None,
                                         "fund_aum_m": 100.0, "fund_aum_currency": "USD", "fund_aum_date": "2026-10-30",
                                         "class_aum_m": 1.0, "inception": "2010-01-01", "as_of": "2026-11-15"}])
    return cur


def test_build_site(tmp_path):
    out = tmp_path / "_site"
    meta = site.build_site(_curated(tmp_path), out, generated_at="test")
    assert meta["count"] == 5
    idx = json.loads((out / "data/index.json").read_text(encoding="utf-8"))
    ids = {f[0]: f for f in idx["funds"]}
    assert ids["o-A1"][6] == "RR2" and ids["o-A1"][8] == 1     # 風險等級、配息
    assert ids["o-A2"][6] == ""                                  # 沒有基本資料 → 空白
    a1 = (out / "f/o-A1.html").read_text(encoding="utf-8")
    assert "配息真相" in a1 and "40.0%" in a1 and "RR2" in a1
    assert "o-A2.html" in a1                                     # 同一基金其他級別（依名稱）
    assert "非投資建議" not in a1 and "不構成投資建議" in a1       # 固定警語
    d1 = (out / "f/d-D1B.html").read_text(encoding="utf-8")
    assert "境內配息型級別沒有開放的配息資料" in d1               # 含息報酬資料不足
    d3 = (out / "f/d-D3.html").read_text(encoding="utf-8")
    assert "名稱相近" in d3 and "d-D2.html" in d3                # 穩定月收益 vs 全球穩定月收益
    j = json.loads((out / "data/f/o-A1.json").read_text(encoding="utf-8"))
    assert j["div"]["n_principal"] == 1 and j["tr"] is not None
    dv = json.loads((out / "data/dividends.json").read_text(encoding="utf-8"))
    assert dv["stats"]["records"] == 1 and dv["stats"]["principal_any"] == 1
    assert dv["rows"][0][0] == "o-A1" and dv["rows"][0][6] == 40.0
    dh = (out / "dividends.html").read_text(encoding="utf-8")
    assert "1 次（100.0%）有部分來自本金" in dh
    sm = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert sm.count("<url>") == 10 + 5 and "f/o-A1.html" in sm
    assert '<link rel="canonical" href="https://justin2061.github.io/fundstar/f/o-A1.html">' in a1
    idx_html = (out / "index.html").read_text(encoding="utf-8")
    assert 'name="google-site-verification" content="-coTQv5x28CYw41QMGWoPQN2ifR6Fz_VqIQI1XwsEXo"' in idx_html
    for p in ("index.html", "compare.html", "dividends.html", "fees.html", "glossary.html", "about.html",
              "assets/search.js", "assets/fees.js", "assets/dividends.js", ".nojekyll"):
        assert (out / p).exists()


def test_chart_needs_enough_points():
    assert "資料不足" in site.svg_chart([("2026-01-01", 1.0)] * 3, "x")
    assert "<svg" in site.svg_chart([(f"2026-01-{i:02d}", 1.0 + i) for i in range(1, 25)], "x")


def test_pilot_selection_and_static_guide(tmp_path):
    # Eligibility is per-market date, not newest data across every fund.
    r = {"id": "o-A1", "market": "offshore", "name": "測試", "company": "測試", "currency": "美元",
         "n_nav": 25, "latest_nav": 10.0, "latest_date": "2026-12-22", "first_date": "2026-11-16",
         "risk": "RR2", "div": {"n_with_source": 2, "first_ex": "2026-11-30", "last_ex": "2026-12-21"}}
    good = [dict(r, id=f"o-{i}") for i in range(120)]
    bad = [dict(r, id="o-stale", latest_date="2026-12-10"), dict(r, id="o-missing", div=None),
           dict(r, id="o-short", n_nav=19), dict(r, id="o-unknown", currency="資料不足")]
    selected = site.pilot_records(good + bad)
    assert len(selected) == 100
    assert {item["id"] for item in selected} == {item["id"] for item in site.pilot_records(list(reversed(good + bad)))}
    assert not ({item["id"] for item in selected} & {item["id"] for item in bad})
    body = site.guide_body(selected)
    assert "不是熱門排行" in body and "配息來源" in body and 'href="f/o-' in body
    out = tmp_path / "_site"
    site.build_site(_curated(tmp_path), out)
    for p in ("fund-guide.html", *site.GUIDES):
        assert (out / p).exists()
        assert p in (out / "sitemap.xml").read_text(encoding="utf-8")
    assert "fund-guide.html" in (out / "index.html").read_text(encoding="utf-8")
    assert json.loads((out / "data/seo-pilot.json").read_text(encoding="utf-8"))["ids"] == []


def test_pilot_fund_html_and_full_sitemap(tmp_path):
    cur = _curated(tmp_path)
    store.merge(cur, "nav_offshore", [{"market": "offshore", "class_id": "A1",
        "date": "2026-11-09", "nav": 10.5, "currency": "USD",
        "name": "測試全球收益基金-美元A配息", "isin": "LU1"}])
    out = tmp_path / "_site"
    site.build_site(cur, out, cohort_ids=["o-A1", "o-A2", "o-not-present"])
    ids = json.loads((out / "data/seo-pilot.json").read_text(encoding="utf-8"))["ids"]
    assert ids == ["o-A1"]
    m = json.loads((out / "data/seo-pilot.json").read_text(encoding="utf-8"))
    assert m["initial_ids"] == ["o-A1", "o-A2", "o-not-present"]
    assert m["missing_ids"] == ["o-not-present"] and m["ineligible_ids"] == ["o-A2"]
    guide = (out / "fund-guide.html").read_text(encoding="utf-8")
    assert 'href="f/o-A1.html"' in guide and "2026-11-09" in guide
    fund = (out / "f/o-A1.html").read_text(encoding="utf-8")
    assert "最新淨值、配息來源｜基金白話通" in fund and "2026-11-09" in fund
    assert "來源：臺灣集中保管結算所" in fund
    assert '<link rel="canonical" href="https://justin2061.github.io/fundstar/f/o-A1.html">' in fund
    sm = (out / "sitemap.xml").read_text(encoding="utf-8")
    for id in ("o-A1", "o-A2", "d-D1B", "d-D2", "d-D3"):
        assert f"f/{id}.html" in sm
    assert "noindex" not in fund

def test_reserved_characters_in_fund_id(tmp_path):
    cur = _curated(tmp_path)
    navs = [{"market": "offshore", "class_id": "X#01", "date": f"2026-11-{d:02d}",
             "nav": 10.0, "currency": "USD", "name": "測試全球收益基金-美元A配息",
             "isin": "X"} for d in range(1, 25)]
    store.merge(cur, "nav_offshore", navs)
    out = tmp_path / "_site"
    site.build_site(cur, out)
    path = out / "f/o-X#01.html"
    assert path.exists()
    html = path.read_text(encoding="utf-8")
    assert "f/o-X%2301.html" in html and "ids=o-X%2301" in html
    assert "o-X%252301" not in html
    assert "f/o-X%2301.html" in (out / "sitemap.xml").read_text(encoding="utf-8")


def test_fixed_cohort_does_not_replace_ineligible():
    r = {"id": "old", "market": "domestic", "name": "測試", "company": "測試",
         "currency": "美元", "n_nav": 25, "latest_nav": 10.0,
         "latest_date": "2026-12-10", "type": "股票型"}
    recent = dict(r, id="new", latest_date="2026-12-22")
    assert site.pilot_records([r, recent], ["old"]) == []
    assert site.pilot_records([recent], ["missing"]) == []
    assert site.pilot_records([recent], ["new"]) == [recent]
    manifest = json.loads((site.ASSET_DIR / "seo-cohort-v1.json").read_text(encoding="utf-8"))
    assert len(set(manifest["ids"])) == len(manifest["ids"]) == 100
    assert sum(id.startswith("o-") for id in manifest["ids"]) == 70
