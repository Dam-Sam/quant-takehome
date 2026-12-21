## Asset types

Plain-language definitions of every type of investment in the dashboard, with real-world examples of what each
holds. The fund names in the data (Fund1–Fund11) are anonymous, so the examples show the *kind* of thing each fund
invests in, not its actual holdings.

### The basics
| Term | Meaning |
|---|---|
| **Equity** | Ownership. A share (stock) is a small piece of a company. You profit if the company grows and pays dividends, and lose if it shrinks. |
| **Fixed income** | Lending. A bond is a loan to a government or company that pays a set interest on a schedule and repays the loan on a set date. |
| **Alternatives** | Anything outside ordinary stocks and bonds: private companies, private loans, physical assets like toll roads, or funds that use special trading strategies. |
| **Cash / risk-free rate** | Short-term, very safe lending (e.g. 3-month government T-bills). The return everyone can earn without taking real risk, and the yardstick other investments are judged against. |
| **Volatility** | How much an investment's value swings up and down. Higher volatility means a bumpier ride. |
| **Correlation** | Whether two investments tend to move together (+1), independently (0) or in opposite directions (−1). Holding things that don't move together smooths out a portfolio. |

### Equity
Stocks are the main growth engine of a portfolio: the highest long-run returns, but also the biggest swings and the
deepest falls.

| Fund | Asset type | Definition | Examples |
|---|---|---|---|
| Fund1 | **US Equity** | Shares of companies based in the United States, the world's largest stock market. | Apple, Microsoft, Amazon, JPMorgan, Johnson & Johnson; index: S&P 500. |
| Fund5 | **International Equity** | Shares of companies in developed markets *outside* North America, mainly Europe, Japan and Australia. Adds exposure to other economies and currencies. | Nestlé (Switzerland), Toyota (Japan), ASML (Netherlands), BHP (Australia); index: MSCI EAFE. |
| Fund6 | **Canadian Equity** | Shares of companies based in Canada. The market is heavy in banks, energy and mining. | Royal Bank of Canada, TD Bank, Enbridge, Canadian National Railway, Shopify; index: S&P/TSX Composite. |
| Fund8 | **Global Equity** | Shares of companies anywhere in the world, chosen without a home-country limit. Usually about 60% US, so it overlaps with the funds above. | A mix such as Microsoft, Nestlé, Toyota and Samsung; index: MSCI World or MSCI ACWI. |

### Fixed Income
Bonds pay regular interest and swing far less than stocks. They add stability and income rather than growth. Their
prices fall when interest rates rise (an existing bond paying 2% is worth less once new bonds pay 5%), and the longer
the bond, the bigger the effect.

| Fund | Asset type | Definition | Examples |
|---|---|---|---|
| Fund9 | **Sovereign** | Bonds issued by national governments. Very unlikely to default, so they pay the lowest interest of the three. The main risk is interest rates moving. | Government of Canada bonds, US Treasury notes and bonds, German Bunds. |
| Fund7 | **Corporate** (investment grade) | Bonds issued by financially solid companies, rated BBB− or better. They pay a bit more than government bonds (the *credit spread*) because a company, unlike a government, can go bankrupt. | Bonds from Bell Canada, Royal Bank of Canada, Apple, Walmart. |
| Fund10 | **High Yield** ("junk bonds") | Bonds from companies with weaker finances, rated BB+ or lower. They pay much more interest to make up for a real chance of default, and behave partly like stocks: they tend to fall when the economy weakens. | Bonds from heavily indebted companies, e.g. businesses bought with borrowed money by private equity firms, or once-strong companies that have been downgraded. |

### Alternatives
Investments that behave differently from public stocks and bonds. Three of the four are **private**: they aren't
traded on an exchange, are valued only occasionally by appraisal, and usually lock your money up for years.

| Fund | Asset type | Definition | Examples |
|---|---|---|---|
| Fund2 | **Private Equity** | Ownership of companies that aren't listed on a stock exchange. Managers buy businesses, try to improve them over several years, then sell them or list them on an exchange. | Buyouts by firms such as Blackstone, KKR or Onex; venture capital stakes in start-ups. |
| Fund3 | **Private Credit** | Loans made directly to companies by investment funds instead of banks or the bond market. Usually floating-rate, so the interest rises with interest rates. | A fund lending $200M to a mid-sized software company to pay for an acquisition. |
| Fund4 | **Private Infrastructure** | Ownership of essential physical assets with long-term, often inflation-linked income. | Toll roads (Highway 407 ETR), airports, pipelines, power plants, wind and solar farms, cell towers. |
| Fund11 | **Liquid Alternative** | Hedge-fund-style strategies offered in a fund you can buy or sell daily. Aim for steady returns that don't depend on the stock market going up. | Long/short equity (buy some stocks, bet against others), market-neutral, managed futures, global macro. |

**Why the private funds look so smooth.** Private assets have no daily market price, so their values are estimated
periodically. In this data Funds 2–4 report a quarterly return spread evenly over three months. That makes them look
far steadier than they really are, so their volatility and drawdowns understate the true risk.

### Benchmarks
| Series | What it appears to be | Used for |
|---|---|---|
| **Benchmark_Index1** | A balanced multi-asset index, a mix of stocks and bonds. | The default comparison for "how did the portfolio do?" |
| **Benchmark_Index2** | Cash / short-term government lending (very small, steady returns that follow interest rates). | The default risk-free rate in Sharpe and Sortino. It can also be chosen as a benchmark. |

The data files don't say what the indices are. These descriptions come from how their returns behave.

### How they behaved in this data (Jul 2020 – Nov 2026)
| Fund | Asset type | Annualized return | Annual volatility | Worst month | Largest fall | Correlation with US Equity |
|---|---|---|---|---|---|---|
| Fund1 | US Equity | 19.0% | 15.7% | −9.7% | −19.0% | 1.00 |
| Fund5 | International Equity | 13.1% | 15.0% | −15.4% | −24.5% | 0.44 |
| Fund6 | Canadian Equity | 14.2% | 13.5% | −18.8% | −23.7% | 0.46 |
| Fund8 | Global Equity | 15.1% | 13.4% | −11.0% | −19.4% | 0.85 |
| Fund9 | Sovereign | 3.4% | 5.6% | −8.1% | −9.5% | 0.52 |
| Fund7 | Corporate | 7.3% | 5.8% | −6.8% | −7.8% | 0.61 |
| Fund10 | High Yield | 6.7% | 8.5% | −15.7% | −17.6% | 0.52 |
| Fund2 | Private Equity\* | 14.2% | 6.2% | −3.3% | −11.1% | 0.20 |
| Fund3 | Private Credit\* | 9.1% | 2.8% | −0.9% | −2.7% | −0.08 |
| Fund4 | Private Infrastructure\* | 7.2% | 5.3% | −3.8% | −12.4% | −0.11 |
| Fund11 | Liquid Alternative | 8.0% | 4.6% | −6.8% | −7.4% | 0.50 |
| — | Benchmark_Index1 | 11.0% | 7.9% | −7.7% | −11.2% | 0.79 |
| — | Benchmark_Index2 (cash) | 2.5% | 0.6% | −0.1% | −0.1% | 0.03 |

\* Smoothed returns: the true volatility, worst month and correlation are likely higher than shown.

Note that in this period the government bond fund moved *with* stocks (correlation 0.52) rather than against them,
so the Fixed Income funds steadied portfolios mainly by swinging less, not by rising when stocks fell.
