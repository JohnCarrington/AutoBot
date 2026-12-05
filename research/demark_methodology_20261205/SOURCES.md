# DeMark indicator rules: published sources (research note, 5 Dec 2026)

Purpose: exact rules for an analytical implementation. Buy side is given; **the sell side mirrors it** (swap highs/lows, `<`/`>`, `<=`/`>=`) unless noted.

## Labels and source key

- **PUBLISHED RULE**: stated in a primary source I actually read: DeMark's own writing or interview, Perl's book (the Wiley excerpt), or official DeMark Analytics material.
- **COMMON INTERPRETATION**: from secondary sources (blogs, forum or platform code, tutorials), or my own inference from primary text. Always flagged as such.
- **UNKNOWN/PROPRIETARY**: no primary source found, or the vendor says the current spec is licensed.

Sources actually read (primary or official):

| Key | Source | What was accessible |
|---|---|---|
| **[P1]** | Jason Perl, *DeMark Indicators* (Bloomberg Press, 2008), Chapter 1 "TD Sequential". Wiley excerpt PDF: https://catalogimages.wiley.com/images/db/pdf/9781576603147.excerpt.pdf (book pp. ~1–60) | Most of ch. 1. The text was extracted from the PDF, and some italic words dropped out (noted where it matters). Chapters 2–13 (Combo, D-Wave, Lines, Retracements, Propulsion, Oscillators, Range Projection) were **not** accessible. |
| **[P1-TOC]** | Perl, table of contents (Wiley-VCH): https://www.wiley-vch.de/en/areas-interest/finance-economics-law/demark-indicators-978-1-57660-314-7 | Section headings only |
| **[DA-SEQ]** | DeMARK Analytics, "Sequential" page: https://demark.com/sequential-indicator/ | Current official description |
| **[DA-LIST]** | DeMARK Analytics indicator list: https://demark.com/indicators-list/ | One-line definitions only |
| **[DA-TV]** | DeMARK Analytics' own TradingView script "DeMARK 9-13" (published by the account "DeMARK", owner DeMARK Analytics LLC): https://www.tradingview.com/script/gVMuxasg-DeMARK-9-13/ | Official current settings and defaults (summarised; the page forbids copying) |
| **[TD-AT07]** | "Tom DeMark" interview, *Active Trader*, Aug 2007, pp. 40–45, hosted by DeMark Analytics: https://demark.com/wp-content/uploads/2025/07/2007-August-DeMark-Active-Trader-interview.pdf | Full text. It includes a sidebar adapted from L. Glass, "DeMarking trend exhaustion zones", *Active Trader* 2002. The sidebar is not DeMark's own words. |
| **[TD-F97]** | T. DeMark, "Applying TD Sequential to intraday charts", *Futures*, April 1997 (copy at https://c.mql5.com/forextsd/forum/114/thomas_demark_-_applying_td_sequential_to_intraday_charts.pdf) | Full text |
| **[TD-DTO]** | T.R. DeMark and T.R. DeMark Jr., *DeMark on Day Trading Options* (McGraw-Hill, 1999). REI passage quoted at https://www.prorealcode.com/prorealtime-indicators/td-rei/ | Only the quoted REI passage (no page number given) |
| **[TD-NS]** | T. DeMark, *The New Science of Technical Analysis* (Wiley, 1994), ch. 9 (O'Reilly preview `.../9780471035480/19_ch09.html`) | Only search-engine snippets of the preview (direct fetch was blocked) |
| **[TD-NMTT] / [TASC97]** | T. DeMark, *New Market Timing Techniques* (Wiley, 1997). DeMark, "The TD Range Expansion Index (TD REI)", *Stocks & Commodities* V15:8, pp. 353–359 (https://store.traders.com/-v15-c08-thetdra-pdf.html) | Only search snippets. Not read in full. |

Not reachable (HTTP 403 or paywall): the CQG DeMark PDF, Symbolik help (DeMark's own platform), Bloomberg DeMark help, Scribd copies, and the archive.org search-inside for Perl's book. I did not use unauthorised full-text copies of the books.

---

## 1. TD Sequential: Setup

### 1.1 Price flip — PUBLISHED RULE [P1 pp. ~3–5]
- **Bearish TD Price Flip** (needed before a Buy Setup): `C[t-1] > C[t-5]` **and** `C[t] < C[t-4]`.
- "The bar on which the bearish TD Price Flip occurs qualifies as bar one of the prospective TD Buy Setup" [P1].
- Bullish flip (before a Sell Setup) mirrors it.

### 1.2 Buy Setup — PUBLISHED RULE [P1; DA-SEQ; TD-F97; TD-AT07]
- Nine **consecutive** closes, each `C[t] < C[t-4]`, starting at the flip bar.
- Strict inequality. [DA-TV] defaults: Setup bars 9, look-back 4, equal prices "without equal" (a tie does not count). Countdown is "with equal".

### 1.3 Interruption — PUBLISHED RULE [P1 "Interruption of a TD Buy Setup"]
- If the run of `C < C[4]` breaks at any point "up to and including the close of TD Buy Setup bar nine", the developing setup "will be canceled and must begin anew".
- In practice a `C >= C[4]` close before bar 9 cancels it.

### 1.4 Setup extension beyond 9 — PUBLISHED RULE [P1]
- "the TD Buy Setup process can continue indefinitely, as long as the uninterrupted series of closes, each one of which is less than the close four price bars earlier, persists… the Setup continues until a downside [opposite] TD Price Flip occurs."
- Charts display only to 9. The extended range (bars 10+) is used in setup-size comparisons for cancellation and recycling (see 2.5).

### 1.5 Perfection — PUBLISHED RULE, with wording differences
- [P1]: "The low of bars eight or nine of the TD Buy Setup or a subsequent low must be less than, or equal to, the lows of bars six and seven."
  - If not, "perfection is deferred". A later bar can perfect the setup; the arrow is drawn on that bar.
  - Perl's own trading rule and his figure captions say "less than", so there is a `<=` vs `<` inconsistency inside [P1].
- [TD-AT07] sidebar: "either price bar 8 or 9 exceed both bars 6 and 7".
- [DA-SEQ]: "Perfected when the 9 is completed and the 6 and 7 bars have been exceeded". [DA-TV]: perfection is on by default.
- Ambiguity: does "bar 8 **or** 9" mean (low8 <= min(low6, low7)) OR (low9 <= min(low6, low7))? That is the common reading and it matches Perl's captions. Perfection is not required for Countdown to start [P1: "The absence of TD Sell Setup perfection doesn't [preclude] a TD Sell Countdown"].

### 1.6 Intersection (historic or optional) — PUBLISHED RULE
- [TD-F97] (DeMark 1997) made **intersection** a required stage before Countdown.
  - For a buy setup: the high of bar 8 must be >= the low of any of bars 5, 4, 3, 2 or 1.
  - Otherwise the high of bar 9 must be >= the low of bar 6 or any earlier setup bar.
  - Otherwise each later bar is tested in turn, until its high is >= the low of a bar three or more bars earlier, back to setup bar 1.
- [DA-TV] today: "Intersection" is an **optional** Sequential setting, **default off**. Perl ch. 1 does not require it.

### 1.7 TDST (TD Setup Trend)
- **PUBLISHED RULE.** TDST resistance = the **highest true high** of the most recently completed **Buy Setup**. TDST support = the **lowest true low** of the most recently completed Sell Setup.
  - [P1]: "the true high of the most recently completed TD Buy Setup". Perl calls it "the true price extreme of that move".
  - [DA-SEQ]: "reference levels from the lowest true low and the highest true high".
  - [DA-TV]: resistance from the highest true high of a completed Buy Setup.
  - [TD-AT07] sidebar defines true high = max(high, previous close) and true low = min(low, previous close).
- **Disagreement:**
  - In the body of [TD-AT07], DeMark says TDST "extends from the **highest price** of a buy setup".
  - [P1] in one place says "absolute high or low of the most recently completed TD Setup".
  - Treat **true high** as the current official definition ([DA-SEQ], [DA-TV]).
- **Range of bars — UNKNOWN.** No source says whether bars 10+ of an extended setup or bars before bar 1 are included.
  - [P1] notes DeMark was "investigating" including "the four price bars prior to bar one" for the cancellation reference. That is not adopted in any source I saw.
  - Default assumption: bars 1–9.
- **Use** [P1 "Using TDST Levels"; TD-AT07]:
  - A completed Buy Setup that has **not** closed below TDST support (the prior Sell Setup's true low), up to and including bar 9, implies "insufficient momentum to break out"; expect "a one- to four-bar consolidation/reversal".
  - A close beyond the opposite TDST before the setup completes implies trend extension, "quite possibly" toward a Countdown 13.
  - Intrabar violation "is not significant… only… on a closing basis" [P1].
  - DeMark [TD-AT07]: "If the buy setup TDST level is exceeded upside on a closing basis before the completion of a sell setup, it often implies an overall trend to the upside has been defined… likely trend breakouts imply price movement will probably continue through Countdown completion."
- **Qualified vs disqualified TDST breakouts** [DA-SEQ; DA-TV, default on]: the same three breakout qualifiers as TD Lines (§5.3) apply. DeMark [TD-AT07]: "I use the same three qualifiers for retracements, trendlines, and everything."
- **Perl's own heuristic** (not DeMark's): a TDST break "up to and including bar three of a prospective TD Setup" tends to continue at least to setup completion [P1].

### 1.8 Expected response to a Setup
- One to four bars [P1]. [DA-TV]: a response is generally expected "within four bars of a 9 Setup".

---

## 2. TD Sequential: Countdown

### 2.1 Start — PUBLISHED RULE [P1; DA-TV]
- Countdown can begin once a Buy Setup is complete, "from the close of bar nine of TD Setup (inclusive)".
- Bar 9 is countdown bar 1 if `C9 <= L[t-2]`. Otherwise bar 1 is postponed until a bar meets the condition [P1].

### 2.2 Comparison — PUBLISHED RULE [P1; DA-SEQ; TD-F97]
- Count bars with `C[t] <= L[t-2]` (sell: `C >= H[t-2]`). They are **not** required to be consecutive; counting "pauses" in sideways markets.
- 13 counts are needed. [DA-TV] defaults: Countdown 13, look-back 2, comparison value Close, "with equal".

### 2.3 Bar-13 qualifier and deferral — PUBLISHED RULE [P1; DA-SEQ; DA-TV; TD-AT07]
- Bar 13 must satisfy both:
  - `L13 <= C8`, where C8 is the close of countdown bar 8.
  - The normal countdown condition `C13 <= L[t-2]`. (This clause is cut off in the [P1] extraction, but the deferral figure text and Perl-based implementations confirm it.)
- If a bar meets the close condition but not `L <= C8`, it is marked **"+"** (deferred). The 13 appears on the first later bar that meets both.
- [TD-AT07]: DeMark marks the deferral with an **asterisk** and adds that the exception "is applicable only to TD Sequential; TD Combo requires that every price bar associated with a Buy Countdown is consecutively lower."
- [TD-F97], the 1997 wording: day 13 is "postponed until it occurs below day 8".
- **Elective 8-vs-5 qualifier:** `L8 <= C5` [P1: "DeMark considers this an elective option rather than a prerequisite"; DA-SEQ "elective"; DA-TV default off]. [DA-TV] calls the main qualifier "Last vs. 8", default on.

### 2.4 Cancellation — PUBLISHED RULE [P1 "TD Buy Countdown Cancellation"; DA-SEQ; DA-TV]
An incomplete Buy Countdown is erased by either of:
1. A completed **Sell Setup** (opposite-direction 9) [DA-TV: default on].
2. A **true low above TDST resistance**, meaning above the highest true high of the Buy Setup that started the countdown. [P1]: "the market trades higher and posts a true low above the true high of the prior TD Buy Setup—that is, TDST resistance." [DA-SEQ]: "a True Low that occurs above the TDST Upside". [DA-TV]: default on.

Further points:
- **Variant (DeMark "investigating", per [P1]):** include the 4 bars before setup bar 1 when finding the true-high reference. Status unknown.
- **Secondary variants (COMMON INTERPRETATION, not supported by primary text):**
  - "close above TDST" (mql5 blog), or "close above highest high of setup".
  - Some free code cancels when the setup count reaches 2×9.
- **Completed counts are permanent.** [DA-SEQ]: "Once completed, a Countdown is permanent and never altered." [DA-TV]: completed 9s and 13s are permanent.

### 2.5 Recycling — PUBLISHED RULE (two published versions: Perl 2008 vs DeMark Analytics now)

**Perl 2008 [P1 "Cancellation and Recycle Qualifiers"]:**
- **Setup size** = "the difference between the highest true high and the lowest true low" of the setup (its "true range"). Setups may extend beyond bar 9 for this measurement ("a TD Buy Setup can extend beyond TD Setup bar nine, if there is no subsequent TD Price Flip to extinguish it").
- **Cancellation Qualifier I:** a new same-direction Buy Setup completes while the countdown is in progress, and `size_new >= size_prev` and `size_new < 1.618 × size_prev`. Then a cancellation/recycle occurs: "whichever TD Buy Setup has the larger true range will become the active TD Buy Setup". In effect the countdown restarts from the new setup.
- **Cancellation Qualifier II ("setup within a setup"):** the new Buy Setup has a closing range within the true range of the prior Buy Setup, with no Sell Setup in between, and the new setup's price extreme lies within the prior setup's true range. Then "The prior TD Buy Setup is the active TD Setup, and the TD Buy Countdown relating to it remains intact."
- **Recycle Qualifier:** a Buy Setup that **began before** the countdown completed "extends to eighteen bars" (18 consecutive `C < C[4]` before a price flip). Then the prior countdown is negated and **"R"** replaces the 13.

**DeMark Analytics today [DA-SEQ; DA-TV]:**
- Recycle when the overlapping same-direction Setup reaches **a count of 22** ([DA-TV] "Setup Count for Recycle: 22", default on, applied to Sequential and Combo).
- [DA-SEQ] also says: "or the newer Setup's size is between **100%–200%** of the size of the prior Setup".
- A secondary source (NexusFi) says the count changed from 18 to 22 in March 2009. I could not confirm the date.

**Cases you asked about:**

| New setup vs prior | Perl 2008 | DeMark Analytics now | Status |
|---|---|---|---|
| `size_new < size_prev` and within the prior range | Qualifier II: prior setup stays active, countdown intact | not stated | PUBLISHED (Perl) |
| `size_new < size_prev`, not within the prior range | not stated | not stated | UNKNOWN. Inference: no cancellation, countdown continues. |
| `1.0 <= ratio < 1.618` | cancel/recycle, larger setup active | recycle (100–200% band) | PUBLISHED |
| `1.618 <= ratio < 2.0` | not covered by Qualifier I (implies no recycle) | recycle | Sources disagree |
| `ratio >= 2.0` (Perl: >= 1.618) | not stated | not stated | UNKNOWN. Secondary sources claim "countdown continues / exhaustion"; nothing primary. |
| new setup reaches 18 (Perl) or 22 (DA) bars | "R", countdown negated | "R" | PUBLISHED (count differs by version) |

- Ambiguity: [P1] calls Qualifier I a "cancellation" in the sell-side text and a "recycle" in the buy-side text.
- Ambiguity: whether "size" is measured on the full extended setup at the time it completes (bar 9) or as it keeps extending is not explicit. Perl says to take the extension into account.
- A recycle risk is "eliminated" by a close above the close 4 bars earlier, i.e. a price flip [P1 FAQ].

### 2.6 Aggressive Sequential — PUBLISHED RULE [P1 "TD Aggressive Sequential"]
- Setup is identical. The Countdown compares **low with low two bars earlier**: `L <= L[t-2]` (sell: `H >= H[t-2]`).
- It "always produces buy and sell signals before TD Sequential does". Perl: it often marks the extreme while Sequential catches the retest; it is "safer to act when both" fire.
- [DA-TV]: Aggressive settings use the Low/High comparison value.

### 2.7 9-13-9 — PUBLISHED RULE [P1 "Requirements for Validation of a TD Sequential 9-13-9"]
After a completed Buy Countdown 13, a new Buy Setup is a valid 9-13-9 only if:
1. The new Buy Setup does **not** begin before, or on the same bar as, the completion of the Countdown 13.
2. It is preceded by a bearish price flip (so a bullish flip must occur after the 13 first).
3. **No completed Sell Setup** occurs between the 13 and the new Buy Setup.

Perl's own risk level for this trade: the bar with the lowest true low across the countdown and the ensuing setup, minus its true range.

### 2.8 "Countdown 13 with perfection"
- UNKNOWN as a named rule. No primary source defines a countdown "perfection". The only countdown qualifiers are 13-vs-8 (required) and 8-vs-5 (elective).

### 2.9 Entry, termination count, timing
- **Entry** [P1]:
  - Aggressive: on the close of bar 13.
  - Conservative: wait for the first close `C > C[4]` (a bullish flip) after the 13. This "eliminates the risk that the market will recycle".
- **TD Termination Count** [P1 "TD Buy Termination Count"]: DeMark recommends comparing the **open** of bar 13 with the low two bars earlier (`O13 <= L[t-2]`), which is more aggressive. Perl prefers the close. [DA-LIST]: it "allows a user to adjust the final bar of the Countdown phase".
- **12-bar rule:**
  - [P1]: "meaningful response within twelve price bars". Preferably the market trades above the **TD Reference Close**: "the highest close four price bars before the trend low", within 12 bars of the 13.
  - [DA-SEQ]: "a reversal should occur within 12 bars of a completed 13".
- **Low-risk framing:** DeMark [TD-F97]: the 13s "are not levels of entry; rather, they… define levels of low-risk entry".

---

## 3. TD Combo

| Element | Rule | Source / status |
|---|---|---|
| Setup | **Same as Sequential.** "The Setup section is identical for both studies" | PUBLISHED [TD-AT07 sidebar]; DeMark in the same interview: "Both TD Sequential and TD Combo have the same requirements for the setup phase." Perl has a separate section "TD Combo Buy Setup" [P1-TOC], not read. |
| Countdown start | From **Setup bar 1** of the completed setup (Sequential starts at bar 9) | PUBLISHED [TD-AT07; DA-TV "as early as Setup bar 1"] |
| Countdown conditions (buy) | Each counted bar: (1) `C <= L[t-2]`; (2) `L < L[t-1]`; (3) `C < C[t-1]`; (4) `C < close of previous Combo countdown bar` (not applied to countdown bar 1) | (1)–(3) and the bar-1 exception: [TD-AT07] sidebar (Glass 2002, not DeMark's words), which says "three… conditions" and adds condition 4 only by implication. DeMark himself [TD-AT07]: Combo "requires that every price bar associated with a Buy Countdown is consecutively lower". The secondary sources (LiteFinance, mql5 blog) list all four as simultaneous. Condition (2) is `<` in [TD-AT07] and `<=` in LiteFinance. COMMON INTERPRETATION for the exact 4-condition set. |
| Version I (strict) vs Version II (less strict) | Perl has both [P1-TOC]: "Version I (Strict)" and "Version II (Less-Strict)". In V-I all conditions apply to bars 1–13. In V-II the conditions apply to bars 1–10, and bars 11, 12, 13 differ. | Existence: PUBLISHED [P1-TOC]. The bar 11–13 rule is **disputed among secondary sources**: (a) closes only need to be successively lower (Scribd TD Combo doc; mql5 blog); (b) Sequential-style `C <= L[t-2]` (LiteFinance). **UNKNOWN** from primary. Perl's "Recommended Settings" covers **Version I** [P1-TOC]. |
| DeMark Analytics versions | "Standard" (default), "Conservative", "Aggressive". Aggressive uses Low/High as the comparison value. | PUBLISHED names [DA-TV]. The rules behind each are not disclosed (PROPRIETARY). |
| 13 qualifier | **No 13-vs-8 deferral in Combo.** The asterisk/deferral exception "is applicable only to TD Sequential" | PUBLISHED [TD-AT07] |
| Cancellation / recycle | [DA-TV]: recycle (22 count) applies to Combo too. Cancellation is described generally (opposite 9; TDST) for both countdown types. | PUBLISHED that it applies [DA-TV]. Exact Combo-specific variants UNKNOWN. |
| Response window, risk level | The 12-bar rule and risk levels apply to Combo 13 [DA-TV]. Risk level arithmetic is assumed to be the same as Sequential (lowest true low of the countdown bars minus its true range). | Applies: PUBLISHED [DA-TV]. Formula for Combo: COMMON INTERPRETATION (LiteFinance) |
| Minimum length | Combo needs as few as 4 bars beyond the 9-bar setup; Sequential needs 12 | [DA-TV] |

---

## 4. TD Risk Levels

**PUBLISHED RULE (Perl) [P1]** for Sequential Buy Countdown:
1. Find the bar with the **lowest true low** among **all** countdown bars 1–13, "whether or not it is a numbered" bar.
2. Compute that bar's **true range** (true high − true low).
3. Risk level = true low − true range.
- Perl explicitly says it is **wrong** to subtract that true range from bar 13's low, unless bar 13 is itself the lowest bar.
- Sell: highest true high + its true range.

Other risk levels:
- **Setup (buy) risk level** [P1 "Trading a TD Buy Setup"]: the bar with the lowest true low in the setup, minus its true range. This is **Perl's own rule.** Perl: "DeMark doesn't describe how traders could actually define the parameters for such a signal."
  - Perl's setup-trade filters (also his own): the setup is perfected; no bar closed below TDST support; the bar-9 close is near TDST support.
  - Perl also wants the distance to TDST resistance to be at least about 1.5× the risk. The multiplier is partly garbled in the extraction; LiteFinance also cites 1.5.
- **9-13-9:** the lowest true low across countdown + new setup, minus its true range (Perl's own).
- **"Setup perfection entry" risk:** no separate rule; the setup risk level above applies.
- **Combo:** see §3.
- **Official status:**
  - [DA-SEQ]: "The Risk Level associated with a completed Buy Countdown represents the price above which the 13 buy remains active". [DA-LIST]: "If the price exceeds this value following the completion of a Setup or Countdown phase…".
  - Neither page publishes the formula, so the current official arithmetic is PROPRIETARY. Perl's formula is the published one.
- **Valid risk-level break** (DeMark's rule, quoted by Perl [P1 FAQ]; partially garbled in extraction; bar X is the first bar through the level):
  - (1) close of X below the risk level;
  - (2) close of X−1 higher than the close of X−2;
  - (3) open of X+1 below the close of X (the sell side is "open of price bar X…" mirrored);
  - (4) X+1 trades at least one tick below its open.
  - Clauses (2)–(3) are reconstructed. Verify against the book.
  - Perl himself stops out on any intrabar violation.
- Low vs true low: Perl's figure captions say "subtract from the low of bar 8", while the body text says true low. Use true low.

---

## 5. Price projections and objectives

### 5.1 TD Propulsion — COMMON INTERPRETATION only (Perl ch. 6 not read)
- Perl ch. 6 has "TD Propulsion" and "Recommended Settings" [P1-TOC]. Secondary sources say it has two parts: **TD Propulsion Up/Down** (entry or trigger level) and **TD Propulsion Up/Down Target**.
- Secondary formula (Hypov / LiteFinance / TradingView, claiming Perl):
  - Upswing X→Y, then a pullback low Z, with Z below the 23.6% retracement of XY (the text says "23.2%", probably a typo).
  - Propulsion Up = Z + 0.236·(Y−X). Target = Z + 0.472·(Y−X).
- A forum post (fxcodebase, unread) reports that Bloomberg uses 25% / 50%.
- [DA-LIST]: "Propulsion defines short-term momentum and determines potential price exhaustion levels."
- **Type:** the trigger is a **continuation** break level. The target is a continuation objective that DeMark Analytics also calls an "exhaustion level".
- **UNVERIFIED.** No "TD Propulsion Exhaustion" rule was found.

### 5.2 TD Range Projection — PUBLISHED RULE [TD-NS ch. 9, via preview snippets; Perl ch. 9 not read]
- If `C < O`: `X = (H + 2L + C)/2`. If `C > O`: `X = (2H + L + C)/2`. If `C = O`: `X = (H + L + 2C)/2`.
- Next bar projected high = `X − L`. Projected low = `X − H`.
- This is the same arithmetic as so-called "DeMark pivots", where pivot = X/4 if X is not halved.
- **Type:** next-bar range estimate. Neither a termination nor a trend target.
- Caveat: I read only search snippets of the 1994 text. Perl's 2008 version and the current DeMark Analytics version are not confirmed.

### 5.3 TD Lines and their objective
- **Breakout qualifiers — PUBLISHED RULE.** From DeMark [TD-AT07], "three in all", for an upside break; downside mirrors:
  1. The bar before the breakout closes **down**. Variant: it can close up only if its close is below its own open. If the prior bar closed up and above its open, the breakout is **disqualified** unless qualifier 2 holds.
  2. The breakout bar **opens above** the breakout level, and its high is above the open.
  3. **Buying-pressure test.** Prior-day buying pressure = prior close − prior true low. If the breakout level is **above** (prior close + buying pressure) and price exceeds it, the move is qualified. If prior close + buying pressure is above the level, it is disqualified.
- DeMark suggests fading disqualified breaks, "usually just for a single price bar". The same qualifiers are used for "retracements, trendlines, and everything", including TDST and risk levels [DA-TV].
- **TD Point / line construction — COMMON INTERPRETATION** (MarketInOut; Perl ch. 4 not read):
  - A Level-n TD point high has n lower highs on each side.
  - A supply line runs from the most recent TD point high to the most recent higher TD point high to its left. A demand line mirrors it with lows.
  - MarketInOut also gives point "true high/low" tests (e.g. a point high must be above the close two bars earlier). Unverified.
- **Objective — partly PUBLISHED, formula secondary.**
  - Perl ch. 4 has "Calculating the Objective for a TD Demand Line Break" [P1-TOC].
  - Secondary formula for an upside break: distance from the **lowest low** below the supply line to the line value directly above it, added to the breakout price. MarketInOut names Projector 1 (lowest low), Projector 2 (lowest close bar) and Projector 3 (close of the lowest-low bar).
  - Which one DeMark or Perl intends is UNKNOWN. **Type:** continuation objective after a break.

### 5.4 TD Relative / Absolute Retracement and Magnet Price — PUBLISHED RULE [TD-AT07]
- **Absolute Retracement:**
  - Apply ratios to the **close** of the bar that made a long-standing high or low. Example: the high bar's close × 0.618, 0.5, 0.382 for downside levels.
  - Originally this required an all-time high. TJ DeMark refined it "to include any high preceded by a rally off a low of at least 138.2 percent".
  - If that is not met, use Relative Retracement.
  - Upside extension ratios for absolute levels are not stated in [TD-AT07]. Secondary sources cite 1.382 / 1.618 / 2.236 / 2.618 / 3.618.
- **Relative Retracement (downside from a high):**
  - Look left to the last time price **exceeded** that high. Use the **lowest low** between the two highs.
  - Retrace the range by Fibonacci ratios (0.382, 0.618, …) using **highs and lows**, not closes.
  - Upside from a low mirrors it: find the last equal-or-lower low, take the highest high between them, and add ratio × range to the low.
- **Magnet price:** the **close** of the high bar at a top (or the low bar at a bottom). Once the 61.8% level is exceeded, the retracement is "more likely" to end at the magnet price than at the 100% intraday extreme.
- Levels must be judged qualified or disqualified with the breakout qualifiers above.
- **Type:** support/resistance and retracement objectives. They act as termination zones for the counter-move. Absolute downside levels were used by DeMark as termination targets that coincided with 13s.
- Perl ch. 5 settings not read.

### 5.5 TD D-Wave projections — UNKNOWN / COMMON INTERPRETATION
- Perl ch. 3 has "Calculating TD D-Wave Projections" and "The Ultimate Targets for TD D-Waves 5 and C" [P1-TOC]. Not read.
- Wave definitions from secondary sources conflict:
  - Snippets attributed to Perl's text: a 21-bar-low close as origin; Wave 1 confirmed by a 13-bar-high close; Wave 2 by an 8-bar-low close; Wave 3 by a 21-bar-high close; Wave 4 by a 13-bar-low close; Wave A by a 13-bar-low close; Wave C by a 21-bar-low close.
  - NR-Analysis instead gives 21 / 8 / 21 / 13 / 34 / 13 / 8.
  - All versions use **closes only**.
- Secondary projections (NR-Analysis): Wave 3 = 1.618 × Wave 1, Wave 5 = 1.618 × Wave 3, etc. Unverified.
- Perl uses D-Wave as **context**: countertrend Sequential signals in Wave 3 fail more often than those in Wave 5 [P1 FAQ].

### 5.6 TD Trend Factor (for completeness) — COMMON INTERPRETATION
- Levels at successive ×1.0556 / ×0.9444 steps from a reference price (Perl ch. 6 per Hypov). [DA-LIST]: "After market movement of at least 5.56%…". Formula details unverified.

---

## 6. Multiple time frames and intraday

These are Perl's guidance (COMMON INTERPRETATION by an endorsed author; not mechanical DeMark rules) [P1 "Combining Time Frames for Additional Confidence", FAQ]:
- Applying the approach to multiple time frames "can increase the signal's probability of success". His DXY example lines up monthly and weekly Setups, TDST breaks and a daily 13.
- "although weekly, monthly, quarterly, and annual signals are important (particularly when they line up with daily charts), the signals stemming from the dailies are the most important, particularly if you trade intraday."
- "take only buy signals intraday (completed thirteens or nines that hold TDST support), rather than sell signals, if the daily chart has an active qualified buy signal in place."
- He avoids countertrend Countdowns "unless the projected price target has already been reached and there is reinforcing evidence of price exhaustion from higher-degree TD Sequential time-frame charts."
- Backtests "must objectively filter the signals to get confirmation from other TD indicators and, ideally, time frames."

Other points:
- **Intraday use:**
  - DeMark [TD-F97]: Sequential "is versatile over various time frames". He shows 1-min, 5-min and 10-min examples with no rule changes.
  - [P1]: works "from one minute to one year… without your having to change any of the default settings", but expectations should be scaled to the time frame.
- **Official multi-timeframe study:** [DA-LIST] "Resonance… aggregates Sequential and Combo readings across various time frames into a single oscillator output." PROPRIETARY.
- **"Lower-timeframe 13 inside a higher-timeframe 9", or daily and weekly 13s coinciding as a formal rule:** UNKNOWN. Not found in any primary source.

---

## 7. Momentum oscillators accompanying exhaustion

### 7.1 TD REI — PUBLISHED RULE (formula) [TD-DTO as quoted]
- For each bar, the raw value is `(H − H[2]) + (L − L[2])`. It is kept only if both conditions hold; otherwise the bar's value is 0:
  - **Condition 1:** `H[2] >= C[7]` or `H[2] >= C[8]`, **or** `H >= L[5]` or `H >= L[6]`.
  - **Condition 2:** `L[2] <= C[7]` or `L[2] <= C[8]`, **or** `L <= H[5]` or `L <= H[6]`.
- `REI = 100 × Σ5(kept values) / Σ5(|H − H[2]| + |L − L[2]|)`, where the denominator is always all bars. Range is −100 to +100.
- Default length **5**.
- Bands disagree:
  - ±45: [TD-DTO] as quoted; [TD-NMTT] snippet "default oscillator bands are ±45".
  - ±43: a snippet attributed to [TASC97].
  - ±40: the TD Alignment table (Hypov) and the DeMARK TradingView tutorials.
  - ±60: Wikipedia.
  - Use ±45 per DeMark's books. ±40 may be the current or Perl setting (Perl's "Recommended Settings" not read).
- An alternative secondary formula normalises by the 5-bar high−low range (Hypov). It does **not** match DeMark's quoted text.

### 7.2 Duration analysis — PUBLISHED (via snippets of [TD-NMTT] and [TASC97])
- TD Duration Analysis counts the consecutive bars the oscillator stays beyond a band and separates **"mild"** from **"severe"** readings by that length.
- [TASC97] snippet: the time in the oversold zone must be **less than six** bars for a valid low-risk buy. So 6+ bars = severe, meaning trend strength; avoid fading it.
- The exact wording was not read in full.

### 7.3 TD POQ (Price Oscillator Qualifier) — PUBLISHED that it exists [TASC97; TD-NMTT]; exact rules COMMON INTERPRETATION
- The secondary buy rule (Hypov):
  - REI below −40;
  - the last bar closed below the prior close;
  - the next bar opens <= the highs of the prior two bars;
  - it trades above its open and above the highs of the two prior bars.
- **Conflict:** Hypov writes "below −40 for six or more bars", which contradicts DeMark's duration logic (fewer than 6 bars = mild = tradeable).
- **Use the DeMark duration rule.** Treat the POQ trigger as UNVERIFIED. POQ is not in Perl's table of contents.

### 7.4 TD DeMarker I / II, TD Pressure, TD ROC — COMMON INTERPRETATION (Perl ch. 7 not read)
- **DeMarker I:**
  - DeMax = max(H − H[1], 0). DeMin = max(L[1] − L, 0).
  - DeM = ΣDeMax / (ΣDeMax + ΣDeMin).
  - Period 13 (Hypov) vs 14 (MetaTrader's generic version).
  - Zones 60/40 in DeMark usage; 0.7/0.3 in generic versions.
- **DeMarker II** (Hypov, garbled):
  - Buying pressure (H − C[1]) + (C − L), floored at 0.
  - Divided by itself plus selling pressure (C[1] − L) + (H − C).
  - Period not given.
- **TD Pressure:** cumulative ((C − O)/(H − L)) × volume. Bands conflict (60/40 vs 82/12).
- **TD ROC:** C / C[12], with bands 102.5 / 97.5 (or 101/99).
- Duration-style signal rules exist, but the secondary text is internally inconsistent (13-bar vs 6-bar).
- All UNVERIFIED.

### 7.5 DeMark guidance on combining with Setup/Countdown
- [P1] (Perl): overlaying Sequential on an oscillator (RSI etc.) is possible, but "evaluate price action first". He recommends confirmation from other TD indicators.
- [TD-NMTT] / [TASC97]: POQ plus duration is the "trigger" for oscillator extremes.
- No primary text found that says "a 13 with oscillator divergence = low risk" as a formal rule. UNKNOWN.

---

## 8. Qualification, perfection, termination, and entry patterns

- **Perfection** applies only to Setups (§1.5). **Qualification** applies to breakouts of TDST, TD Lines, retracements and risk levels (§5.3), plus the 13-vs-8 countdown qualifier (§2.3).
- **TD Termination Count:** see §2.9 (open vs close on bar 13).
- **Camouflage, Clop, Clopwin, Open, Trap** [P1 "Alternative Strategy for Entering a Long Position"] are **entry triggers**, not exhaustion tools. DeMark suggests them "in conjunction with TD Sequential or TD Combo".
  - **Camouflage buy:** `C < C[1]`, `C > O`, `L < true low two bars earlier`. Enter on the close.
  - **Clop buy:** open below both the prior close and the prior open, then trades above both.
  - **Clopwin buy:** the open and close are both inside the prior bar's open–close range, and `C > C[1]`.
  - **TD Open buy:** open below the prior low, then trades above the prior low.
  - **TD Trap buy:** open inside the prior bar's range, then breaks above the prior high.
  - Sell versions mirror these. Some clauses were cut off in the extraction, but the sell-side text confirms them.

---

## Elements I could not verify from primary sources

1. **The Combo countdown in detail:** the exact 4-condition set (`<` vs `<=` on lows), the **Version II bar 11–13 rule** (secondary sources disagree), and the rules behind DeMark Analytics' "Standard/Conservative/Aggressive" Combo settings.
2. **Recycling when the new setup is 1.618–2.0× or larger than 2.0× the prior setup,** and when it is smaller but not "within" the prior one. Perl 2008 (1.0–1.618, 18 bars) and DeMark Analytics now (100–200%, 22 bars) differ, and neither covers every case. The date of the change is unconfirmed.
3. **The TDST bar range:** bars 1–9 vs the extended setup vs the 4 pre-setup bars. Also "highest true high" vs "highest high" (the official pages say true high; DeMark's 2007 interview says "highest price").
4. **The current official Risk Level arithmetic** (DeMark Analytics does not publish it). Perl's formula is the only published one. Setup and 9-13-9 risk levels are Perl's own rules.
5. **TD Propulsion** rules and targets (the 23.6/47.2% or 25/50% figures are secondary only). No "Propulsion Exhaustion" found.
6. **TD D-Wave** bar counts (21/13/8 vs 21/8/21/13/34) and its projection ratios.
7. **TD Line** point qualifiers and **which projector** (lowest low vs lowest close) Perl/DeMark use for the objective.
8. **TD REI bands** (±45 vs ±43 vs ±40) and the exact POQ trigger. Also the **DeMarker I/II, Pressure and ROC** formulas and defaults (Perl ch. 7 not read).
9. **Any formal multi-timeframe rule** (e.g. a lower-TF 13 inside a higher-TF 9). Only Perl's discretionary guidance exists. The official "Resonance" study is proprietary.
10. **A formal "Countdown perfection" or "13 with divergence" rule.** None found.
11. **Range Projection:** only the 1994 formula, seen through preview snippets.

Recommended next step for exactness: obtain Perl (2008) chapters 2–9 (library or purchase), which carry the "Recommended Settings" for every study above, and DeMark Analytics' current documentation (Bloomberg DeMark help or Symbolik), which reflects the post-2009 rules (22-count recycle, 100–200% band, Combo versions).
