"""Text-to-SQL accuracy and latency benchmark across all 8 financial analysis pillars."""

import time
from ai_stock_analyst.analyst_engine import DEFAULT_MODEL, generate_and_execute_sql

BENCHMARK_QUESTIONS = [
    ("Price & Trends", "Compare the YTD percentage return of NVDA, AAPL, MSFT, and SPY."),
    ("Price & Trends", "Show AAPL's daily closing price and 20-day moving average over the last 90 days."),
    ("Risk & Volatility", "Rank all loaded stocks by average daily high-low range percentage over the last 90 days."),
    ("Risk & Volatility", "Which 5 trading days had the largest single-day percentage drop for NVDA?"),
    ("Profitability", "Compare latest-quarter revenue and net profit margin across all non-ETF companies."),
    ("Balance Sheet & FCF", "Compare latest-quarter Free Cash Flow margin and Debt-to-Equity across all companies."),
    ("Bank Accounting", "Compare Return on Equity (net income divided by stockholders equity) and price-to-book for JPM and GS."),
    ("Valuation", "Compare average trailing P/E, forward P/E, and total market cap by sector."),
    ("Consensus Targets", "Which stocks have the highest implied upside to Wall Street's mean price target?"),
    ("Earnings Surprises", "Which companies beat EPS estimates in their most recent earnings reports and by what percentage?"),
    ("Dividends", "Which stocks paid the highest total dividends per share over the last 12 months?"),
    ("News Catalysts", "Show the 5 most recent news headlines and publishers for AAPL and NVDA."),
]


def run_benchmark(model_name: str = DEFAULT_MODEL, pause_s: float = 2.0) -> None:
    total = len(BENCHMARK_QUESTIONS)
    passed = 0
    first_pass = 0
    recovered = 0
    latencies: list[int] = []

    print(f"Running {total}-question Text-to-SQL benchmark with model: {model_name}\n")

    for idx, (pillar, question) in enumerate(BENCHMARK_QUESTIONS, start=1):
        start = time.perf_counter()
        try:
            _, sql, df, attempts = generate_and_execute_sql(question, model_name=model_name)
            ms = int((time.perf_counter() - start) * 1000)
            latencies.append(ms)
            ok = len(df) > 0
            if ok:
                passed += 1
                if attempts == 1:
                    first_pass += 1
                else:
                    recovered += 1
            status = "PASS" if ok else "EMPTY"
            print(f"[{idx:02d}/{total}] {status:<5} | {pillar:<19} | att={attempts} | rows={len(df):<3} | {ms}ms")
        except Exception as exc:
            ms = int((time.perf_counter() - start) * 1000)
            print(f"[{idx:02d}/{total}] FAIL  | {pillar:<19} | {ms}ms | {exc}")

        if idx < total:
            time.sleep(pause_s)

    avg_ms = int(sum(latencies) / len(latencies)) if latencies else 0
    print("\n=== BENCHMARK SUMMARY ===")
    print(f"Execution Success (non-empty): {passed}/{total} ({passed / total * 100:.1f}%)")
    print(f"First-Pass Accuracy:           {first_pass}/{total} ({first_pass / total * 100:.1f}%)")
    print(f"Self-Correction Recoveries:    {recovered}")
    print(f"Average SQL Latency:           {avg_ms} ms")


if __name__ == "__main__":
    run_benchmark()