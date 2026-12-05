# Trend termination: recommended wave methodology and the 4 December reconstruction

Owner's brief, 5 December 2026. This answers the four wave-method questions left open in `WAVE_REVIEW.md` and
proposes a method built from established practice, with no size threshold of my own choosing. It then applies the
method to 4 Dec using only candles finished by 06:13.

- It is analytical only. No historical test was run, and none will be until the method is reviewed and approved.
- There are no strategy, architecture or production changes.
- Scripts: `recon_v3.py` (reconstruction), `countermoves.py` (nesting), `similarity.py` (the Rule of Similarity
  applied alone). Each has an output file.

**This corrects `WAVE_REVIEW.md` on two points (section 5):**

1. The 4h momentum comparison there was measured wrongly. Measured correctly, 4h momentum supports a fifth wave at
   intermediate degree.
2. Count B is no longer preferred. A different fourth-wave reading (count E) fits momentum and alternation better.

## 1. What established practice offers, and how far each part can be relied on

| Source | What it gives | Limitation |
|---|---|---|
| Elliott (Frost & Prechter, through StockCharts and Wikipedia; book not read directly) | Hard rules: wave 2 < 100% of wave 1; wave 3 is never the shortest; wave 4 does not enter wave 1's territory. Degree "by form, not size". Guidelines: alternation, equality (when 3 extends, 5 ≈ 1), wave 3 strongest, divergence in wave 5, channels. | It does not say mechanically where one wave ends and the next begins. That is left to the analyst's judgement of the "right look". |
| NEoWave (Neely) | An objective, bottom-up procedure: monowaves; retracement rules (m2/m1 bands at 38.2, 61.8, 100, 161.8, 261.8%); the Rule of Similarity and Balance (adjacent waves are at least 1/3 of each other in price or time); compaction of finished patterns into one wave of the next degree. | The full rule set is only in the book. I could verify only the 1/3 rule (from book excerpts), the retracement bands, flat proportions and truncation (from a secondary series). Neely himself says passing the 1/3 test means waves **might** be the same degree, not that they are. |
| Elliott oscillator (5/35; Tom Joseph's practice, through secondary sources) | Wave 3 holds the oscillator's extreme. Wave 4 pulls the oscillator back toward or through zero. Wave 5 makes a smaller extreme (divergence). The guideline is that the impulse being judged should span about 100–150 bars of the chart used. | The source is secondary. The 90–140% wave-4 figure comes from one vendor and is not used here. The oscillator "cannot label waves by itself". |
| Fibonacci clusters (Miner, Boroden; secondary) | Alternate price projections of 62/100/162%. A cluster is three or more relationships, from different swings, within a narrow range. | I found no published rule for cluster width, or for choosing between clusters. |

**Tested and set aside: the Rule of Similarity on its own** (`similarity.py`).

- I applied it alone to the one-bar swing chart (Gann) of 5-minute bars since 13503.1.
- Of 1,902 monowaves, only 9 were compacted. Small waves are "similar" to their small neighbours, so pairwise
  similarity never builds a higher degree.
- Neely's degree comes from compacting **recognised patterns**, which needs the full NEoWave rule set I don't have.
- Applied literally to adjacent waves, the rule would also reject the textbook intermediate fourth wave here. W4 is
  124.6 pips and 90.5 h against W3's 448.5 pips and 321 h, which is 0.28 in both price and time.
- I therefore use the rule only as a check, never as the deciding test.

## 2. Recommended answers to the four questions

### Q1. When are two waves the same degree? Nesting by rank, not a size threshold

**Recommendation: decide degree by nesting.**

- Inside a five-wave move, waves 2 and 4 are the two largest counter-moves.
- Each must be larger than every counter-move inside waves 1, 3 and 5.
- That applies at every degree in turn, from the top down.
- A counter-move is measured from the running extreme. For a down move, it is the rise from the lowest low so far to
  the highest high before that low is broken. The rise stays open until the low breaks.

**Why:**

- It follows from what degree means in Elliott: the waves of a five are of one degree, and their sub-waves are
  smaller.
- It uses only the rank order of the moves, so it gives the same structure whatever the size, timeframe or ADR. The
  0.5-pip problem cannot arise: wave (iv) at 39.0 pips qualifies because it is the second-largest counter-move and
  larger than everything inside wave (iii), not because it clears a size cut-off.
- It agrees with the "degree by form, not size" principle.

**Merits:** it is objective, scale-free and repeatable, and it uses only finished candles.

**Limitations:**

1. At the right edge it cannot be final. A larger counter-move may still come and re-rank the waves. That is the
   standard alternate count: "(iii) still extending".
2. It finds where the waves are, not what pattern they form. A sideways fourth wave (a flat or triangle) and "waves 1–2
   of the fifth" use the same price points, which is the B-versus-E question below. Practice settles that with the
   guidelines and momentum, so the method does the same (section 3, step 4).

The Rule of Similarity (1/3 in price or time) is kept as a warning only. A wave that fails it against both
neighbours is flagged for a closer look.

### Q2. Which ratios when wave 3 is not extended? Hard rules first, then a guideline branch chosen by momentum

**Recommendation:** pick the projection ratios from the extension status of waves 1 and 3, in this order.

1. **Hard rules first.** If wave 3 is shorter than wave 1, wave 5 must be shorter than wave 3, or wave 3 would be the
   shortest. That gives a hard limit, which no cluster or guideline may override.
2. **Wave 3 extended** (at least 1.618 × wave 1): wave 5 ≈ 1.0 or 0.618 × wave 1. This is the equality guideline,
   verified in the StockCharts text.
3. **Neither wave 1 nor wave 3 extended:** the guideline expects wave 5 to extend, to 1.0 or 1.618 × the travel of
   waves 1–3 (verified only in secondary sources). An extended wave is the strongest wave of its impulse, though, so an
   extended fifth needs the oscillator to make a **new** extreme.
   - If the oscillator is diverging when the decision is made, rank the extended-fifth branch below the non-extended
     ratios (0.618 × wave 1, 0.382 × waves 1–3, 1.0 × wave 1).
   - If the oscillator makes a new extreme, the extended branch becomes primary.

**Why:** it uses only established rules and guidelines. Where two guidelines conflict, it decides by a third
established guideline (where momentum peaks), not by which answer looks right afterwards.

**Limitation:** the guidelines are tendencies, not laws, and the ranking of ratios within a branch is not dictated.
So the method reports a **zone** built from every valid ratio in the branch, not a single favourite ratio.

### Q3. Nearest or strongest cluster? Both, as a bounded zone with a sequence

**Recommendation:** the termination zone runs from the **nearest valid projection** of the preferred count to the
**farthest point that count's rules allow**. That farthest point is the hard limit where one exists, otherwise the
strongest cluster.

- **Reference price:** the guideline projection of the **highest degree** that ends at the same point, here the
  intermediate W5 = W1. That is where the largest wave is expected to end.
- **Confidence:** set by how many independent degrees and families agree, not by which cluster is chosen.
- **Width:** set by the structure (rule limit and nearest ratio), not by a fixed fraction of ADR.
- **Sequence:** if price goes through the far edge, the count is wrong, not just the target. The alternate count then
  takes over with its own zone. This is how practice treats targets: a zone plus an invalidation level.

**Limitation:** no published rule sets cluster width or ranking, as far as I could find. This rule is my synthesis of
standard practice: a target zone, an invalidation level and alternate counts. It is not taken from one text.

### Q4. Blind test (proposal only, needs your approval; not run)

1. **Write and freeze the method first**, together with `recon_v3.py`. Nothing changes after the test starts.
2. **Decision events:** every time any degree's count reaches "in wave 5 with a confirmed wave 4", meaning the first
   break of the wave-3 extreme after wave 4. Degrees come from nesting, so no size threshold picks the sample.
3. **Record at each event:** zone, reference price, hard limit, momentum state, preferred and alternate counts.
4. **Score afterwards:** where the move actually ended, judged by the method's own confirmation (a break of the
   wave-4 extreme). Compare against the earlier baselines: the current extreme, and the median remaining extension.
