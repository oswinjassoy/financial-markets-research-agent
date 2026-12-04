"""Ratio and growth calculations for retrieved financial statements.

Every figure produced here is derived from numbers supplied by the caller.
Missing or unusable inputs stay empty and carry a short reason. Nothing in
this module fetches data or asks a language model for a number.

Ratios are decimals: 0.125 means 12.5%.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def growth_rate(current: Any, prior: Any) -> tuple[float | None, str | None]:
    """Year-on-year change. A non-positive base is not treated as a growth rate."""
    latest = to_float(current)
    base = to_float(prior)
    if latest is None or base is None:
        return None, "missing input"
    if base <= 0:
        return None, "not meaningful because the prior-period base is not positive"
    return latest / base - 1.0, None


def ratio(
    numerator: Any,
    denominator: Any,
    *,
    require_positive_denominator: bool = False,
) -> tuple[float | None, str | None]:
    num = to_float(numerator)
    den = to_float(denominator)
    if num is None or den is None:
        return None, "missing input"
    if den == 0 or (require_positive_denominator and den <= 0):
        return None, "not meaningful because the denominator is not positive"
    return num / den, None


def average(current: Any, prior: Any) -> tuple[float | None, str]:
    """Average of two balances. Falls back to the current balance when the prior is missing."""
    latest = to_float(current)
    previous = to_float(prior)
    if latest is None:
        return None, "unavailable"
    if previous is None:
        return latest, "ending balance only"
    return (latest + previous) / 2.0, "average of the current and prior ending balances"


def _value(series: dict[str, dict[str, float]], key: str, period: str | None) -> float | None:
    if not period:
        return None
    return to_float(series.get(key, {}).get(period))


def compute_annual_rows(series: dict[str, dict[str, float]], periods: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Build one metrics row per reporting period, newest period first.

    `series` maps a metric name to {period: value}. `periods` must already be
    sorted newest first. Prior-period comparisons use the next item in that list.
    """
    rows: list[dict[str, Any]] = []
    for index, period in enumerate(periods):
        prior = periods[index + 1] if index + 1 < len(periods) else None

        def cur(key: str, _period: str = period) -> float | None:
            return _value(series, key, _period)

        def prev(key: str, _prior: str | None = prior) -> float | None:
            return _value(series, key, _prior)

        revenue_yoy, revenue_yoy_note = growth_rate(cur("revenue"), prev("revenue"))
        operating_yoy, operating_yoy_note = growth_rate(cur("operating_income"), prev("operating_income"))
        net_yoy, net_yoy_note = growth_rate(cur("net_income"), prev("net_income"))
        gross_margin, gross_margin_note = ratio(cur("gross_profit"), cur("revenue"), require_positive_denominator=True)
        operating_margin, operating_margin_note = ratio(cur("operating_income"), cur("revenue"), require_positive_denominator=True)
        net_margin, net_margin_note = ratio(cur("net_income"), cur("revenue"), require_positive_denominator=True)
        ebitda_margin, ebitda_margin_note = ratio(cur("ebitda"), cur("revenue"), require_positive_denominator=True)

        equity_base, equity_basis = average(cur("equity"), prev("equity"))
        asset_base, asset_basis = average(cur("total_assets"), prev("total_assets"))
        roe, roe_note = ratio(cur("net_income"), equity_base, require_positive_denominator=True)
        roa, roa_note = ratio(cur("net_income"), asset_base, require_positive_denominator=True)
        if roe is None and roe_note == "missing input" and cur("net_income") is not None and equity_base is None:
            roe_note = "stockholders' equity was not available"
        if equity_basis == "ending balance only" and roe is not None:
            roe_note = "ending equity only; a prior period was not available for an average"

        asset_turnover, asset_turnover_note = ratio(cur("revenue"), asset_base, require_positive_denominator=True)
        current_ratio, current_ratio_note = ratio(cur("current_assets"), cur("current_liabilities"), require_positive_denominator=True)
        debt_to_equity, debt_to_equity_note = ratio(cur("total_debt"), cur("equity"), require_positive_denominator=True)
        debt_to_assets, debt_to_assets_note = ratio(cur("total_debt"), cur("total_assets"), require_positive_denominator=True)

        cash = cur("cash")
        debt = cur("total_debt")
        net_debt = None if cash is None or debt is None else debt - cash

        fcf_margin, fcf_margin_note = ratio(cur("free_cash_flow"), cur("revenue"), require_positive_denominator=True)
        cash_conversion, cash_conversion_note = ratio(cur("operating_cash_flow"), cur("net_income"), require_positive_denominator=True)

        interest = cur("interest_expense")
        interest_coverage = None
        interest_coverage_note = "interest expense was not reported"
        if interest is not None and abs(interest) > 0:
            interest_coverage, interest_coverage_note = ratio(cur("operating_income"), abs(interest), require_positive_denominator=True)
        elif interest is not None:
            interest_coverage_note = "interest expense is zero"

        tax_rate, tax_rate_note = ratio(cur("tax_provision"), cur("pretax_income"), require_positive_denominator=True)
        invested_base, invested_basis = average(cur("invested_capital"), prev("invested_capital"))
        invested_is_proxy = False
        if invested_base is None:
            equity_now, debt_now = cur("equity"), cur("total_debt")
            equity_then, debt_then = prev("equity"), prev("total_debt")
            if equity_now is not None and debt_now is not None:
                current_capital = equity_now + debt_now
                prior_capital = None
                if equity_then is not None and debt_then is not None:
                    prior_capital = equity_then + debt_then
                invested_base, invested_basis = average(current_capital, prior_capital)
                invested_is_proxy = invested_base is not None

        roic = None
        roic_note = "invested capital or operating income was not available"
        roic_basis = invested_basis
        if cur("operating_income") is not None and invested_base is not None and invested_base > 0:
            if tax_rate is not None and 0 <= tax_rate <= 0.5:
                nopat = cur("operating_income") * (1.0 - tax_rate)
                roic = nopat / invested_base
                roic_note = None
                roic_basis = (
                    f"operating income × (1 − effective tax rate) / {invested_basis}"
                    + (" of equity + total debt" if invested_is_proxy else " of reported invested capital")
                )
            else:
                roic_note = "effective tax rate was missing or outside 0–50%, so ROIC was not calculated"

        rows.append({
            "period": period,
            "revenue": cur("revenue"),
            "revenue_yoy": revenue_yoy,
            "revenue_yoy_note": revenue_yoy_note if revenue_yoy is None else None,
            "gross_profit": cur("gross_profit"),
            "operating_income": cur("operating_income"),
            "operating_income_yoy": operating_yoy,
            "operating_income_yoy_note": operating_yoy_note if operating_yoy is None else None,
            "ebitda": cur("ebitda"),
            "net_income": cur("net_income"),
            "net_income_yoy": net_yoy,
            "net_income_yoy_note": net_yoy_note if net_yoy is None else None,
            "gross_margin": gross_margin,
            "gross_margin_note": gross_margin_note if gross_margin is None else None,
            "operating_margin": operating_margin,
            "operating_margin_note": operating_margin_note if operating_margin is None else None,
            "ebitda_margin": ebitda_margin,
            "ebitda_margin_note": ebitda_margin_note if ebitda_margin is None else None,
            "net_margin": net_margin,
            "net_margin_note": net_margin_note if net_margin is None else None,
            "total_assets": cur("total_assets"),
            "total_liabilities": cur("total_liabilities"),
            "equity": cur("equity"),
            "total_debt": cur("total_debt"),
            "cash": cash,
            "net_debt": net_debt,
            "current_assets": cur("current_assets"),
            "current_liabilities": cur("current_liabilities"),
            "current_ratio": current_ratio,
            "current_ratio_note": current_ratio_note if current_ratio is None else None,
            "debt_to_equity": debt_to_equity,
            "debt_to_equity_note": debt_to_equity_note if debt_to_equity is None else None,
            "debt_to_assets": debt_to_assets,
            "debt_to_assets_note": debt_to_assets_note if debt_to_assets is None else None,
            "operating_cash_flow": cur("operating_cash_flow"),
            "capital_expenditure": cur("capital_expenditure"),
            "free_cash_flow": cur("free_cash_flow"),
            "fcf_margin": fcf_margin,
            "fcf_margin_note": fcf_margin_note if fcf_margin is None else None,
            "cash_conversion": cash_conversion,
            "cash_conversion_note": cash_conversion_note if cash_conversion is None else None,
            "interest_coverage": interest_coverage,
            "interest_coverage_note": interest_coverage_note if interest_coverage is None else None,
            "roe": roe,
            "roe_note": roe_note if roe is None else (roe_note if roe_note and "ending equity" in roe_note else None),
            "roe_basis": equity_basis if roe is not None else None,
            "roa": roa,
            "roa_note": roa_note if roa is None else None,
            "roa_basis": asset_basis if roa is not None else None,
            "asset_turnover": asset_turnover,
            "asset_turnover_note": asset_turnover_note if asset_turnover is None else None,
            "roic": roic,
            "roic_note": roic_note if roic is None else None,
            "roic_basis": roic_basis if roic is not None else None,
        })

    gaps = _coverage_gaps(rows)
    return rows, gaps


