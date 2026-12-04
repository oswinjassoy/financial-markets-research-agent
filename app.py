from __future__ import annotations

import re
from datetime import datetime
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from agent import MODEL, run_research
from metrics import (
    fmt_compact,
    fmt_count,
    fmt_multiple,
    fmt_number,
    fmt_pct,
    fmt_period,
    fmt_pp,
)

st.set_page_config(page_title="Market / Intelligence", layout="wide", initial_sidebar_state="expanded")

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;1,400&family=Newsreader:opsz,wght@6..72,450;6..72,550&display=swap');

      html, body, [class*="css"] {
        font-family: "IBM Plex Sans", "Helvetica Neue", sans-serif;
      }
      .stApp {
        background: #10141b;
        color: #d7dde6;
      }
      [data-testid="stHeader"] { background: transparent; }
      [data-testid="stSidebar"] {
        background: #0d1116;
        border-right: 1px solid #2c3542;
      }
      [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3,
      [data-testid="stSidebar"] p, [data-testid="stSidebar"] li, [data-testid="stSidebar"] label {
        color: #c5ccd6;
      }
      #MainMenu, footer { visibility: hidden; }
      .block-container { padding-top: 1.6rem; max-width: 1180px; }
      h1, h2, h3 { font-family: "Newsreader", Georgia, serif; font-weight: 500; letter-spacing: 0; }

      .mast { border-top: 2px solid #9bb59a; padding-top: 0.85rem; margin-bottom: 1.15rem; }
      .mast-title {
        font-family: "Newsreader", Georgia, serif;
        font-size: 2.55rem;
        line-height: 1;
        font-weight: 500;
        letter-spacing: 0.16em;
        color: #e7ebf0;
      }
      .mast-title .sep { color: #9bb59a; padding: 0 0.35rem; letter-spacing: 0; }
      .sub {
        margin-top: 0.45rem;
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.72rem;
        letter-spacing: 0.26em;
        color: #8e99a8;
      }
      .side-kicker {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.66rem;
        letter-spacing: 0.16em;
        color: #9bb59a;
        margin-bottom: 0.35rem;
      }
      .ident {
        display: flex;
        justify-content: space-between;
        gap: 1.5rem;
        border-top: 1px solid #2c3542;
        border-bottom: 1px solid #2c3542;
        padding: 0.9rem 0;
        margin: 0.4rem 0 0;
      }
      .ident .name {
        font-family: "Newsreader", Georgia, serif;
        font-size: 1.85rem;
        line-height: 1.1;
        color: #e7ebf0;
      }
      .ident .meta, .asof {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.72rem;
        line-height: 1.55;
        color: #8e99a8;
        letter-spacing: 0.03em;
      }
      .asof { text-align: right; }
      .kpis {
        display: grid;
        grid-template-columns: repeat(6, 1fr);
        border-bottom: 1px solid #2c3542;
      }
      .kpi { padding: 0.75rem 0.75rem 0.8rem 0; border-right: 1px solid #243040; }
      .kpi:last-child { border-right: none; }
      .kpi .lbl {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.62rem;
        letter-spacing: 0.14em;
        color: #8e99a8;
      }
      .kpi .val {
        margin-top: 0.22rem;
        font-size: 1.12rem;
        font-variant-numeric: tabular-nums;
        color: #e7ebf0;
      }
      .kpi .val.pos { color: #9bb59a; }
      .kpi .val.neg { color: #c48a86; }
      .kpi .hint { margin-top: 0.12rem; color: #6d7684; font-size: 0.7rem; }
      .sec { border-top: 1px solid #2c3542; margin-top: 1.35rem; padding-top: 0.85rem; }
      .kicker {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.66rem;
        letter-spacing: 0.16em;
        color: #9bb59a;
      }
      .title {
        font-family: "Newsreader", Georgia, serif;
        font-size: 1.65rem;
        font-weight: 500;
        margin: 0.15rem 0 0.75rem;
        color: #e7ebf0;
      }
      .prose { color: #c5ccd6; font-size: 0.95rem; line-height: 1.55; max-width: 78ch; }
      .prose em { color: #8e99a8; font-style: italic; }
      .facts { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.65rem 1.4rem; margin: 0.2rem 0 0.9rem; }
      .facts span {
        display: block;
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.62rem;
        letter-spacing: 0.12em;
        color: #8e99a8;
        margin-bottom: 0.12rem;
      }
      .facts strong { font-weight: 500; color: #e7ebf0; }
      table.sheet { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; font-size: 0.84rem; margin: 0.15rem 0 0.35rem; }
      table.sheet th {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.62rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: #8e99a8;
        font-weight: 500;
        text-align: right;
        padding: 0.4rem 0.45rem;
        border-bottom: 1px solid #2c3542;
      }
      table.sheet td { text-align: right; padding: 0.38rem 0.45rem; border-bottom: 1px solid #1c2430; color: #d7dde6; }
      table.sheet th.left, table.sheet td.left { text-align: left; }
      table.sheet td.na { color: #6d7684; }
      table.sheet td.pos { color: #9bb59a; }
      table.sheet td.neg { color: #c48a86; }
      .footnote { color: #6d7684; font-size: 0.75rem; line-height: 1.45; margin: 0.25rem 0 0.6rem; }
      .note-label {
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.64rem;
        letter-spacing: 0.14em;
        color: #8e99a8;
        margin: 0.85rem 0 0.25rem;
      }
      .headline { border-bottom: 1px solid #1c2430; padding: 0.55rem 0; }
      .headline a { color: #d7dde6; text-decoration: none; }
      .headline a:hover { color: #9bb59a; }
      .headline .meta {
        margin-top: 0.15rem;
        font-family: "IBM Plex Mono", monospace;
        font-size: 0.66rem;
        color: #8e99a8;
      }
      .gap-list { margin: 0.2rem 0 0.4rem; padding-left: 1.1rem; color: #c5ccd6; }
      .gap-list li { margin: 0.18rem 0; }
      div[data-testid="stExpander"] {
        border: none;
        border-top: 1px solid #2c3542;
        border-radius: 0;
        background: transparent;
      }
      .stTextInput input {
        border-radius: 0;
        background: #0d1116;
        border: 1px solid #2c3542;
        color: #e7ebf0;
        font-family: "IBM Plex Sans", sans-serif;
      }
      .stButton > button {
        border-radius: 0;
        background: #171d27;
        border: 1px solid #9bb59a;
        color: #e7ebf0;
        font-family: "IBM Plex Mono", monospace;
        letter-spacing: 0.08em;
        text-transform: uppercase;
      }
      .stButton > button:hover { border-color: #c5d4c2; color: #ffffff; }
      @media (max-width: 900px) {
        .kpis, .facts { grid-template-columns: repeat(2, 1fr); }
        .ident { flex-direction: column; }
        .asof { text-align: left; }
        .mast-title { font-size: 1.7rem; letter-spacing: 0.08em; }
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _stamp(value: str | None) -> str:
    if not value:
        return "n.a."
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return value


def _tone(value: str) -> str:
    if value in {"n.a.", "n.m."}:
        return "na"
    if value.startswith("+"):
        return "pos"
    if value.startswith("-"):
        return "neg"
    return ""


def _html_table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f'<th class="{"left" if index == 0 else ""}">{escape(header)}</th>' for index, header in enumerate(headers))
    body = []
    for row in rows:
        cells = []
        for index, value in enumerate(row):
            css = "left" if index == 0 else _tone(value)
            cells.append(f'<td class="{css}">{escape(value)}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<table class="sheet"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _millions(value: object) -> str:
    if value is None:
        return "n.a."
    return fmt_number(float(value) / 1_000_000, 1)


def _section(number: str, kicker: str, title: str) -> None:
    st.markdown(
        f'<div class="sec"><div class="kicker">{number}  ·  {escape(kicker)}</div><div class="title">{escape(title)}</div></div>',
        unsafe_allow_html=True,
    )


def _note(text: str | None) -> None:
    st.markdown(
        '<div class="note-label">INTERPRETATION · LOCAL MODEL · NOT A DATA SOURCE</div>',
        unsafe_allow_html=True,
    )
    if text and text.strip():
        st.markdown(text.strip())
    else:
        st.markdown('<p class="footnote">The model did not return commentary for this section.</p>', unsafe_allow_html=True)


def split_commentary(text: str) -> dict[str, str]:
    if not text or not text.strip():
        return {"unstructured": ""}
    pattern = re.compile(r"(?m)^#{1,3}[ \t]+(?:(\d{1,2})[\.\)\-:][ \t]*)?(.+?)\s*$")
    matches = list(pattern.finditer(text))
    if len(matches) < 2:
        pattern = re.compile(r"(?m)^(\d{1,2})[\.\)]\s+([A-Za-z].+?)\s*$")
        matches = list(pattern.finditer(text))
    if len(matches) < 2:
        return {"unstructured": text.strip()}

    found: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        number = match.group(1)
        title = (match.group(2) or "").lower()
        key = {
            "1": "overview",
            "2": "performance",
            "3": "profitability",
            "4": "balance",
            "5": "valuation",
            "6": "price",
            "7": "news",
            "8": "risks",
            "9": "assessment",
        }.get(number or "")
        if key is None:
            if "overview" in title:
                key = "overview"
            elif "profit" in title or "efficien" in title:
                key = "profitability"
            elif "balance" in title or "cash flow" in title:
                key = "balance"
            elif "valuation" in title:
                key = "valuation"
            elif "share" in title or "price" in title:
                key = "price"
            elif "news" in title or "development" in title:
                key = "news"
            elif "risk" in title or "catalyst" in title:
                key = "risks"
            elif "overall" in title or "assessment" in title:
                key = "assessment"
            elif "financial" in title:
                key = "performance"
        if key and body:
            found[key] = body
    return found or {"unstructured": text.strip()}


def _latest_return(price: dict, window: str) -> dict | None:
    for item in price.get("returns") or []:
        if item.get("window") == window:
            return item
    return None


def _axis():
    return alt.Axis(labelColor="#8e99a8", titleColor="#8e99a8", gridColor="#243040", domainColor="#2c3542", tickColor="#2c3542", labelFont="IBM Plex Sans", titleFont="IBM Plex Sans")


def _financial_chart(rows: list[dict], currency: str) -> alt.Chart | None:
    values = [row.get(key) for row in rows for key in ("revenue", "operating_income", "net_income") if row.get(key) is not None]
    if not values:
        return None
    peak = max(abs(value) for value in values)
    if peak >= 1e8:
        scale, unit = 1e9, "billions"
    else:
        scale, unit = 1e6, "millions"
    order = [fmt_period(row.get("period")) for row in reversed(rows)]
    records = []
    names = (("revenue", "Revenue"), ("operating_income", "Operating income"), ("net_income", "Net income"))
    for row in rows:
        for key, name in names:
            if row.get(key) is not None:
                records.append({"period": fmt_period(row.get("period")), "line": name, "amount": row[key] / scale})
    frame = pd.DataFrame(records)
    colors = alt.Scale(domain=["Revenue", "Operating income", "Net income"], range=["#9bb59a", "#7d8fa3", "#d5dbe3"])
    return (
        alt.Chart(frame)
        .mark_bar()
        .encode(
            x=alt.X("period:N", sort=order, title=None, axis=_axis()),
            xOffset="line:N",
            y=alt.Y("amount:Q", title=f"{unit.capitalize()} of {currency or 'reporting currency'}", axis=_axis()),
            color=alt.Color("line:N", scale=colors, legend=alt.Legend(title=None, orient="bottom", labelColor="#c5ccd6", labelFont="IBM Plex Sans")),
            tooltip=["period", "line", alt.Tooltip("amount:Q", format=".2f")],
        )
        .properties(height=260)
        .configure(background="transparent")
        .configure_view(strokeWidth=0)
    )


def _price_chart(series: list[dict], stock_name: str, benchmark_name: str) -> alt.Chart | None:
    if not series:
        return None
    frame = pd.DataFrame(series)
    frame["date"] = pd.to_datetime(frame["date"])
    long = frame.melt(id_vars="date", value_vars=["stock", "benchmark"], var_name="series", value_name="level").dropna()
    if long.empty:
        return None
    long["series"] = long["series"].map({"stock": stock_name, "benchmark": benchmark_name})
    domain = [name for name in (stock_name, benchmark_name) if name in set(long["series"])]
    palette = alt.Scale(domain=domain, range=["#9bb59a", "#7f8ea3"][: len(domain)])
    dashes = alt.Scale(domain=domain, range=[[0], [5, 3]][: len(domain)])
    return (
        alt.Chart(long)
        .mark_line(strokeWidth=1.6)
        .encode(
            x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %Y", labelColor="#8e99a8", titleColor="#8e99a8", grid=False, domainColor="#2c3542", tickColor="#2c3542")),
            y=alt.Y("level:Q", title="Rebased to 100", scale=alt.Scale(zero=False), axis=_axis()),
            color=alt.Color("series:N", scale=palette, legend=alt.Legend(title=None, orient="bottom", labelColor="#c5ccd6")),
            strokeDash=alt.StrokeDash("series:N", scale=dashes, legend=None),
            tooltip=["date", "series", alt.Tooltip("level:Q", format=".1f")],
        )
        .properties(height=280)
        .configure(background="transparent")
        .configure_view(strokeWidth=0)
    )


def _headlines(items: list[dict]) -> str:
    if not items:
        return '<p class="footnote">No headlines were returned.</p>'
    blocks = []
    for item in items:
        title = escape(item.get("title") or "Untitled")
        meta = escape(" · ".join(part for part in (item.get("source") or "", item.get("published") or "") if part) or "Source and date not provided")
        url = item.get("url") or ""
        if url.startswith("http://") or url.startswith("https://"):
            blocks.append(f'<div class="headline"><a href="{escape(url, quote=True)}" target="_blank" rel="noreferrer">{title}</a><div class="meta">{meta}</div></div>')
        else:
            blocks.append(f'<div class="headline">{title}<div class="meta">{meta}</div></div>')
    return "".join(blocks)


def _kpi(label: str, value: str, hint: str, tone: str = "") -> str:
    return (
        f'<div class="kpi"><div class="lbl">{escape(label)}</div>'
        f'<div class="val {tone}">{escape(value)}</div>'
        f'<div class="hint">{escape(hint)}</div></div>'
    )


def render_report(result: dict) -> None:
    dossier = result.get("dossier") or {}
    if not dossier.get("ok"):
        st.markdown(result.get("report") or "The company could not be identified.")
        return

    identity = dossier.get("identity") or {}
    market = dossier.get("market") or {}
    annual = dossier.get("annual_metrics") or []
    latest = annual[0] if annual else {}
    price = dossier.get("price") or {}
    valuation = dossier.get("valuation") or {}
    currency = dossier.get("financial_currency") or dossier.get("currency") or ""
    price_currency = dossier.get("currency") or currency
    notes = split_commentary(result.get("report") or "")
    per_section = "unstructured" not in notes
    year_return = _latest_return(price, "1 year") or {}

    meta_bits = [bit for bit in (identity.get("symbol"), identity.get("exchange"), identity.get("sector"), identity.get("industry")) if bit]
    st.markdown(
        f'''
        <div class="ident">
          <div>
            <div class="name">{escape(identity.get("name") or result.get("company") or "")}</div>
            <div class="meta">{escape(" · ".join(meta_bits) if meta_bits else "Listing details unavailable")}</div>
          </div>
          <div class="asof">
            <div>PRICE {escape(price_currency or "n.a.")} · STATEMENTS {escape(currency or "n.a.")}</div>
            <div>QUOTE {_stamp(market.get("price_time_utc"))}</div>
            <div>RETRIEVED {_stamp(dossier.get("retrieved_at_utc"))}</div>
          </div>
        </div>
        ''',
        unsafe_allow_html=True,
    )

    revenue_yoy = fmt_pct(latest.get("revenue_yoy"), signed=True, note=latest.get("revenue_yoy_note"))
    operating_margin = fmt_pct(latest.get("operating_margin"), note=latest.get("operating_margin_note"))
    fiscal_pe = fmt_multiple(valuation.get("pe_latest_fiscal"), valuation.get("pe_latest_fiscal_note"))
    one_year = fmt_pct(year_return.get("stock"), signed=True)
    st.markdown(
        '<div class="kpis">'
        + _kpi("LAST", f"{fmt_number(market.get('price'))}", price_currency or "Currency n.a.")
        + _kpi("MARKET CAP", fmt_compact(market.get("market_cap"), price_currency), market.get("market_cap_basis") or "Unavailable")
        + _kpi("REVENUE YOY", revenue_yoy, f"Year to {fmt_period(latest.get('period'))}" if latest else "No statement", _tone(revenue_yoy))
        + _kpi("OPERATING MARGIN", operating_margin, "Latest annual period")
        + _kpi("FY P/E", fiscal_pe, "Market cap / latest annual earnings")
        + _kpi("1Y PRICE", one_year, "Auto-adjusted close", _tone(one_year))
        + "</div>",
        unsafe_allow_html=True,
    )

    _section("01", "Reported", "Company overview")
    facts = [
        ("Sector", identity.get("sector") or "n.a."),
        ("Industry", identity.get("industry") or "n.a."),
        ("Country", identity.get("country") or "n.a."),
        ("Employees", fmt_count(identity.get("employees"))),
        ("Website", identity.get("website") or "n.a."),
        ("Listing", identity.get("quote_type") or "n.a."),
    ]
    fact_html = "".join(f"<div><span>{escape(label.upper())}</span><strong>{escape(str(value))}</strong></div>" for label, value in facts)
    summary = identity.get("summary") or "No business description was returned by the quote source."
    alternatives = identity.get("alternatives") or []
    alt_text = ""
    if alternatives:
        rendered = ", ".join(
            f"{item.get('name') or 'Unnamed'} ({item.get('symbol')})" for item in alternatives if item.get("symbol")
        )
        if rendered:
            alt_text = f'<p class="footnote">Other listings returned for this search: {escape(rendered)}.</p>'
    st.markdown(f'<div class="facts">{fact_html}</div><p class="prose">{escape(summary)}</p>{alt_text}<p class="footnote">Profile text is quoted from Yahoo Finance and is not an independent company write-up.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("overview"))

    _section("02", "Reported · calculated", "Financial performance")
    currency_note = (dossier.get("methodology") or {}).get("currency_note") or ""
    st.markdown(f'<p class="footnote">{escape(currency_note)} Amounts in millions. Growth is the change versus the prior annual period.</p>', unsafe_allow_html=True)
    if annual:
        performance_rows = []
        for row in annual:
            performance_rows.append([
                fmt_period(row.get("period")),
                _millions(row.get("revenue")),
                fmt_pct(row.get("revenue_yoy"), signed=True, note=row.get("revenue_yoy_note")),
                _millions(row.get("operating_income")),
                fmt_pct(row.get("operating_income_yoy"), signed=True, note=row.get("operating_income_yoy_note")),
                _millions(row.get("net_income")),
                fmt_pct(row.get("net_income_yoy"), signed=True, note=row.get("net_income_yoy_note")),
            ])
        st.markdown(_html_table(["Period ended", "Revenue", "YoY", "Operating income", "YoY", "Net income", "YoY"], performance_rows), unsafe_allow_html=True)
        chart = _financial_chart(annual, currency)
        if chart is not None:
            st.altair_chart(chart, use_container_width=True)
    else:
        st.markdown('<p class="footnote">Annual income-statement figures were not returned.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("performance"))

    _section("03", "Calculated", "Profitability and efficiency")
    if annual:
        margin_rows = []
        for row in annual:
            margin_rows.append([
                fmt_period(row.get("period")),
                fmt_pct(row.get("gross_margin"), note=row.get("gross_margin_note")),
                fmt_pct(row.get("operating_margin"), note=row.get("operating_margin_note")),
                fmt_pct(row.get("ebitda_margin"), note=row.get("ebitda_margin_note")),
                fmt_pct(row.get("net_margin"), note=row.get("net_margin_note")),
                fmt_pct(row.get("roe"), note=row.get("roe_note")),
                fmt_pct(row.get("roa"), note=row.get("roa_note")),
                fmt_pct(row.get("roic"), note=row.get("roic_note")),
                fmt_multiple(row.get("asset_turnover"), row.get("asset_turnover_note")),
            ])
        st.markdown(
            _html_table(["Period ended", "Gross margin", "Operating margin", "EBITDA margin", "Net margin", "ROE", "ROA", "ROIC", "Asset turnover"], margin_rows),
            unsafe_allow_html=True,
        )
        basis_bits = []
        if latest.get("roe_basis"):
            basis_bits.append(f"ROE uses the {latest['roe_basis']}.")
        if latest.get("roa_basis"):
            basis_bits.append(f"ROA uses the {latest['roa_basis']}.")
        if latest.get("roic_basis"):
            basis_bits.append(f"ROIC: {latest['roic_basis']}.")
        basis_bits.append("n.a. means an input was missing. n.m. means the ratio was not meaningful, usually because the base was not positive.")
        st.markdown(f'<p class="footnote">{escape(" ".join(basis_bits))}</p>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="footnote">Profitability ratios were not calculated because the statements were unavailable.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("profitability"))

    _section("04", "Reported · calculated", "Balance sheet and cash flow")
    if annual:
        balance_rows = []
        cash_rows = []
        for row in annual:
            balance_rows.append([
                fmt_period(row.get("period")),
                _millions(row.get("total_assets")),
                _millions(row.get("total_liabilities")),
                _millions(row.get("equity")),
                _millions(row.get("total_debt")),
                _millions(row.get("cash")),
                _millions(row.get("net_debt")),
                fmt_multiple(row.get("current_ratio"), row.get("current_ratio_note")),
                fmt_multiple(row.get("debt_to_equity"), row.get("debt_to_equity_note")),
                fmt_pct(row.get("debt_to_assets"), note=row.get("debt_to_assets_note")),
            ])
            cash_rows.append([
                fmt_period(row.get("period")),
                _millions(row.get("operating_cash_flow")),
                _millions(row.get("capital_expenditure")),
                _millions(row.get("free_cash_flow")),
                fmt_pct(row.get("fcf_margin"), note=row.get("fcf_margin_note")),
                fmt_pct(row.get("cash_conversion"), note=row.get("cash_conversion_note")),
                fmt_multiple(row.get("interest_coverage"), row.get("interest_coverage_note")),
            ])
        st.markdown('<p class="footnote">Balance sheet amounts in millions. Net debt is total debt minus cash and cash equivalents.</p>', unsafe_allow_html=True)
        st.markdown(
            _html_table(["Period ended", "Assets", "Liabilities", "Equity", "Debt", "Cash", "Net debt", "Current ratio", "Debt/equity", "Debt/assets"], balance_rows),
            unsafe_allow_html=True,
        )
        st.markdown('<p class="footnote">Cash-flow amounts in millions, shown with the sign reported by the source. Capital expenditure is usually negative. Cash conversion is operating cash flow divided by net income. Interest cover is operating income divided by the absolute interest expense.</p>', unsafe_allow_html=True)
        st.markdown(
            _html_table(["Period ended", "Operating cash flow", "Capex", "Free cash flow", "FCF margin", "Cash conversion", "Interest cover"], cash_rows),
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<p class="footnote">Balance-sheet and cash-flow figures were not returned.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("balance"))

    _section("05", "Calculated and quoted", "Valuation")
    valuation_rows = [
        ["Last price", f"{price_currency} {fmt_number(market.get('price'))}".strip(), "Yahoo Finance quote"],
        ["Market capitalisation", fmt_compact(valuation.get("market_cap"), price_currency), valuation.get("market_cap_basis") or "n.a."],
        ["Shares outstanding", fmt_count(valuation.get("shares_outstanding")), "Yahoo Finance quote"],
        ["P/E, latest fiscal year", fmt_multiple(valuation.get("pe_latest_fiscal"), valuation.get("pe_latest_fiscal_note")), valuation.get("pe_latest_fiscal_basis") or ""],
        ["Price to book", fmt_multiple(valuation.get("price_to_book"), valuation.get("price_to_book_note")), valuation.get("price_to_book_basis") or ""],
        ["Earnings yield", fmt_pct(valuation.get("earnings_yield")), valuation.get("earnings_yield_basis") or ""],
        ["Free-cash-flow yield", fmt_pct(valuation.get("fcf_yield"), note=valuation.get("fcf_yield_note")), valuation.get("fcf_yield_basis") or ""],
        ["Dividend yield", fmt_pct(valuation.get("dividend_yield")), valuation.get("dividend_yield_basis") or "n.a."],
        ["Trailing P/E", fmt_multiple(valuation.get("vendor_trailing_pe")), "Yahoo Finance quote, not recalculated"],
        ["Forward P/E", fmt_multiple(valuation.get("vendor_forward_pe")), "Yahoo Finance quote, not recalculated"],
        ["Price to book, vendor", fmt_multiple(valuation.get("vendor_price_to_book")), "Yahoo Finance quote, not recalculated"],
        ["Enterprise value", fmt_compact(valuation.get("enterprise_value"), price_currency), valuation.get("enterprise_value_basis") or "n.a."],
        ["EV / EBITDA", fmt_multiple(valuation.get("vendor_ev_to_ebitda")), "Yahoo Finance quote, not recalculated"],
        ["Beta", fmt_number(valuation.get("beta")), "Yahoo Finance quote"],
    ]
    st.markdown(_html_table(["Metric", "Value", "Basis"], valuation_rows), unsafe_allow_html=True)
    st.markdown('<p class="footnote">The fiscal-year P/E uses the latest annual net income. It is not a trailing-twelve-month multiple. Forward P/E uses estimates supplied by Yahoo Finance and is not a figure calculated by this application.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("valuation"))

    _section("06", "Calculated", "Share-price performance")
    benchmark = price.get("benchmark_name") or "Benchmark"
    st.markdown(f'<p class="footnote">{escape(price.get("methodology") or "Price history was not available.")} Benchmark: {escape(benchmark)} ({escape(price.get("benchmark_symbol") or "n.a.")}).</p>', unsafe_allow_html=True)
    if price.get("error"):
        st.markdown(f'<p class="footnote">{escape(price["error"])}</p>', unsafe_allow_html=True)
    return_rows = []
    for item in price.get("returns") or []:
        return_rows.append([
            item.get("window") or "",
            fmt_pct(item.get("stock"), signed=True),
            fmt_pct(item.get("benchmark"), signed=True),
            fmt_pp(item.get("excess")),
        ])
    if return_rows:
        st.markdown(_html_table(["Window", identity.get("symbol") or "Share", benchmark, "Difference"], return_rows), unsafe_allow_html=True)
        st.markdown(
            f'<p class="footnote">Range over {escape(market.get("high_low_window") or "the available history")}: high {escape(fmt_number(market.get("period_high")))}, low {escape(fmt_number(market.get("period_low")))}. History runs from {escape(price.get("history_start") or "n.a.")} to {escape(price.get("latest_available_date") or "n.a.")}.</p>',
            unsafe_allow_html=True,
        )
    chart = _price_chart(price.get("rebased_weekly") or [], identity.get("symbol") or "Share", benchmark)
    if chart is not None:
        st.altair_chart(chart, use_container_width=True)
    if per_section:
        _note(notes.get("price"))

    _section("07", "Reported", "News and market developments")
    news = dossier.get("news") or {}
    left, right = st.columns(2)
    with left:
        st.markdown('<div class="kicker">COMPANY</div>', unsafe_allow_html=True)
        st.markdown(_headlines(news.get("company") or []), unsafe_allow_html=True)
    with right:
        st.markdown('<div class="kicker">SECTOR</div>', unsafe_allow_html=True)
        st.markdown(_headlines(news.get("sector") or []), unsafe_allow_html=True)
    st.markdown('<p class="footnote">Headlines are leads from Google News RSS, with the publisher and timestamp the feed supplied. They are not a confirmation of the underlying event.</p>', unsafe_allow_html=True)
    if per_section:
        _note(notes.get("news"))

    _section("08", "Interpretation", "Risks and catalysts")
    if per_section:
        _note(notes.get("risks"))
    else:
        st.markdown('<p class="footnote">The model note is shown in full under the assessment. It was not split into a separate risks section.</p>', unsafe_allow_html=True)
    _section("09", "Interpretation", "Overall analytical assessment")
    if per_section:
        _note(notes.get("assessment"))
    else:
        st.markdown('<div class="note-label">INTERPRETATION · LOCAL MODEL · NOT A DATA SOURCE</div>', unsafe_allow_html=True)
        st.markdown(notes.get("unstructured") or "The model did not return a commentary.")
        st.markdown('<p class="footnote">The model did not use the nine section headings, so its note is shown once here rather than split across the report.</p>', unsafe_allow_html=True)

    _section("10", "Coverage", "Sources, periods and data gaps")
    gaps = dossier.get("gaps") or []
    if gaps:
        items = "".join(f"<li>{escape(gap)}</li>" for gap in gaps)
        st.markdown(f'<ul class="gap-list">{items}</ul>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="footnote">No data gaps were recorded for this run.</p>', unsafe_allow_html=True)
    source_rows = []
    for source in dossier.get("sources") or []:
        source_rows.append([source.get("name") or "", source.get("detail") or "", source.get("url") or ""])
    if source_rows:
        st.markdown(_html_table(["Source", "What was used", "Link"], source_rows), unsafe_allow_html=True)
    periods = ", ".join(fmt_period(period) for period in dossier.get("statement_periods") or []) or "n.a."
    st.markdown(
        f'<p class="footnote">Reporting periods: {escape(periods)}. Statement currency: {escape(currency or "n.a.")}. Price currency: {escape(price_currency or "n.a.")}. Retrieved {_stamp(dossier.get("retrieved_at_utc"))}.</p>',
        unsafe_allow_html=True,
    )

    line_items = dossier.get("line_items") or {}
    with st.expander("Statement line items used in the calculations"):
        if line_items:
            rows = [[key.replace("_", " "), value] for key, value in line_items.items()]
            st.markdown(_html_table(["Metric", "Source line item"], rows), unsafe_allow_html=True)
        else:
            st.write("No statement line items were mapped.")
        methodology = dossier.get("methodology") or {}
        if methodology.get("statements"):
            st.write(methodology["statements"])
        if methodology.get("price"):
            st.write(methodology["price"])

    with st.expander("Evidence pack supplied to the model"):
        st.text(result.get("evidence", {}).get("brief") or "No evidence pack was recorded.")

    with st.expander("Research steps"):
        for item in result.get("tool_log") or []:
            st.write(f"{item.get('tool')} — {item.get('status')}")


with st.sidebar:
    st.markdown('<div class="side-kicker">MARKET / INTELLIGENCE</div>', unsafe_allow_html=True)
    st.markdown("**Local model**")
    st.write(MODEL)
    st.markdown("**Inference**")
    st.write("Ollama on this computer")
    st.markdown("**Market data**")
    st.write("Yahoo Finance: profile, annual statements, quote and daily prices.")
    st.markdown("**Headlines**")
    st.write("Google News RSS for the company and its sector.")
    st.markdown("**Calculations**")
    st.write("Growth, margins, returns, leverage, cash-flow ratios and fiscal-year valuation multiples are computed in Python. The model interprets those figures and does not supply them.")
    st.divider()
    st.caption("Public data can be delayed, incomplete or revised. Unavailable items stay marked n.a. This is research support, not a recommendation to buy or sell a security.")

st.markdown(
    """
    <header class="mast">
      <div class="mast-title"><span>MARKET</span><span class="sep">/</span><span>INTELLIGENCE</span></div>
      <div class="sub">EQUITY RESEARCH PLATFORM</div>
    </header>
    """,
    unsafe_allow_html=True,
)

query = st.text_input("Company name or ticker", placeholder="Microsoft, AAPL, Barclays, BARC.L")
run = st.button("Run research", type="primary", disabled=not query.strip())

if run:
    activity: list[str] = []
    status = st.status("Retrieving filings, prices and headlines…", expanded=True)
    try:
        def report_progress(message: str) -> None:
            activity.append(message)
            status.write(message)

        result = run_research(query, progress=report_progress)
        status.update(label="Research complete", state="complete", expanded=False)
        st.session_state["last_result"] = result
    except Exception as exc:
        status.update(label="Research could not be completed", state="error", expanded=True)
        st.error(str(exc))

result = st.session_state.get("last_result")
if result:
    render_report(result)

st.markdown(
    '<p class="footnote" style="margin-top:1.4rem;">Research support for study. Check material figures against the company\'s filings and the original news publishers before relying on them. No buy or sell recommendation is made.</p>',
    unsafe_allow_html=True,
)