5. **Data split:** keep 2024–2025 for development checks and 2026 as the held-out year.
6. **External forecasts:** if you can supply the external analyst's dated forecasts, they would make a second,
   independent test set.

## 3. The recommended method (steps; fixed before any test)

1. **Data:** 5-minute highs and lows, only candles finished at the decision time.
2. **Structure, top-down.** Start from the highest degree whose wave is in progress. At each degree, waves 2 and 4 (or
   B) are the largest counter-moves in rank order (Q1). Apply the hard rules. Every degree's wave in progress ends at
   the same price as the lowest-degree terminal wave inside it, so all degrees are projected together.
3. **Momentum timeframe for each degree:** the chart on which that wave spans about 100–150 bars (the oscillator
   guideline). For 4 Dec this gives 4h for the intermediate five (130 bars), 1h for count B's minor five (113) and 30m
   for count E's fifth wave (135). This replaces my earlier ad hoc choice of 1h and 4h.
4. **Choosing between counts that use the same points:**
   - wave 3 must hold the oscillator's own extreme, compared across the waves, not the reading at the price low;
   - the fourth wave must pull the oscillator back toward zero;
   - alternation between waves 2 and 4 (sharp against sideways);
   - the Rule of Similarity as a warning.

   The best-supported count is preferred. The next is the alternate, with the price that invalidates it.
