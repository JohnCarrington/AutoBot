# Wave identification review and the 4 December move, reconstructed

> **Superseded in part (5 Dec): see `RECOMMENDED_METHOD.md` section 5.** The 4h momentum comparison here used the readings at the price lows. Measured at the oscillator's own extremes, it shows divergence (W3 −116.1 against W5 −78.8). The preferred count is now E (W4 a sideways flat ending 13092.4), with B as the alternate.

Owner's brief, 5 December 2026 (second round). This is a review of the method itself.

- No historical testing; no production change; no strategy work.
- Prices are GBPUSD sell prices; 12925 means 1.2925; UK time = UTC.
- Everything in sections 2–5 uses only candles finished by 06:13 on 4 Dec. Later prices appear only in the sections
  marked **after the fact**.
- Scripts: `recon_waves.py` and `competing_counts.py`, with their `_output.txt` files.

## Summary

1. **The move from 13134.7 was the right move to examine, but its waves were cut wrongly** by both earlier versions.
   - v1 used a fixed 0.2 ADR minimum. It split the move into 10 impulses, because it counted small wiggles as waves.
   - v2 used a fixed 0.5 ADR minimum. It merged waves (iii), (iv) and (v), because the 12951.5 → 12990.5 bounce
     (39.0 pips) fell 0.5 pip short of 39.5.
   - Both rest on one **absolute** threshold. Established wave analysis does not work that way.
2. **Established practice identifies waves by their proportion to neighbouring waves of the same degree, and nests
   degrees** (an impulse subdivides 5-3-5-3-5).
   - **Rules** remove impossible counts.
   - **Guidelines** rank the rest: alternation, equality, channel, the "right look".
   - **Momentum** checks a count: wave 3 is strongest, wave 5 diverges.
   - An **alternate count** is always kept, with a price that would invalidate it.
3. **The scales disagree because maturity depends on degree.** On 4 Dec the same price was:
   - the fifth wave of a minor five: mature;
   - inside a larger decline whose 4-hour momentum was at its strongest: not mature;
   - early in a breakdown from a 10-month range.

   "Where will the move end?" has a different answer at each degree.
4. **At 06:13 the counts that survive the rules, ranked by guidelines and momentum, point to an end of the minor move
   at 12916–12921.**
   - Three projections from two degrees meet there: (v) = 0.618 × (i) at 12915.8; (v) = 0.382 × (i)–(iii) at 12920.5;
     intermediate W5 = 1.272 × W1 at 12919.6.
   - The next lower cluster is 12861–12877.
   - **After the fact:** the low was 12917.3 at 10:15. Price rose above the (iv) high, 12990.5, at 13:30, the standard
     signal that a five has ended.
5. **This is a reconstruction made after the outcome was known.** The ratio choice in step 4 is not uniquely
   dictated by the guidelines (see 4.2). The method has to be fixed and then applied blind before anyone can say it
   works. That needs the owner's approval of the method first, as instructed.

## 1. How established wave analysis identifies waves and degrees

Sources (secondary summaries; primary texts are Frost & Prechter, *Elliott Wave Principle*, and Neely, *Mastering
Elliott Wave*):

