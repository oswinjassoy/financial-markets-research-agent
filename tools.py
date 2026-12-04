"""Research tools for the Financial Markets Research Agent.

Data sources:
- Yahoo Finance, via yfinance: company profile, annual financial statements,
  market quotes and daily prices.
- Google News RSS: recent company and sector headlines.

These are public sources, not an audited market-data feed. Figures the
application calculates are produced in metrics.py from retrieved line items.
Missing data is returned as an explicit gap. This module does not invent values.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from urllib.parse import quote_plus
import re

import feedparser
import requests
import yfinance as yf

from metrics import compute_annual_rows, compute_valuation, to_float


_LOAD_CACHE: dict[str, dict[str, Any]] = {}
_HISTORY_CACHE: dict[tuple[str, str], Any] = {}

STATEMENT_LINES: dict[str, list[str]] = {
    "revenue": ["Total Revenue"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income"],
    "ebitda": ["EBITDA"],
    "net_income": ["Net Income"],
    "pretax_income": ["Pretax Income"],
    "interest_expense": ["Interest Expense"],
    "tax_provision": ["Tax Provision"],
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest"],
    "equity": ["Stockholders Equity"],
    "total_debt": ["Total Debt"],
    "cash": ["Cash And Cash Equivalents"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "invested_capital": ["Invested Capital"],
    "operating_cash_flow": ["Operating Cash Flow"],
    "capital_expenditure": ["Capital Expenditure"],
    "free_cash_flow": ["Free Cash Flow"],
}

BENCHMARKS: list[tuple[tuple[str, ...], tuple[str, str]]] = [
    ((".L", ".IL"), ("^FTSE", "FTSE 100")),
    ((".PA",), ("^FCHI", "CAC 40")),
    ((".DE", ".F"), ("^GDAXI", "DAX")),
    ((".AS",), ("^AEX", "AEX")),
    ((".SW",), ("^SSMI", "SMI")),
    ((".TO", ".V"), ("^GSPTSE", "S&P/TSX Composite")),
    ((".HK",), ("^HSI", "Hang Seng")),
    ((".T",), ("^N225", "Nikkei 225")),
    ((".AX",), ("^AXJO", "S&P/ASX 200")),
    ((".SI",), ("^STI", "Straits Times")),
    ((".NS", ".BO"), ("^BSESN", "BSE Sensex")),
]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _frame_empty(frame: Any) -> bool:
    return frame is None or not hasattr(frame, "empty") or bool(frame.empty)


def _find_row(frame: Any, labels: list[str]) -> tuple[str | None, Any]:
    if _frame_empty(frame):
        return None, None
    lookup = {str(index).strip().lower(): index for index in frame.index}
    for label in labels:
        key = lookup.get(label.lower())
        if key is not None:
            return str(key), frame.loc[key]
    return None, None


def _row_to_periods(row: Any) -> dict[str, float]:
    values: dict[str, float] = {}
    if row is None:
        return values
    for period, raw in row.items():
        try:
            label = period.strftime("%Y-%m-%d")
        except Exception:
            label = str(period)[:10]
        number = to_float(raw)
        if number is not None:
            values[label] = number
    return values


def _load_statements(symbol: str) -> dict[str, Any]:
    cached = _LOAD_CACHE.get(symbol)
    if cached is not None:
        return cached
    ticker = yf.Ticker(symbol)
    try:
        info = ticker.get_info() or {}
    except Exception:
        info = {}
    payload = {
        "info": info,
        "financials": _safe_frame(lambda: ticker.financials),
        "balance_sheet": _safe_frame(lambda: ticker.balance_sheet),
        "cashflow": _safe_frame(lambda: ticker.cashflow),
    }
    _LOAD_CACHE[symbol] = payload
    return payload


def _safe_frame(loader: Callable[[], Any]) -> Any:
    try:
        return loader()
    except Exception:
        return None


def _history(symbol: str, period: str = "5y") -> Any:
    key = (symbol, period)
    if key not in _HISTORY_CACHE:
        try:
            _HISTORY_CACHE[key] = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=True)
        except Exception:
            _HISTORY_CACHE[key] = None
    return _HISTORY_CACHE[key]


def resolve_company(query: str) -> dict[str, Any]:
    """Resolve a company name or ticker to a Yahoo Finance symbol."""
    query = (query or "").strip()
    if not query:
        return {"error": "Enter a company name or ticker symbol."}

    search_error = "No matching equity found in Yahoo Finance search."
    try:
        search = yf.Search(query, max_results=8)
        quotes = getattr(search, "quotes", []) or []
        equities = [item for item in quotes if item.get("quoteType") in ("EQUITY", "ETF") and item.get("symbol")]
        if equities:
            best = equities[0]
            return {
                "symbol": best.get("symbol"),
                "name": best.get("longname") or best.get("shortname") or best.get("symbol"),
                "exchange": best.get("exchDisp") or best.get("exchange"),
                "quote_type": best.get("quoteType"),
                "alternatives": [
                    {"symbol": item.get("symbol"), "name": item.get("longname") or item.get("shortname")}
                    for item in equities[1:5]
                ],
                "retrieved_at_utc": _now(),
                "source": "Yahoo Finance search",
            }
    except Exception as exc:
        search_error = str(exc)

    try:
        info = _load_statements(query.upper()).get("info") or {}
        name = info.get("longName") or info.get("shortName")
        if name:
            return {
                "symbol": query.upper(),
                "name": name,
                "exchange": info.get("exchange") or info.get("exchangeName"),
                "quote_type": info.get("quoteType"),
                "alternatives": [],
                "note": "Resolved by checking the supplied ticker directly.",
                "retrieved_at_utc": _now(),
                "source": "Yahoo Finance quote",
            }
    except Exception:
        pass

    return {
        "error": f"Could not confidently identify '{query}'. Try a ticker symbol (for example, BARC.L or MSFT).",
        "detail": search_error,
    }


def _epoch_to_iso(value: Any) -> str | None:
    number = to_float(value)
    if number is None:
        return None
    try:
        return datetime.fromtimestamp(number, tz=timezone.utc).replace(microsecond=0).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def get_company_snapshot(symbol: str) -> dict[str, Any]:
    """Company profile and quoted market fields. Ratios are not calculated here."""
    try:
        info = _load_statements(symbol).get("info") or {}
        if not info or not (info.get("longName") or info.get("shortName")):
            return {"symbol": symbol, "error": f"No company profile returned for {symbol}."}
        summary = (info.get("longBusinessSummary") or "").strip()
        snapshot = {
            "symbol": symbol,
            "company_name": info.get("longName") or info.get("shortName"),
            "business_summary": summary[:1200],
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "country": info.get("country"),
            "website": info.get("website"),
            "employees": info.get("fullTimeEmployees"),
            "currency": info.get("currency"),
            "financial_currency": info.get("financialCurrency") or info.get("currency"),
            "exchange": info.get("exchange") or info.get("fullExchangeName"),
            "quote_type": info.get("quoteType"),
            "market_cap": to_float(info.get("marketCap")),
            "enterprise_value": to_float(info.get("enterpriseValue")),
            "current_price": to_float(info.get("currentPrice") or info.get("regularMarketPrice")),
            "price_time_utc": _epoch_to_iso(info.get("regularMarketTime")),
            "shares_outstanding": to_float(info.get("sharesOutstanding")),
            "beta": to_float(info.get("beta")),
            "dividend_rate": to_float(info.get("dividendRate")),
            "trailing_dividend_yield": to_float(info.get("trailingAnnualDividendYield")),
            "vendor": {
                "trailing_pe": to_float(info.get("trailingPE")),
                "forward_pe": to_float(info.get("forwardPE")),
                "price_to_book": to_float(info.get("priceToBook")),
                "ev_to_ebitda": to_float(info.get("enterpriseToEbitda")),
                "trailing_eps": to_float(info.get("trailingEps")),
                "book_value": to_float(info.get("bookValue")),
            },
            "retrieved_at_utc": _now(),
            "source": "Yahoo Finance",
            "source_url": f"https://finance.yahoo.com/quote/{symbol}",
        }
        return {key: value for key, value in snapshot.items() if value not in (None, "", {})}
    except Exception as exc:
        return {"symbol": symbol, "error": f"Company snapshot unavailable for {symbol}: {exc}"}


def get_financial_statements(symbol: str) -> dict[str, Any]:
    """Annual statement line items and the ratios calculated from them."""
    try:
        loaded = _load_statements(symbol)
        frames = {
            "income_statement": loaded.get("financials"),
            "balance_sheet": loaded.get("balance_sheet"),
            "cash_flow": loaded.get("cashflow"),
        }
        groups = {
            "income_statement": ["revenue", "gross_profit", "operating_income", "ebitda", "net_income", "pretax_income", "interest_expense", "tax_provision"],
            "balance_sheet": ["total_assets", "total_liabilities", "equity", "total_debt", "cash", "current_assets", "current_liabilities", "invested_capital"],
            "cash_flow": ["operating_cash_flow", "capital_expenditure", "free_cash_flow"],
        }
        series: dict[str, dict[str, float]] = {}
        line_items: dict[str, str] = {}
        reported: dict[str, Any] = {}
        for section, keys in groups.items():
            section_payload: dict[str, Any] = {}
            for key in keys:
                row_name, row = _find_row(frames[section], STATEMENT_LINES[key])
                if row is None:
                    continue
                values = _row_to_periods(row)
                if not values:
                    continue
                series[key] = values
                line_items[key] = row_name
                annual_values = [{"period": period, "value": values[period]} for period in sorted(values, reverse=True)[:4]]
                section_payload[key] = {"source_line_item": row_name, "annual_values": annual_values}
            if section_payload:
                reported[section] = section_payload

        periods = sorted({period for values in series.values() for period in values}, reverse=True)[:4]
        # Keep each series to the same period set so a stray date cannot distort averages.
        series = {key: {period: values[period] for period in periods if period in values} for key, values in series.items()}
        rows, gaps = compute_annual_rows(series, periods)
        info = loaded.get("info") or {}
        if not rows:
            return {
                "symbol": symbol,
                "warning": "Yahoo Finance did not return statement line items for this ticker.",
                "gaps": gaps or ["Annual financial statements: no line items were returned."],
                "retrieved_at_utc": _now(),
                "source": "Yahoo Finance",
            }
        return {
            "symbol": symbol,
            "currency": info.get("financialCurrency") or info.get("currency"),
            "line_items": line_items,
            "periods": periods,
            "statements": reported,
            "annual_metrics": rows,
            "gaps": gaps,
            "retrieved_at_utc": _now(),
            "source": "Yahoo Finance annual financial statements",
            "methodology": (
                "Growth rates, margins, returns, leverage and cash-flow ratios are calculated in Python "
                "from the annual line items. Year-on-year rates require a positive prior-period base. "
                "Return on equity and return on assets use the average of the current and prior ending "
                "balances when both exist."
            ),
        }
    except Exception as exc:
        return {"symbol": symbol, "error": f"Financial statements unavailable: {exc}", "gaps": [str(exc)]}


def _select_benchmark(symbol: str) -> tuple[str, str]:
    upper = symbol.upper()
    for suffixes, benchmark in BENCHMARKS:
        if upper.endswith(suffixes):
            return benchmark
    return "^GSPC", "S&P 500"


def _close_series(frame: Any) -> Any:
    if frame is None or getattr(frame, "empty", True) or "Close" not in getattr(frame, "columns", []):
        return None
    closes = frame["Close"].dropna()
    if closes.empty:
        return None
    if getattr(closes.index, "tz", None) is not None:
        closes = closes.copy()
        closes.index = closes.index.tz_convert("UTC").tz_localize(None)
    return closes.sort_index()


def _window_return(closes: Any, asof: datetime, days: int) -> float | None:
    target = asof - timedelta(days=days)
    eligible = closes[closes.index <= target]
    if eligible.empty:
        return None
    start = to_float(eligible.iloc[-1])
    end = to_float(closes.iloc[-1])
    if start is None or end is None or start <= 0:
        return None
    return end / start - 1.0


def _rebased_weekly(stock: Any, benchmark: Any | None) -> list[dict[str, Any]]:
    weekly_stock = stock.resample("W-FRI").last().dropna()
    if benchmark is None:
        if weekly_stock.empty:
            return []
        base = to_float(weekly_stock.iloc[0])
        if not base:
            return []
        return [
            {"date": index.strftime("%Y-%m-%d"), "stock": round(float(value) / base * 100, 2), "benchmark": None}
            for index, value in weekly_stock.items()
        ]
    weekly_bench = benchmark.resample("W-FRI").last().dropna()
    aligned = weekly_stock.to_frame("stock").join(weekly_bench.to_frame("benchmark"), how="inner").dropna()
    if aligned.empty:
        return []
    stock_base = float(aligned["stock"].iloc[0])
    bench_base = float(aligned["benchmark"].iloc[0])
    if stock_base <= 0 or bench_base <= 0:
        return []
    rows = []
    for index, row in aligned.iterrows():
        rows.append({
            "date": index.strftime("%Y-%m-%d"),
            "stock": round(float(row["stock"]) / stock_base * 100, 2),
            "benchmark": round(float(row["benchmark"]) / bench_base * 100, 2),
        })
    return rows


def get_price_performance(symbol: str) -> dict[str, Any]:
    """Trailing price returns and a benchmark comparison, calculated from daily closes."""
    benchmark_symbol, benchmark_name = _select_benchmark(symbol)
    try:
        stock = _close_series(_history(symbol, "5y"))
        if stock is None:
            return {"symbol": symbol, "error": "No price history returned.", "gaps": ["Share-price history: Yahoo Finance returned no daily closes."]}
        benchmark = _close_series(_history(benchmark_symbol, "5y"))
        asof = stock.index[-1].to_pydatetime()
        windows = (
            ("1 month", 30),
            ("3 months", 91),
            ("6 months", 182),
            ("1 year", 365),
            ("3 years", 365 * 3),
            ("5 years", 365 * 5),
        )
        returns = []
        legacy_percent: dict[str, float | None] = {}
        for label, days in windows:
            stock_return = _window_return(stock, asof, days)
            bench_return = _window_return(benchmark, asof, days) if benchmark is not None else None
            excess = None if stock_return is None or bench_return is None else stock_return - bench_return
            returns.append({
                "window": label,
                "stock": stock_return,
                "benchmark": bench_return,
                "excess": excess,
            })
            legacy_key = label.replace(" ", "_")
            legacy_percent[legacy_key] = None if stock_return is None else round(stock_return * 100, 2)

        year_ago = asof - timedelta(days=365)
        trailing_year = stock[stock.index >= year_ago]
        range_source = trailing_year if not trailing_year.empty else stock
        gaps = []
        if benchmark is None:
            gaps.append(f"Benchmark ({benchmark_name}): price history was not available, so relative performance was not calculated.")
        missing_share = [item["window"] for item in returns if item["stock"] is None]
        missing_benchmark = [item["window"] for item in returns if item["stock"] is not None and item["benchmark"] is None]
        if missing_share:
            gaps.append("Share-price return for " + ", ".join(missing_share) + ": not enough daily history, so the window is marked n.a.")
        if missing_benchmark:
            gaps.append("Benchmark return for " + ", ".join(missing_benchmark) + ": not enough index history, so the comparison is marked n.a.")

        return {
            "symbol": symbol,
            "latest_available_date": asof.strftime("%Y-%m-%d"),
            "latest_close": round(float(stock.iloc[-1]), 4),
            "period_high": round(float(range_source.max()), 4),
            "period_low": round(float(range_source.min()), 4),
            "high_low_window": "trailing 52 weeks" if not trailing_year.empty else "available history",
            "observation_count": int(len(stock)),
            "history_start": stock.index[0].strftime("%Y-%m-%d"),
            "benchmark_symbol": benchmark_symbol,
            "benchmark_name": benchmark_name,
            "returns": returns,
            "rebased_weekly": _rebased_weekly(stock, benchmark),
            "trailing_price_returns_percent": legacy_percent,
            "gaps": gaps,
            "currency_note": "Price currency follows the Yahoo Finance listing. Returns use that listing and are not currency-hedged.",
            "methodology": (
                "Price returns use auto-adjusted daily closes from Yahoo Finance. "
                "Each window compares the latest close with the last close on or before the same calendar offset. "
                "The benchmark difference is the share-price return minus the index price return. "
                "It is not a total return and it does not include dividends."
            ),
            "retrieved_at_utc": _now(),
            "source": "Yahoo Finance daily prices",
        }
    except Exception as exc:
        return {"symbol": symbol, "error": f"Price history unavailable: {exc}", "gaps": [f"Share-price history: {exc}"]}


def _strip_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()


def _news_search(query: str, limit: int) -> dict[str, Any]:
    url = (
        "https://news.google.com/rss/search?q="
        + quote_plus(query)
        + "&hl=en-GB&gl=GB&ceid=GB:en"
    )
    try:
        response = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 FinancialResearchAgent/1.0"})
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        items = []
        for entry in (feed.entries or [])[:limit]:
            title = _strip_html(entry.get("title") or "")
            if not title:
                continue
            items.append({
                "title": title,
                "published": entry.get("published") or "",
                "source": (entry.get("source") or {}).get("title") or "",
                "url": entry.get("link") or "",
            })
        return {
            "query": query,
            "news": items,
            "source": "Google News RSS",
            "source_url": url,
            "retrieved_at_utc": _now(),
        }
    except Exception as exc:
        return {
            "query": query,
            "error": f"News search unavailable: {exc}",
            "news": [],
            "source": "Google News RSS",
            "retrieved_at_utc": _now(),
        }


def search_company_news(company_name: str) -> dict[str, Any]:
    """Recent public headlines for a company from Google News RSS."""
    name = (company_name or "").strip()
    if not name:
        return {"error": "A company name is required.", "news": []}
    result = _news_search(f'"{name}" (earnings OR revenue OR guidance OR results OR shares)', 8)
    result["company"] = name
    return result


def search_sector_news(sector: str, industry: str = "") -> dict[str, Any]:
    """Recent headlines for the company's sector or industry."""
    sector = (sector or "").strip()
    industry = (industry or "").strip()
    subject = industry or sector
    if not subject:
        return {"error": "Sector classification was not available.", "news": [], "gaps": ["Sector news: no sector or industry was returned with the company profile."]}
    result = _news_search(f'"{subject}" (market OR stocks OR outlook OR demand)', 6)
    result["sector"] = sector
    result["industry"] = industry
    return result