5. **Projection:** ratios by extension status and hard rules (Q2), giving a zone with a reference price (Q3).
6. **Exhaustion, recorded before price reaches the zone:**
   - the wave position at each degree (a fifth of a fifth is terminal at two degrees);
   - oscillator divergence on each degree's timeframe;
   - TD counts as context only (Research 6 found no edge).
7. **Confirmation, after price reaches the zone; never scored as a prediction:** a break of the fourth wave's extreme.
   Invalidation: a break of the hard limit or of the zone's far edge.

## 4. The 4 December move at 06:13, reconstructed with this method

ADR20 = 79.0 pips. The low so far is 12943.1 (05:40).

**Higher degree.**

- The decline from 13675.5 (21 Aug) has A = 539.6 pips to 13135.9 (14 Oct), then B = 367.2 pips (68%) to 13503.1
  (4 Nov). The largest counter-move inside it is B.
- The move from 13503.1 is therefore wave C, or wave 3 of a larger decline. The data at 06:13 cannot separate the two.
- C = 1.0 × A at 12963.5 was already passed. The next targets, 1.272 × A at 12816.7 and 1.618 × A at 12630.0, are far
  off.
- Either way, the end of the intermediate five gives at least a fourth-wave or B-wave sized rally.

**Intermediate five from 13503.1** (nesting: the two largest counter-moves, both 124.6 pips, are W2 and W4).

| Wave | Price | Points | Notes |
|---|---|---|---|
| W1 | 13503.1 → 13334.0 | 169.1 | |
| W2 | → 13458.6 | 124.6, 73.7% | sharp, 34.6 h |
| W3 | → 13010.1 | 448.5 = 2.65 × W1 | extended. 4h oscillator extreme **−116.1** inside W3 |
| W4 | from 13010.1 | | pulled the 4h oscillator through zero (+23.8) |
| W5 | in progress | | 4h oscillator extreme so far **−78.8**: divergence against W3 |

The 4h evidence fits a fifth wave in progress at intermediate degree. That corrects `WAVE_REVIEW.md`, which compared
the readings at the price lows (−76 against −59) instead of the oscillator's extremes, and so wrongly favoured A′
("wave 3 of (3)").

**Where did W4 end? Two counts use the same price points.**