- [StockCharts guidelines](https://chartschool.stockcharts.com/table-of-contents/market-analysis/elliott-wave-analysis-articles/guidelines-for-applying-elliott-wave-theory)
- [LuxAlgo Elliott guidelines](https://www.luxalgo.com/library/concept/elliott-guidelines/)
- [Babypips cardinal rules](https://www.babypips.com/learn/forex/the-3-cardinal-rules-and-some-guidelines)
- [NEoWave summary](https://www.ibiblio.org/pub/archives/misc.invest/information/technical/elliott-wave/neowave.html)
- [LiteFinance NEoWave series](https://www.litefinance.org/blog/for-professionals/neo-wave-theory-and-pattern-explained/)
- [5/35 oscillator](https://www.luxalgo.com/library/concept/5-35-oscillator/)
- [diagonal rules](https://www.nasdaq.com/articles/ellliott-wave-basics-variations-motive-waves-2011-06-28)

| Practice | What it says | Effect on our method |
|---|---|---|
| **Hard rules** | Wave 2 never retraces all of wave 1; wave 3 is never the shortest; wave 4 never enters wave 1's territory, except in diagonals | used to **remove** counts, not to rank them |
| **Diagonal rules** | Contracting: 3 < 1, 4 < 2, 5 < 3. Expanding: 3 > 1, 4 > 2, 5 > 3. Waves 1 and 4 overlap | the 3–4 Dec diagonal reading fails both (2.4) |
| **Degree and nesting** | Each wave subdivides into waves one degree lower: 5-3-5-3-5 for impulses, 5-3-5 for zigzags | a single fixed threshold cannot do this; degrees must be nested |
| **Proportion ("right look")** | Waves of the same degree should be comparable in price **or** time. NEoWave formalises this as rules of similarity and proportion between adjacent monowaves | thresholds must be **relative to the adjacent waves**, not absolute (exact NEoWave values not verified from the primary text) |
| **Guidelines** | Equality (when wave 3 extends, waves 1 and 5 tend to equality or 0.618); alternation (2 and 4 differ, one sharp and one sideways); channelling (wave 5 ends near the parallel through wave 3); wave 4 often ends near the previous fourth wave of lesser degree | used to **rank** the counts that pass the rules |
| **Momentum** | The strongest momentum is in wave 3. Wave 4 brings the 5/35 oscillator back towards zero. Wave 5 makes a new price extreme with weaker momentum; without that divergence, the "fifth" is probably an extended third | a test that **distinguishes** counts (question 6) |
| **Alternate count** | Keep a preferred and an alternate count, each with the price that invalidates it | the output should be two counts with invalidation levels, not one |

**Why the earlier versions failed.** A zigzag with one ADR threshold is not a wave identification method. The 0.5-pip
case shows why: a 39.0-pip, 27.7% retracement after a 140.9-pip leg is plainly a wave of the same degree as the 78.5-pip
wave (ii), at half its price size. Only an absolute cutoff excludes it.

## 2. The 4 December move, in time order (before 06:13)

### 2.1 Higher degree (2 ADR swings)

| When | Swing | Note |
|---|---|---|
| 13 Jan 2025 | 12099.2 low | |
| 27 Jan 2026 | 13868.5 high | end of the 1,769-pip rally |
| Feb–Oct 2026 | range 13135.9–13711.6 | lows 13256.8 (23 Mar), 13157.7 (31 Mar), 13139.9 (24 Jun), 13135.9 (14 Oct) |
| 4 Nov | 13503.1 high | last rally inside the range |
| 18 Nov | floor 13135.9 broken | breakdown from the 10-month range |

**Higher-degree targets, all far below 4 Dec:**
- 61.8% retracement of the rally: 12775.1 (50% was 12983.9, passed on 3 Dec);
- range-height measured move: 12560.2.

### 2.2 Intermediate degree (1 ADR swings) from 13503.1

| Wave | Path | Size | Time | Notes |
|---|---|---|---|---|
| W1 | 13503.1 → 13334.0 (8 Nov) | 169.1 | 105 h | |
| W2 | → 13458.6 (10 Nov) | 124.6 | 35 h | 73.7% retracement, sharp |
| W3 | → 13010.1 (23 Nov) | 448.5 | 321 h | 2.65 × W1: the extended wave |
| W4 | → 13134.7 (27 Nov) | 124.6 | 90 h | 27.8% retracement, sideways (alternation with W2); stays below W1's low 13334.0, so no overlap |
| W5 | from 13134.7 | | | in progress |

### 2.3 Minor degree inside W5

| Wave | Path | Size | Time | Notes |
|---|---|---|---|---|
| (i) | 13134.7 → 13013.9 (30 Nov 15:00) | 120.8 | 74.8 h | |
| (ii) | → 13092.4 (1 Dec 10:30) | 78.5 | 19.5 h | 65.0% retracement |
| (iii) | → 12951.5 (3 Dec 09:10) | 140.9 | 67.5 h | 1.166 × (i) |
| (iv) | → 12990.5 (3 Dec 12:50) | 39.0 | 3.7 h | 27.7% retracement; stays below (i)'s low 13013.9, so no overlap |
| (v) | from 12990.5 | 47.4 so far | | broke the (iii) low at 05:35; low 12943.1 at 05:40 |

**Sub-waves of (iii)**, at the next degree down: 13092.4 → 13010.2 → 13032.2 → 13007.4 → 13035.6 → 13000.4 →
13018.0 → 12956.7 → 12981.2 → 12951.5. That is an overlapping, choppy decline.

### 2.4 Momentum at each wave extreme

5/35 oscillator on median price; MACD (12, 26, 9) histogram; RSI14.

| Point | 4h 5/35 | 4h RSI | 1h 5/35 | 1h MACD hist. | 1h RSI |
|---|---|---|---|---|---|
| W1 end 13334.0 | −59.0 | 35.7 | −67.0 | −1.87 | 24.2 |
| W3 end 13010.1 | −59.1 | 32.5 | −54.8 | −10.79 | 23.2 |
| (i) 13013.9 | −14.8 | 31.8 | **−47.1** | −4.85 | 26.3 |
| (iii) 12951.5 | −70.2 | 31.4 | **−37.9** | −2.37 | 36.6 |
| 06:13, low 12943.1 | **−76.1** | 27.8 | **−18.2** | −0.09 | 34.4 |

**Other readings at 06:13:**
- the week had used 96% of its average range (week high − AWR = 12935.9);
- TD: 1h Sequential 13 on 3 Dec 13:00; the 4h 13 was stale (18 Nov); 4h Combo at 11.

## 3. The competing interpretations at 06:13, and the reasoning for each

| # | Interpretation | Basis | Rules | Guidelines and momentum | Status at 06:13 |
|---|---|---|---|---|---|
| **A** | Five waves down from 13503.1; **W5** in progress from 13134.7 | 1 ADR swings | all pass | W3 extended and alternation hold. **Against:** a true W5 should diverge on the 4h oscillator against W3 (−59.1), but it reads −76.1, stronger. By practice, "no divergence means the fifth is probably an extended third" | possible, weakened at the intermediate degree |
| **A′** | Same points, relabelled: (1) = 13503.1–13334.0, (2) = 13458.6, and wave **3 of (3)** running from 13134.7 | the 4h momentum peak | all pass | fits "strongest momentum is wave 3" on 4h | preferred at the intermediate degree |
| **B** | Inside the move from 13134.7: **(v) of a minor five** from 12990.5 | relative proportion: (iv) is half of (ii) in price and is a wave of the same degree | all pass ((iv) does not overlap (i); (iii) is not the shortest) | 1h divergence builds across (i) → (iii) → (v) (−47 → −38 → −18): the fifth-wave signature. The 1h RSI divergence was not yet confirmed | **preferred for the active minor move**, under both A and A′ |
| **C** | **(iii) still in progress** from 13092.4; (iv) and (v) still to come | 0.5 ADR swings: the 39.0 bounce does not count | passes | **against:** wave (iii) should carry the strongest 1h momentum, but the 1h oscillator is weakest at the newest low | alternate count |
| **D** | The 3–4 Dec segment as an **ending diagonal** | overlap of 12990.5 above 12981.2 | **fails**: neither contracting nor expanding | – | rejected |

**A and A′ do not compete over the active move.** Both read the move from 13134.7 as a five that ends with (v).
They differ only on what follows:
- under A, a larger reversal;
- under A′, a wave-4 bounce, then lower.

That is why the scales gave different maturities. The minor move is mature. The intermediate decline is either at
its end (A) or in mid-course (A′). The higher-degree breakdown is young.

## 4. Termination prices by interpretation

### 4.1 Standard projections

| Count | Rule | Projection |
|---|---|---|
| B: (v) from 12990.5 | equality: (v) = 0.618 × (i) / = (i) | **12915.8** / 12869.7 |
| | (v) = 0.382 / 0.618 × (i)–(iii) (183.2) | **12920.5** / 12877.3 |
| | extended fifth: (v) = 1.0 / 1.618 × (iii) | 12849.6 / 12762.5 |
| | sub-channel (parallel to (ii)–(iv) through (iii)) | 12909.3 at 06:00; 12901.2 at 10:00 |
| A: W5 from 13134.7 | W5 = 0.618 × W1 / 1.0 × W1 (the equality guideline) | 13030.2 / 12965.6, **both already passed** |
| | W5 = 1.272 / 1.618 × W1 | **12919.6** / 12861.1 |
| | W5 = 0.382 / 0.618 × W1–W3 | 12946.4 (passed by 3 pips) / 12830.0 |
| | intermediate channel | 12811.7 at 06:00 |
| C: (iii) from 13092.4 | (iii) = 1.618 / 2.618 × (i) | 12896.9 / 12776.1; then (iv) and (v) still to come |
| Range (independent) | week high − AWR / day high − ADR | 12935.9 / 12888.8 |
| Higher degree | 61.8% of the rally / range breakdown | 12775.1 / 12560.2 |

### 4.2 How a zone is chosen, and the honest limit

**Cross-degree cluster.** Fibonacci "clusters", where ratios from different degrees meet, are the established way to
narrow a target. Taking the nearest tight cluster beyond the current low:

| Cluster | Members | Width |
|---|---|---|
| **12915.8–12920.5** | B: 0.618 × (i) and 0.382 × (i)–(iii); A: 1.272 × W1 (two degrees) | 4.7 pips |
| 12861.1–12877.3 | B: 0.618 × (i)–(iii) and (i); A: 1.618 × W1 | 16 pips |
| Range | 12935.9 lies just above the first cluster; the sub-channel (12901–12909) lies just below it | |

**Why this is not yet a proven method:**
- The equality guideline (0.618 or 1.0 × (i)) formally applies when (iii) is extended. Here (iii) was only 1.166 × (i).
  The guideline for that case (the fifth may extend) points to 12850 or lower, which was wrong.
- 1.272 × W1 is a common ratio, but not the guideline's first choice.
- So the nearest-cluster rule picks 12916–12921, but I am stating that rule after knowing the low. It must be written
  down and applied blind to other moves before it counts as evidence.

**The 12925 forecast.** It sits 4.5 pips above this cluster. Its stop, 12900, sits just under the sub-channel and the
cluster. That is consistent with this reading. It does not show that the external analyst used it.

## 5. Invalidation and confirmation for the preferred count (B)

**Invalidation of the termination zone:**
- a 15-minute close well below 12901 (the sub-channel); then count C, (iii) still running, takes over, aiming at 12897
  and lower;
- the count itself breaks only if a later bounce rises above (i)'s low, 13013.9, **before** a new low, which would be
  an overlap.

**Confirmation that the five is complete:** a move above the (iv) high, 12990.5. That is the standard confirmation,
and it comes **after** the turn.

**Continuation stays viable** at the higher degree under A′ even after the minor five ends: a wave-4 bounce, then
lower.

**After the fact:**

| Time | Event |
|---|---|
| 10:15 | low 12917.3, inside the 12915.8–12920.5 cluster |
| 13:30 | 12990.5 exceeded (the five confirmed); 13000 reached |
| close | the high after the low was 13012.7: (i)'s low 13013.9 was not regained by the end of the data (Friday 21:55) |

The 4h Combo reached 12 in the 04:00 bar and never 13.

## 6. Answers to the six questions

1. **Was the move correctly identified?** The 1 ADR swing from 13134.7 is a valid wave boundary (the end of W4, or the
   start of wave 3 of (3)). Its constituent waves were not correctly identified: v1 split them too finely and v2
   merged (iii)–(v).
2. **Is the swing method appropriate for Elliott analysis?** No. An absolute zigzag threshold ignores proportion and
   nesting. Practice judges a wave relative to its neighbours of the same degree, in price or time, then checks the
   rules.
3. **Does the higher-timeframe structure help?** Yes, as context.
   - It shows the 4 Dec move as one degree inside a larger decline: a 10-month range breakdown, with 4h momentum at its
     strongest.
   - It adds one projection to the cluster (W5 = 1.272 × W1).
   - It warns that the end of the minor move need not be the end of the decline.
4. **Why do scales disagree on maturity?** Wave structure is fractal: "how mature" depends on which degree's move is
   meant. The termination question has to name its degree. For the 4 Dec selloff that degree was minor; the
   intermediate and higher degrees were unresolved or young.
5. **How does practice resolve ambiguity?**
   - rules first (here they reject the diagonal);
   - then guidelines (alternation, equality, channel, proportion) and momentum;
   - then consistency across degrees;
   - then a preferred plus an alternate count, each with a price that would invalidate it.
6. **Can exhaustion measurements tell the counts apart?** Momentum can, and in the way practice describes.
   - The 1h divergence across (i), (iii) and (v) favours B over C.
   - The 4h non-divergence favours A′ over A.
   - TD counts did not discriminate (the 1h 13 came a day early; the 4h 13 was stale; Combo never reached 13).
   - Range use (AWR 96%) agreed with an end close to 12936 or below.

## 7. The method this points to (for review; not built, not tested)

1. **Waves by relative proportion and nesting:**
   - candidate turns from the smallest swings;
   - a turn counts as a wave of a given degree when it is comparable in price or time to its neighbours of that degree;
   - group upward into degrees, checking that each impulse subdivides 5-3-5-3-5.
2. **Filter every count through the hard rules and the diagonal rules.**
3. **Rank the surviving counts** by guidelines and by momentum at each degree (wave 3 strongest, wave 5 divergent).
   Output a preferred and an alternate count.
4. **Project the end of the active move at its own degree** with the standard ratios. Add the higher degree's ratios,
   the channel and the range. The zone is the nearest tight cluster that spans two or more degrees.
5. **Report** invalidation (the alternate count's trigger) and confirmation (the wave-4 extreme broken) separately from
   the projection.

## 8. Unresolved, for the owner

1. **The proportion test.** Which relative criterion should define "a wave of the same degree"? The NEoWave values (to
   be checked against the primary text), or another the owner prefers? This replaces the absolute threshold and is the
   key decision.
2. **Ratio choice when (iii) is not extended.** The guideline says the fifth may extend, which failed here. Should the
   cluster rule take precedence over the guideline in that case?
3. **Nearest cluster versus strongest cluster.** On 4 Dec the nearest won; the rule must be fixed before any test.
4. **A blind test.** Once 1–3 are fixed, apply the method unchanged to a set of moves the owner chooses, or to the
   external analyst's dated forecasts if a library becomes available, and judge projected ends against actual ends.
   Not started, as instructed.
