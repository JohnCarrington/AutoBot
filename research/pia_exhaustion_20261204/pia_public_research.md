# PIA First / Signal Centre: what is publicly known about its method (public web, read 4 Dec 2026)

Every claim below comes from a page I opened. Anything marked **[Inference]** is my own reading and is not stated by a source.

## 1. Organisation and analysts

- **History.** PIA First was founded in 2010. Signal Centre was "created in 2018 to focus on PIA First's analytical research arm" and to move into retail platforms. It describes itself as an "FCA Regulated provider of independent technical analysis and market research". Acuity Analytics, the parent of Acuity Trading, bought it on 22 Mar 2021, and the two companies remain independent. (https://www.financemagnates.com/forex/technology/acuity-trading-completes-first-acquisition-of-signalcentre/)
  - FinanceFeeds gives 2007 as the founding year instead (https://financefeeds.com/ig-group-launches-signal-centre-trade-ideas-ea-mt4/).
- **Rebrand.** The PIA First to Signal Centre rebrand was announced 14 Nov 2018. Steve O'Hare was then Managing Director. His only statement on method: "Our analysis is written by experts". (https://www.financemagnates.com/institutional-forex/technology/trading-analysis-firm-pia-first-rebrands-to-signal-centre)
- **Investing.com profile.** "PIA-First has been recognised amongst its peers as a leading provider of technical analysis-based trade idea provision". It lists signalcentre.com and a Sheffield address. (https://uk.investing.com/education/signal-centre)
- **People named in public sources.** None of these sources mentions ex-bank analysts.
  - **Steve O'Hare:** COO after the acquisition; quotes "award-winning technical-analysis based trade ideas". (Acuity and Finance Magnates pages above; https://acuitytrading.com/resource/signal-centre-team-kick-starts-their-expansion-plans)
  - **Jamie Pakenham Walsh:** joined the Technical Analysis team in Dec 2021 under the Kickstart scheme. CFTe and MSTA, STA Diploma with Distinction in 2021. (same Acuity page)
  - **Isaac Johnson:** joined Mar 2022, also via Kickstart. His work is operations, compliance and risk support; he mentions "live-streaming technical analysis". (https://acuitytrading.com/resource/signal-centre-expands-technical-analysis-team)
  - **Joe Neighbour:** a search result lists him as "Senior Market Strategist Signal Centre" on FXStreet, but that page returned 403, so this is unverified.
- **Signal volume.** Andrew Lane, Acuity's CEO, says Signal Centre deliberately publishes fewer signals than competitors "so as not to confuse traders", and that the ideas are meant to be "clear and transparent so that traders can learn the strategies". (https://fxnewsgroup.com/forex-news/institutional/acuity-tradings-andrew-lane-on-signal-centre-acquisition-fx-industry-changes-and-more/)

## 2. Stated methodology

- **Technical analysis.**
  - Acuity: "applies technical analysis to a range of indices, currencies and commodities". (Acuity Dec 2021 page)
  - Trade Nation: "Trading signals are created using technical analysis which employs historical price movements and chart patterns". (https://tradenation.com/en-gb/articles/signal-centre/)
- **Human plus AI.** IG's 2021 MT4 EA release describes the service as "a combination of experienced, human-led analysts and AI technology", using "traditional and alternative data sets". (https://financefeeds.com/ig-group-launches-signal-centre-trade-ideas-ea-mt4/)
- **How IG labels it.**
  - IG UK: "PIA-First ... market professionals with over 45 years' combined experience ... running analytical commentary, shows key entry/exit/support/resistance levels ... sets signals in a wider economic context". (https://www.ig.com/uk/signal-centre)
  - IG AU calls Signal Centre (Pia-First) its "fundamental forex signals", with Autochartist supplying the "technical" ones. IG says signals carry "the provider's level of confidence". (https://www.ig.com/au/trading-platforms/trading-signals/forex-signals)
  - **[Inference]** The "fundamental" label is IG's marketing split. The published idea text is purely technical.
- **Acuity API documentation (most specific source).** (https://knowledgebase.acuitytrading.com/en/acuity-client-knowledge-base/signal-centre-api-documentation; screenshots dated Aug 2023, page © 2026)
  - "currently 40 trade ideas published per day". "Most trade ideas are published between 6 and 8 AM UK time"; APAC ideas around 2 PM UK. "There is a single idea published per market."
  - "All trade ideas are currently intraday. Most ideas expire at 9 PM UK time the same day ... expiration ... happens if they do not hit Stop Loss or Take Profit levels."
  - Statuses: Buy Limit, Buy Stop, Sell Limit, Sell Stop, Live Trade, Expired, Closed Profit, Closed Loss. Direction can be Bullish, Bearish or Neutral.
  - Updates change only the status, the phrases and the "T1 Phrase / T1 Date, T2 Phrase / T2 Date". "Stop Loss / Take Profit / Entry Level values do not change."
  - Confidence "takes into account multiple factors including the strength of the current trend across multiple timeframes, the latest news sentiment and the current accuracy of the analysts recommendations." No formula is given.
  - There are two idea types, "manual" and "automated". Automated ideas "are generated using end of day pricing data", carry an entry range, and have an "AlternativeView ... if it reaches the stop loss ... calculated based on support and resistance values".
- **Each idea's fields (2018).** Entry level, target levels, a stop level, and "a percentage confidence figure". (Finance Magnates 2018 rebrand article)
- **Not found anywhere:** how analysts choose levels, and any mention of Elliott, DeMark, pivots or a named indicator set as house method. Elliott-wave and Fibonacci language does appear in the idea text (section 3).

## 3. Standard forecast format and wording (verbatim; TradingView posts I opened)

There are two templates.

### A. 2019–2020, account "Signal_Centre", label "Intraday"

The header is followed by a paragraph of reasons, the targets, and a three-level ladder.

- **GBPUSD, 11 Jul 2019** (https://www.tradingview.com/chart/GBPUSD/cgXPPYdm-GBPUSD-Buying-dips/)
  > "GBPUSD - Intraday - We look to Buy at 1.2490 (stop at 1.2450). A 5 wave bearish count has been completed at 1.2439. Buying posted in Asia. Bespoke resistance is located at 1.2575. The 261.8% Fibonacci extension is located at 1.2539 from 1.2439 to 1.2477. Risk/reward is ample to call a buy trade. Bespoke support is located at 1.2490. The 50% Fibonacci retracement is located at 1.2488 ... Our profit targets will be 1.2575 and 1.2600. Resistance: 1.2538 / 1.2575 / 1.2600. Support: 1.2488 / 1.2477 / 1.2439"
- **GBPUSD, 8 Jul 2019** (https://www.tradingview.com/chart/GBPUSD/brWNmI6v-GBPUSD-Limited-selling-with-a-261-8-fib/)
  > "We look to Buy at 1.2465 (stop at 1.2430). The selloff is close to an exhaustion count on the daily chart. Previous support located at 1.2476. Bullish divergence can be seen on the daily (the chart makes a lower low while the oscillator makes a higher low), often a signal of exhausted bearish momentum, or at least a correction higher. The 261.8% Fibonacci extension is located at 1.2463 from 1.2784 to 1.2662. There is scope for mild selling at the open but losses should be limited. Bespoke resistance is located at 1.2610. Our profit targets will be 1.2610 and 1.2750"
- **GBPUSD, 12 Jul 2019** (https://www.tradingview.com/chart/GBPUSD/iQG4Oe1c-GBPUSD-Limited-downside/)
  > "In line with resistance, selling has been posted from 1.2572. A 5 wave bullish count has been completed at 1.2572. Expect trading to remain mixed and volatile. The medium term bias remains bullish. Bespoke support is located at 1.2490. We have a 61.8% Fibonacci pullback level of 1.2490 from 1.2439 to 1.2572. Preferred trade is to buy on dips."
- **GBPUSD, 17 Jul 2019** (https://www.tradingview.com/chart/GBPUSD/cWYQQ0rJ-GBPUSD-Previous-support-becomes-resistance/)
  > "Sell at 1.2506 (stop at 1.2546) ... Risk/Reward would be poor to call a sell from current levels. Bespoke resistance is located at 1.2500. Previous support, now becomes resistance at 1.2506."
- **GBPUSD, 26 Sep 2019** (https://www.tradingview.com/chart/GBPUSD/ueDjdkqU-GBPUSD-Breaks-the-Head-and-Shoulders-formation/)
  > "Sell at 1.2420 (stop at 1.2460). Broken out of the Head and Shoulders formation to the downside. The formation has a measured move target of 1.2255 ... Reverse trend line resistance comes in at 1.2423. Bespoke resistance is located at 1.2420."
- **GBPUSD, 29 Nov 2019** (https://www.tradingview.com/chart/GBPUSD/0qL2wHDt-GBPUSD-Holds-within-the-corrective-channel/)
  > "Sell at 1.2960 (stop at 1.2990). Closed the day little net changed. Levels close to the 78.6% pullback level of 1.2951 found sellers. Posted Mixed Daily results for the last 28 days. Trading within a Corrective Channel formation. Rallies continue to attract sellers. Bespoke resistance is located at 1.2960. Although the anticipated move lower is corrective, it does offer ample risk/reward today."
- **USDJPY, 5 Dec 2019** (https://www.tradingview.com/chart/USDJPY/Ams5PFmG-USDJPY-Medium-term-focus-is-on-lower-levels/)
  > "Broke the sequence of 2 negative daily performances. Selling posted in Asia. The rally is close to an exhaustion count on the intraday chart."
- **EURAUD, 13 May 2020** (https://www.tradingview.com/chart/EURAUD/8ixvTQiM-EURAUD-Corrective-move-higher-is-limited/)
  > "Bespoke resistance is located at 1.6842. We have a 78.6% Fibonacci pullback level of 1.6840 ... The rally is close to an exhaustion count on the intraday chart. Due to an Ending Wedge formation, we continue to treat extended gains with caution."
- **Bitcoin, 24 Oct 2019** (https://www.tradingview.com/chart/BTCUSD/YYAZIAuP-BTCUSD-Channel-break-risks-further-downside/)
  > "Signals are mixed but remain mildly bearish with an short-term timeframe highlighting an exhaustion count."

### B. 2022–2024, republished by the OANDA TradingView account

These posts carry "This information is provided by Signal Centre, a third-party unaffiliated with OANDA". The header is "<PAIR> - 24h expiry" (2023 posts still say "Intraday"), followed by short stock sentences, "Bespoke support/resistance is located at X", "We look to Buy/Sell at X (stop at Y)", "Our profit targets will be T1 and T2", and the ladder.

- **GBPUSD, 18 Jul 2024** (https://www.tradingview.com/chart/GBPUSD/RqkZ4nhS-GBPUSD-to-form-a-higher-low/)
  > "The medium term bias remains bullish. The sequence for trading is higher highs and lows. A lower correction is expected. Preferred trade is to buy on dips. Bespoke support is located at 1.2950. We look to Buy at 1.2950 (stop at 1.2910) Our profit targets will be 1.3050 and 1.3070"
- **GBPUSD, 28 Nov 2024** (https://www.tradingview.com/chart/GBPUSD/SVpBFrNO-GBPUSD-to-find-buyers-at-previous-support/)
  > "Although the bears are in control, the stalling negative momentum indicates a turnaround is possible. A higher correction is expected. Intraday signals are mixed. Preferred trade is to buy on dips. Bespoke support is located at 1.2610. We look to Buy at 1.2610 (stop at 1.2565) Our profit targets will be 1.2745 and 1.2800"
- **GBPUSD, 7 Nov 2024** (https://www.tradingview.com/chart/GBPUSD/LAiUoVZC-GBPUSD-forming-a-bottom/)
  > "Price action looks to be forming a bottom. Posted a Double Bottom formation. ... Buy at 1.2865 (stop at 1.2825) ... targets 1.2965 and 1.2985"
- **GBPUSD, 11 Apr 2024** (https://www.tradingview.com/chart/GBPUSD/ybg5RFAi-GBPUSD-trading-sequence-is-lower-highs-and-lows/)
  > "Trading within a Bearish Channel formation. The sequence for trading is lower lows and highs. Risk/Reward would be poor to call a sell from current levels. Bespoke resistance is located at 1.2615. We look to Sell at 1.2615 (stop at 1.2655) Our profit targets will be 1.2515 and 1.2480"
- **GBPUSD, 2 May 2024** (https://www.tradingview.com/chart/GBPUSD/xFWoY4pg-GBPUSD-to-see-a-temporary-move-higher/)
  > "The primary trend remains bearish. Price action looks to be forming a top. Bearish divergence is expected to cap gains ... Sell at 1.2560 (stop at 1.2596) ... 1.2470 and 1.2430"
- **GBPUSD, 19 Mar 2024** (https://www.tradingview.com/chart/GBPUSD/dZJWbZT3-GBPUSD-to-find-support-at-previous-resistance/)
  > "Previous resistance at 1.2700 now becomes support. Offers ample risk/reward to buy at the market. Daily signals are mildly bullish. Bullish divergence is expected to support prices. Early pessimism is likely to lead to losses although extended attempts lower are expected to fail. We look to Buy at 1.2700 (stop at 1.2666) ... 1.2800 and 1.2820"
- **GBPUSD, 22 Aug 2023** (https://www.tradingview.com/chart/GBPUSD/HVkb0afx-GBPUSD-to-fakeout/)
  > "We are trading at overbought extremes ... The 200 day moving average should provide resistance at 1.2829 ... Sell at 1.2820 (stop at 1.2860) ... 1.2720 and 1.2700"
- **GBPUSD, 3 Feb 2023** (https://www.tradingview.com/chart/GBPUSD/u0xhmGxF-GBPUSD-to-find-sellers-at-previous-support/)
  > "The bearish engulfing candle on the daily chart is negative for sentiment. A move lower has resulted in prices breaking from the previous range and confirmed our bearish expectation. Bespoke resistance is located at 1.2300 ... Sell at 1.2288 (stop at 1.2328)"
- **GER40, 22 Feb 2023** (https://www.tradingview.com/chart/DE30EUR/EruIuXal-DAX-to-breakdown/)
  > "We look to Sell a break of 15279 (stop at 15359). Overbought signals and exhaustion indicators offer fair reason to sell the index but we prefer to see a break of support before fading this impressive move ... A break of yesterdays low would confirm bearish momentum." This is the break/stop-entry variant.
- **US Nas 100, 3 Aug 2022** (https://www.tradingview.com/chart/NAS100USD/koQjdf0U-Prices-expected-to-stall-at-trend-line-resistance-on-US-Nas-100/)
  > "The rally has posted an exhaustion count on the daily chart. A lower correction is expected."
- **NZDJPY, 5 Mar 2024** (https://www.tradingview.com/chart/NZDJPY/BxyOA45y-NZDJPY-to-continue-in-the-downward-move/)
  > "The rally is close to an exhaustion count on the weekly chart."

**Fields.** No "confirmation level" or "pivot" field appears in any idea I opened. Confirmation shows up only as prose ("A break of yesterdays low would confirm..."; "...confirmed our bearish expectation").

**[Inference] Level geometry in the GBPUSD sample.**
- Entry nearly always equals the "Bespoke" level (exceptions: 1.2288 vs bespoke 1.2300; 1.2465 vs bespoke resistance only), usually as a limit order on a pullback ("buy on dips" or "sell into rallies").
- Stops are 30–45 pips, most often 40.
- In 2023–24, T1 is about 90–135 pips away (usually 100) and T2 is usually T1 + 20 pips (T2 = T1 + 55 on 28 Nov 2024). That puts T1 at roughly 2.5R.
- In 2019, T1 often sat at the next bespoke or Fibonacci level, so distances varied.
- The entry usually also appears as the first level on its side of the S/R ladder.

## 4. "Exhaustion" and "bespoke" levels

- **What the sources show.** The phrases used are "close to an exhaustion count" and "has posted an exhaustion count", each tied to a timeframe: intraday, short-term, daily or weekly. There are also "exhaustion indicators" and "Bullish divergence ... often a signal of exhausted bearish momentum". The stated turning-point evidence is: completed "5 wave" counts; exhaustion counts; RSI-style divergence; "stalling negative/positive momentum indicates a turnaround is possible"; overbought or oversold extremes; Fibonacci 50, 61.8 or 78.6% pullbacks and 261.8% extensions; patterns (double bottom, head and shoulders, ending wedge, channels); and "previous support becomes resistance".
- **No public definition.** No source defines "exhaustion count" or names DeMark, TD Sequential or a proprietary count.
- **[Inference]** "close to an exhaustion count" / "posted an exhaustion count" matches DeMark-style sequential counting (setup 9 / countdown 13), where an analyst says a count is "close" before completion. The separate "5 wave ... count" phrasing is Elliott, and they keep the two apart. The firm does not confirm this. The 2018–2024 house style (CFTe/MSTA staff, STA links) fits standard STA-curriculum tools.
- **"Bespoke support/resistance".** No source defines it. **[Inference]** It is the analyst's own chosen level for the trade, as opposed to a mechanical pivot or Fibonacci level. It often sits on or near a Fibonacci, previous swing or round level, and it becomes the entry. An earlier search snippet said a Signal Centre gold idea showed "Confidence - 71%", but I did not open that page.

## 5. Accuracy evidence

- I found no independent or audited evaluation of Signal Centre or PIA First accuracy.
- Acuity's API exposes self-reported performance: win rate, profit factor, expectancy and last-10 results per instrument, "calculated by monitoring each trade idea from the publication time to close time on an automated basis". (Acuity KB above)
  - Confidence partly uses "the current accuracy of the analysts recommendations".
  - No figures are public.
- "Award-winning" claims (Acuity pages) name no award.

## 6. What remains unknown

- The definition and construction of the "exhaustion count" (DeMark or otherwise; which bars; thresholds).
- How "bespoke" levels are chosen; the stop and target rules (whether fixed pip distances or structure-based); and how T1/T2 are set.
- Which current ideas are human-written ("manual") and which are automated (end-of-day data). Which type IG's PIA-First feed shows is unknown.
- The confidence formula and its scale.
- Names and backgrounds of current analysts. There is no evidence of ex-bank analysts.
- Any published or independent hit-rate.

## Not reachable

signalcentre.com (TLS error), FXStreet author and company pages (403), GO Markets and ThinkMarkets pages (403), the 4XC Acuity guide PDF (no text extraction tool), and the TradingView profile listings (JS-rendered). I did not find any MQL5 republications in searches.