| | Count B: W4 simple, ended 13134.7 (27 Nov) | Count E: W4 a sideways flat, ended 13092.4 (1 Dec) |
|---|---|---|
| Reading | (i) 120.8 → 13013.9; (ii) 78.5 → 13092.4; (iii) 140.9 → 12951.5; (iv) 39.0 → 12990.5; (v) in progress | A 124.6 → 13134.7; B to 13013.9 (97% of A); C to 13092.4 (63% of A). W5: 1 = 85.0 → 13007.4; 2 = 28.2; 3 = 84.1 → 12951.5; 4 = 39.0 → 12990.5; 5 in progress |
| Nesting | met: (iv) 39.0 > largest inside (iii) 28.2; (ii) 78.5 > largest inside (i) 26.8 | met: 4 = 39.0 > largest inside 3 (24.5); 2 = 28.2 > largest inside 1 (22.0) |
| Hard rules | met | met. Because 3 < 1, wave 5 must stay above **12906.4** |
| Running extreme | (i) never broke W3's low 13010.1, so the W4 counter-move was still open: an awkward fit | the counter-move from 13010.1 stays open until 13010.1 breaks (2 Dec): W4 is one sideways correction, a natural fit |
| Alternation | W2 sharp, 34.6 h; W4 sharp, 90.5 h: weak | W2 sharp, 34.6 h; W4 sideways, 185 h: matches the guideline |
| Momentum (100–150-bar chart) | 1h: (i) **−47.1**, (iii) −38.8, (v) so far −27.6. The extreme falls in (i), not in (iii): against the guideline | 30m: 1 −32.8, 3 **−37.8**, 5 so far −10.5. Extreme in wave 3 and strong divergence in wave 5: as the guideline expects |
| Fourth-wave oscillator pullback | (iv) −27.6 on 1h: did not get near zero | 4 −5.6 on 30m: close to zero |
| Verdict | **alternate** | **preferred** |

**Right-edge alternate C: "the third wave still extending".**

- It needs a counter-move larger than 39.0 pips to appear later.
- The 30m divergence argues against it, because third waves carry the momentum extreme.
- It stays open until wave 4's extreme is broken.

**Termination projections at 06:13**

| Count, degree | Projection | Price |
|---|---|---|
| E, minor wave 5 (non-extended branch; 3 ≈ 1 is capped by the rule) | 0.618 × wave 1 / 0.382 × waves 1–3 | 12938.0 / 12936.7 |
| E, intermediate W5 (W3 extended, so W5 = W1: the equality guideline) | 1.0 × W1 from 13092.4 | **12923.3** (reference price) |
| E, minor wave 5 | 1.0 × wave 1 / 0.618 × waves 1–3 / **hard limit (5 < 3)** | 12905.5 / 12903.4 / **12906.4** |
| E, intermediate W5 | 0.382 × W1–W3 | 12904.1 |
| B (alternate), minor (v), non-extended (1h divergence, so the extended branch ranks lower) | 0.618 × (i) / 0.382 × (i)–(iii) | 12915.8 / 12920.5 |
| B, intermediate W5 | 1.272 × W1 | 12919.6 |
| B, extended branch (ranked lower) | 1.0 × (i) / 1.0 × net (i)–(iii) | 12869.7 / 12807.3 |

**The method's answer at 06:13:**

- **Termination zone 12936.7–12906.4.** The nearest valid projection is 12936.7. The far edge is count E's hard limit
  at 12906.4, which also holds a cluster of four relationships across two degrees.
- **Reference price 12923.3**, the intermediate W5 = W1.
- **Exhaustion before arrival:**
  - wave 5 of W5, so terminal at two degrees;
  - divergence on every degree's chart: 30m (−10.5 against −37.8), 1h (−27.6 against −47.1), 4h (−78.8 against
    −116.1);
  - an exhausted intermediate five, inside a higher degree that the data cannot yet resolve (C, or wave 3).
- **Invalidation:** a break below 12906.4 rules out count E. Count B then applies, with its own zone of
  12920.5–12869.7.
- **Confirmation (after the fact):** a break above 12990.5, the wave-4 high.

**After the fact (not used above):**

- The low was **12917.3** at 10:15. That is inside the zone, 6.0 pips beyond the reference price and 10.9 pips short of
  the hard limit.
- The wave-4 high of 12990.5 was exceeded at 13:30, confirming the five.
- The rally reached 13012.7. That stayed below B's (i) low (13013.9, by 1.2 pips) but went above E's wave-1 low
  (13007.4).
- In count E, a rally above wave 1's low rules out "wave 3 still extending" (it would overlap wave 1).
- The data ends on 4 Dec, so whether 12917.3 ended the intermediate decline is not yet known.
- The external analyst's 12925 lies inside the zone, 1.7 pips from the reference price.

## 5. Honest assessment

**What the method fixes:**