def _coverage_gaps(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return ["Annual financial statements: no reporting periods were returned."]
    checks = [
        ("revenue", "Revenue"),
        ("operating_income", "Operating income"),
        ("net_income", "Net income"),
        ("gross_margin", "Gross margin"),
        ("operating_margin", "Operating margin"),
        ("net_margin", "Net margin"),
        ("total_assets", "Total assets"),
        ("total_liabilities", "Total liabilities"),
        ("equity", "Stockholders' equity"),
        ("total_debt", "Total debt"),
        ("cash", "Cash"),
        ("current_ratio", "Current ratio"),
        ("debt_to_equity", "Debt to equity"),
        ("operating_cash_flow", "Operating cash flow"),
        ("capital_expenditure", "Capital expenditure"),
        ("free_cash_flow", "Free cash flow"),
        ("roe", "Return on equity"),
        ("roa", "Return on assets"),
        ("roic", "Return on invested capital"),
        ("interest_coverage", "Interest coverage"),
    ]
    gaps: list[str] = []
    for key, label in checks:
        if all(row.get(key) is None for row in rows):
            note = next((row.get(f"{key}_note") for row in rows if row.get(f"{key}_note")), None)
            if note and note != "missing input":
                gaps.append(f"{label}: {note}.")
            else:
                gaps.append(f"{label}: not available in the retrieved statements.")
    return gaps


def compute_valuation(market: dict[str, Any], latest: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    """Valuation multiples from a market quote and the latest annual row.

    Fiscal-year multiples use the latest annual earnings, equity or free cash
    flow. They are not trailing-twelve-month multiples. Vendor fields are
    passed through only when Yahoo Finance supplied them, and they are labelled
    as vendor quotes.
    """
    latest = latest or {}
    gaps: list[str] = []
    market_cap = to_float(market.get("market_cap"))
    price = to_float(market.get("price"))
    shares = to_float(market.get("shares_outstanding"))
    dividend_rate = to_float(market.get("dividend_rate"))

    if market_cap is None and price is not None and shares is not None:
        market_cap = price * shares
        market_cap_basis = "latest price × shares outstanding"
    elif market_cap is not None:
        market_cap_basis = "quoted by Yahoo Finance"
    else:
        market_cap_basis = None
        gaps.append("Market capitalisation: not available, and it could not be computed from price and shares.")

    pe, pe_note = ratio(market_cap, latest.get("net_income"), require_positive_denominator=True)
    if pe is None:
        pe_note = "latest annual net income was missing or not positive" if latest.get("net_income") is None or (to_float(latest.get("net_income")) or 0) <= 0 else pe_note
        gaps.append(f"Price to latest-fiscal-year earnings: {pe_note}.")
    pb, pb_note = ratio(market_cap, latest.get("equity"), require_positive_denominator=True)
    if pb is None:
        gaps.append("Price to book: market capitalisation or positive stockholders' equity was not available.")
    fcf_yield, fcf_note = ratio(latest.get("free_cash_flow"), market_cap, require_positive_denominator=True)
    if fcf_yield is None:
        gaps.append("Free-cash-flow yield: free cash flow or market capitalisation was not available.")
    earnings_yield, _ey_note = ratio(latest.get("net_income"), market_cap, require_positive_denominator=True)

    dividend_yield = None
    dividend_basis = None
    if dividend_rate is not None and price is not None and price > 0:
        dividend_yield = dividend_rate / price
        dividend_basis = "annual dividend rate ÷ latest price"
    elif to_float(market.get("trailing_dividend_yield")) is not None:
        dividend_yield = to_float(market.get("trailing_dividend_yield"))
        dividend_basis = "trailing yield quoted by Yahoo Finance"
    else:
        gaps.append("Dividend yield: dividend rate and share price were not both available.")

    vendor = market.get("vendor") or {}

    def vendor_value(key: str, label: str) -> float | None:
        value = to_float(vendor.get(key))
        if value is None:
            gaps.append(f"{label}: not provided by Yahoo Finance.")
        return value

    result = {
        "market_cap": market_cap,
        "market_cap_basis": market_cap_basis,
        "price": price,
        "shares_outstanding": shares,
        "pe_latest_fiscal": pe,
        "pe_latest_fiscal_basis": "market capitalisation ÷ latest annual net income (not a trailing-twelve-month figure)",
        "pe_latest_fiscal_note": pe_note if pe is None else None,
        "price_to_book": pb,
        "price_to_book_basis": "market capitalisation ÷ latest stockholders' equity",
        "price_to_book_note": pb_note if pb is None else None,
        "fcf_yield": fcf_yield,
        "fcf_yield_basis": "latest annual free cash flow ÷ market capitalisation",
        "fcf_yield_note": fcf_note if fcf_yield is None else None,
        "earnings_yield": earnings_yield,
        "earnings_yield_basis": "latest annual net income ÷ market capitalisation",
        "dividend_yield": dividend_yield,
        "dividend_yield_basis": dividend_basis,
        "vendor_trailing_pe": vendor_value("trailing_pe", "Trailing P/E"),
        "vendor_forward_pe": vendor_value("forward_pe", "Forward P/E"),
        "vendor_price_to_book": vendor_value("price_to_book", "Yahoo Finance price to book"),
        "vendor_ev_to_ebitda": vendor_value("ev_to_ebitda", "EV / EBITDA"),
        "enterprise_value": to_float(market.get("enterprise_value")),
        "enterprise_value_basis": "quoted by Yahoo Finance" if to_float(market.get("enterprise_value")) is not None else None,
        "beta": to_float(market.get("beta")),
    }
    if result["enterprise_value"] is None:
        gaps.append("Enterprise value: not provided by Yahoo Finance. It was not estimated.")
    if result["beta"] is None:
        gaps.append("Beta: not provided by Yahoo Finance.")
    return result, gaps


def fmt_pct(value: Any, *, signed: bool = False, note: str | None = None) -> str:
    number = to_float(value)
    if number is None:
        if note and "not meaningful" in note:
            return "n.m."
        return "n.a."
    scaled = number * 100
    if signed:
        return f"{scaled:+.1f}%"
    return f"{scaled:.1f}%"


def fmt_pp(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "n.a."
    return f"{number * 100:+.1f} pp"


def fmt_multiple(value: Any, note: str | None = None) -> str:
    number = to_float(value)
    if number is None:
        if note and "not meaningful" in note:
            return "n.m."
        return "n.a."
    return f"{number:.2f}x"


def fmt_number(value: Any, digits: int = 2) -> str:
    number = to_float(value)
    if number is None:
        return "n.a."
    return f"{number:,.{digits}f}"


def fmt_millions(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "n.a."
    return f"{number / 1_000_000:,.1f}"


def fmt_compact(value: Any, currency: str | None = None) -> str:
    number = to_float(value)
    if number is None:
        return "n.a."
    sign = "-" if number < 0 else ""
    magnitude = abs(number)
    if magnitude >= 1_000_000_000_000:
        body = f"{magnitude / 1_000_000_000_000:.2f}tn"
    elif magnitude >= 1_000_000_000:
        body = f"{magnitude / 1_000_000_000:.2f}bn"
    elif magnitude >= 1_000_000:
        body = f"{magnitude / 1_000_000:.2f}m"
    else:
        body = f"{magnitude:,.2f}"
    if currency:
        return f"{sign}{currency} {body}"
    return sign + body


def fmt_period(iso_date: str | None) -> str:
    if not iso_date:
        return "n.a."
    try:
        return datetime.strptime(iso_date[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return iso_date


def fmt_count(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return "n.a."
    return f"{int(round(number)):,}"