def _log(entries: list[dict[str, Any]], tool: str, payload: dict[str, Any]) -> None:
    status = "completed"
    if payload.get("error") or payload.get("warning"):
        status = "returned a data issue"
    entries.append({"tool": tool, "status": status, "fallback": False})


def build_research_dossier(query: str, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Retrieve public data and calculate the research figures for one company."""
    retrieved_at = _now()
    tool_log: list[dict[str, Any]] = []
    gaps: list[str] = []

    def step(message: str) -> None:
        if progress:
            progress(message)

    step("Resolving the company to a listed ticker…")
    lookup = resolve_company(query)
    _log(tool_log, "lookup_company", lookup)
    if lookup.get("error") or not lookup.get("symbol"):
        return {
            "ok": False,
            "error": lookup.get("error") or "The company could not be resolved.",
            "query": query,
            "lookup": lookup,
            "retrieved_at_utc": retrieved_at,
            "tool_log": tool_log,
            "gaps": [lookup.get("error") or "Company lookup failed."],
        }

    symbol = str(lookup["symbol"])
    step(f"Retrieving the company profile for {symbol}…")
    snapshot = get_company_snapshot(symbol)
    _log(tool_log, "get_company_snapshot", snapshot)
    if snapshot.get("error"):
        gaps.append(snapshot["error"])

    step("Retrieving annual financial statements…")
    financials = get_financial_statements(symbol)
    _log(tool_log, "get_financial_statements", financials)
    gaps.extend(financials.get("gaps") or [])
    if financials.get("error"):
        gaps.append(financials["error"])
    if financials.get("warning"):
        gaps.append(financials["warning"])

    step("Calculating valuation multiples from the retrieved figures…")
    annual_rows = financials.get("annual_metrics") or []
    market = {
        "market_cap": snapshot.get("market_cap"),
        "enterprise_value": snapshot.get("enterprise_value"),
        "price": snapshot.get("current_price"),
        "shares_outstanding": snapshot.get("shares_outstanding"),
        "dividend_rate": snapshot.get("dividend_rate"),
        "trailing_dividend_yield": snapshot.get("trailing_dividend_yield"),
        "beta": snapshot.get("beta"),
        "vendor": snapshot.get("vendor") or {},
    }
    valuation, valuation_gaps = compute_valuation(market, annual_rows[0] if annual_rows else None)
    gaps.extend(valuation_gaps)
    tool_log.append({"tool": "compute_financial_metrics", "status": "completed", "fallback": False})

    step("Retrieving share-price history and the benchmark…")
    prices = get_price_performance(symbol)
    _log(tool_log, "get_price_performance", prices)
    gaps.extend(prices.get("gaps") or [])
    if prices.get("error"):
        gaps.append(prices["error"])

    company_name = snapshot.get("company_name") or lookup.get("name") or query
    step("Retrieving recent company headlines…")
    company_news = search_company_news(str(company_name))
    _log(tool_log, "search_company_news", company_news)
    if company_news.get("error"):
        gaps.append(company_news["error"])
    elif not company_news.get("news"):
        gaps.append("Company news: the news feed returned no headlines.")

    step("Retrieving recent sector headlines…")
    sector_news = search_sector_news(str(snapshot.get("sector") or ""), str(snapshot.get("industry") or ""))
    _log(tool_log, "search_sector_news", sector_news)
    if sector_news.get("error"):
        gaps.append(sector_news["error"])
    elif not sector_news.get("news"):
        gaps.append("Sector news: the news feed returned no headlines.")

    # Preserve order while dropping repeated gap sentences.
    unique_gaps: list[str] = []
    seen: set[str] = set()
    for gap in gaps:
        text = str(gap).strip()
        if text and text not in seen:
            seen.add(text)
            unique_gaps.append(text)

    currency = snapshot.get("currency")
    financial_currency = snapshot.get("financial_currency") or currency
    sources = [
        {
            "name": "Yahoo Finance",
            "detail": "Profile, annual financial statements, quote and daily prices",
            "url": snapshot.get("source_url") or f"https://finance.yahoo.com/quote/{symbol}",
        },
        {
            "name": "Google News RSS",
            "detail": "Company and sector headlines",
            "url": company_news.get("source_url") or "https://news.google.com",
        },
    ]
    return {
        "ok": True,
        "query": query,
        "retrieved_at_utc": retrieved_at,
        "identity": {
            "symbol": symbol,
            "name": company_name,
            "exchange": snapshot.get("exchange") or lookup.get("exchange"),
            "quote_type": snapshot.get("quote_type") or lookup.get("quote_type"),
            "sector": snapshot.get("sector"),
            "industry": snapshot.get("industry"),
            "country": snapshot.get("country"),
            "website": snapshot.get("website"),
            "employees": snapshot.get("employees"),
            "summary": snapshot.get("business_summary"),
            "alternatives": lookup.get("alternatives") or [],
        },
        "currency": currency,
        "financial_currency": financial_currency,
        "market": {
            "price": snapshot.get("current_price") or prices.get("latest_close"),
            "price_time_utc": snapshot.get("price_time_utc"),
            "price_date": prices.get("latest_available_date"),
            "market_cap": valuation.get("market_cap"),
            "market_cap_basis": valuation.get("market_cap_basis"),
            "shares_outstanding": snapshot.get("shares_outstanding"),
            "enterprise_value": valuation.get("enterprise_value"),
            "beta": valuation.get("beta"),
            "period_high": prices.get("period_high"),
            "period_low": prices.get("period_low"),
            "high_low_window": prices.get("high_low_window"),
        },
        "annual_metrics": annual_rows,
        "line_items": financials.get("line_items") or {},
        "statement_periods": financials.get("periods") or [],
        "valuation": valuation,
        "price": prices,
        "news": {"company": company_news.get("news") or [], "sector": sector_news.get("news") or []},
        "gaps": unique_gaps,
        "sources": sources,
        "tool_log": tool_log,
        "methodology": {
            "statements": financials.get("methodology"),
            "price": prices.get("methodology"),
            "currency_note": (
                f"Statement figures are in {financial_currency}. Share prices are in {currency}."
                if currency and financial_currency and currency != financial_currency
                else f"Figures are in {financial_currency or currency or 'the listing currency'}."
            ),
        },
    }


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_company",
            "description": "Find the Yahoo Finance ticker for a company name, or validate a ticker. Use this before the other company tools.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "Company name or ticker symbol"}}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_company_snapshot",
            "description": "Get the company profile, sector, reporting currency and quoted market fields for a Yahoo Finance ticker.",
            "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_financial_statements",
            "description": "Retrieve annual income-statement, balance-sheet and cash-flow line items, plus growth, margin, return and leverage ratios already calculated in Python.",
            "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_price_performance",
            "description": "Calculate trailing share-price returns and the difference versus the regional equity benchmark from Yahoo Finance daily prices.",
            "parameters": {"type": "object", "properties": {"symbol": {"type": "string"}}, "required": ["symbol"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_company_news",
            "description": "Search recent public headlines about a company and return titles, dates, sources and links.",
            "parameters": {"type": "object", "properties": {"company_name": {"type": "string"}}, "required": ["company_name"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_sector_news",
            "description": "Search recent public headlines about a sector or industry.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sector": {"type": "string"},
                    "industry": {"type": "string"},
                },
                "required": ["sector"],
            },
        },
    },
]


def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a research tool. Failures return an error payload rather than raising."""
    try:
        arguments = arguments or {}
        if name == "lookup_company":
            return resolve_company(str(arguments.get("query", "")))
        if name == "get_company_snapshot":
            return get_company_snapshot(str(arguments.get("symbol", "")))
        if name == "get_financial_statements":
            return get_financial_statements(str(arguments.get("symbol", "")))
        if name == "get_price_performance":
            return get_price_performance(str(arguments.get("symbol", "")))
        if name == "search_company_news":
            return search_company_news(str(arguments.get("company_name", "")))
        if name == "search_sector_news":
            return search_sector_news(str(arguments.get("sector", "")), str(arguments.get("industry", "")))
        return {"error": f"Unknown tool: {name}"}
    except Exception as exc:
        return {"error": f"Tool {name} failed: {exc}"}