- No size threshold: degree comes from rank and nesting.
- The momentum timeframe comes from an established guideline, not my choice.
- Ratio choice follows rules and momentum, not the outcome.
- The B-against-E choice is decided by three independent guidelines: running extreme, alternation and where momentum
  peaks.

**What is still uncertain:**

1. **This is one case, and I designed the method after seeing 4 Dec.**
   - I did not tune any ratio, but I did choose which established procedures to adopt.
   - Count E only emerged because I re-measured the fourth wave with the running extreme, which is a principled step.
     That I had already seen where the low fell is still a risk of bias, and only the blind test (Q4) can rule it out.
2. **The zone is 30 pips wide (0.38 ADR).** That is useful for recognising exhaustion, but it is not a single price.
   The reference price was 6 pips from the low here; one case says nothing about how often that happens.
3. **B against E is decided by guidelines, not rules.** Under B, the low fell inside B's cluster. Under E, it fell
   inside E's zone. Both readings "worked" here, which flatters the method.
4. **The primary texts were not available.** I could not check Frost & Prechter and Neely directly. NEoWave's full
   compaction procedure, the strongest objective method for degree, is out of reach without the book. If you can
   provide either book, the method's weakest links can be checked: pattern recognition for flat against impulse, and
   cluster ranking.
5. **The higher degree (C against wave 3) is unresolved at 06:13.** It decides whether the termination is a turn or
   only a pause, and the method does not settle it.

**Corrections to `WAVE_REVIEW.md`:**

- The 4h comparison should use the oscillator's extremes. W3 −116.1 against W5 −78.8 is a divergence, so A′ is weakened.
- The B-count 1h comparison, (i) −47.1 against (iii) −38.8, puts the momentum extreme in (i). That weighs against B.
- The preferred count is now **E**, with B as the alternate.

## 6. Decisions needed

1. Approve, change or reject Q1–Q4 as recommended.
2. Approve the blind test design (Q4) before anything runs.
3. If they can be provided: the external analyst's dated forecasts (an independent test set), and access to Frost &
   Prechter and to Neely's *Mastering Elliott Wave* (to check the rules used here).

## Sources

- [StockCharts: guidelines for applying Elliott Wave theory](https://chartschool.stockcharts.com/table-of-contents/market-analysis/elliott-wave-analysis-articles/guidelines-for-applying-elliott-wave-theory)
  (equality; alternation; fourth-wave depth; channels; fifth-wave speed)
- [Wikipedia: Elliott wave principle](https://en.wikipedia.org/wiki/Elliott_wave_principle) (degree by form; rules;
  wave 4 < 38.2%; divergence in wave 5; the Batchelor–Ramyar critique)
- [Neely, Mastering Elliott Wave (excerpt copy)](https://pdfcoffee.com/mastering-elliott-wave-present-glenn-neely-pdf-free.html)
  (Rule of Similarity and Balance: 1/3 of price or time; "might be" the same degree). Unofficial copy; to be checked
  against the book. [Book's own Chapter 1](https://masteringelliottwave.com/chapter-1/)
- [LiteFinance NEoWave series](https://www.litefinance.org/blog/for-professionals/neo-wave-theory-and-pattern-explained/)
  (retracement bands; flat B 90–110% of A; truncation; monowave)
- [LuxAlgo: 5/35 oscillator](https://www.luxalgo.com/library/concept/5-35-oscillator/) (wave 3 extreme; wave 4 toward
  zero; wave 5 divergence; 100–150 bars)
- [CQG: Elliott wave studies](https://help.cqg.com/cqgic/22/Documents/elliottwaveew.htm) (oscillator-based wave tools)
- [Miner, High Probability Trading Strategies: glossary](https://www.oreilly.com/library/view/high-probability-trading/9780470181669/18_glossary.html)
  (alternate price projections 62/100/162%)
- [Boroden: Fibonacci price clusters](https://tradingmarkets.com/?p=661586)
- [IC Markets: wave extension guidelines](https://www.icmarkets.com/blog/?p=34669) and
  [LuxAlgo: Fibonacci wave relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) (fifth
  extends when 1 ≈ 3; 1.618 × waves 1–3). Secondary sources.
