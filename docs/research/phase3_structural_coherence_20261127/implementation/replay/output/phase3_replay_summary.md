# Phase 3 historical replay, 18-27 Nov 2026 (generated 2026-11-28T17:15:55Z)

STP replay on the recovered store: 710 tracker runs; events to 27 Nov 18:30 sha256 `af32943b5c1a79aaff29fd9e871b81769eea41e02c90964e54f63838a95c3652`; re-plan times computed: 59.

Ideas that reached Trading._place: 495; reached the SCA position in production (not refused by the then-active STP gate or an entry filter): 326.

## Structural decisions (ideas that reached the SCA position)

| State | Ideas | BUY | SELL |
|---|---|---|---|
| S1 aligned | 25 | 0 | 25 |
| S2 neutral | 195 | 84 | 111 |
| S3 approaching opposing | 2 | 1 | 1 |
| S4 within unresolved opposing | 25 | 20 | 5 |
| S5 confirmed rejection | 43 | 34 | 9 |
| S6 confirmed breakout | 18 | 16 | 2 |
| S7 confirmed continuation | 18 | 18 | 0 |
| UNKNOWN structure unknown | 0 | 0 | 0 |

Unverifiable S4: 0.

## Trades (IG-reconciled figures)

| Opened (UTC) | Strategy | Dir | Entry | Pips | By | SCA | Why | Gate on (Phase 2) |
|---|---|---|---|---|---|---|---|---|
| 11-18T07:30:02 | Asian range breakout | sell | 13179.8 | 21.7 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T09:30:01 | Bollinger bounce | buy | 13161.5 | 7.2 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T12:37:37 | EMA pullback | sell | 13156.2 | -12.6 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T15:44:06 | breakout | sell | 13153.7 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T16:20:25 | EMA pullback | sell | 13140.8 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T16:37:27 | slow grind | sell | 13138.2 | -15.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-18T19:50:58 | level reversal | sell | 13135.7 | -11.3 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T07:35:02 | Asian range breakout | buy | 13155 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T11:00:17 | slow grind | buy | 13169.7 | -15.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T12:10:01 | session sweep | sell | 13150.9 | 28.9 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T15:40:00 | Bollinger bounce | buy | 13116.3 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T17:20:03 | Bollinger bounce | buy | 13105.9 | 0.4 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T19:33:16 | level reversal | buy | 13102.7 | -3.5 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-19T19:51:09 | EMA pullback | sell | 13094.8 | -7.9 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T06:07:42 | level reversal | buy | 13109.6 | -17.3 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T07:15:01 | Asian range breakout | buy | 13120.8 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T07:25:06 | Bollinger bounce 5m | sell | 13114.8 | -1.7 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T07:30:00 | session sweep | sell | 13113.5 | 7.5 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T13:10:24 | level reversal | buy | 13126.2 | -26.1 | owner | S4 watch and wait | STP-GBPUSD-20261120-1300-8 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wat | n/a |
| 11-20T13:25:12 | slow grind | buy | 13126.9 | -15.0 | bot | S4 watch and wait | STP-GBPUSD-20261120-1300-8 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wat | n/a |
| 11-20T13:30:03 | Bollinger bounce | sell | 13119.6 | 2.9 | bot | S1 permit | S1 aligned | n/a |
| 11-20T13:32:09 | Bollinger bounce 5m | sell | 13118.9 | 0.0 | bot | S1 permit | S1 aligned | n/a |
| 11-20T13:35:02 | session sweep | sell | 13116.2 | 0.9 | bot | S1 permit | S1 aligned | n/a |
| 11-20T14:45:07 | Bollinger bounce 5m | sell | 13107.4 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T17:55:30 | level reversal | sell | 13096.1 | 2.9 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T18:42:26 | EMA pullback | sell | 13092.3 | -1.4 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T18:45:03 | level reversal | sell | 13089.7 | 3.7 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-20T19:31:49 | breakout | sell | 13084.7 | -6.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T01:47:32 | slow grind | buy | 13109.1 | 20.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T06:00:31 | level reversal | buy | 13121.9 | -14.6 | bot | S4 watch and wait | STP-GBPUSD-20261123-0100-10 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-23T06:45:37 | EMA pullback | buy | 13128.2 | -12.0 | bot | S4 watch and wait | STP-GBPUSD-20261123-0100-10 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wa | n/a |
| 11-23T09:00:01 | Asian range breakout | buy | 13132.6 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T09:05:00 | Bollinger bounce | sell | 13127.4 | 14.8 | bot | S1 permit | S1 aligned | n/a |
| 11-23T09:10:01 | session sweep | sell | 13124.7 | 12.2 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T10:21:06 | level reversal | sell | 13106.2 | 20.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T10:42:01 | Bollinger bounce 5m | buy | 13110.9 | -7.3 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T10:57:55 | slow grind | sell | 13105.8 | 20.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T12:26:42 | Bollinger bounce 5m | buy | 13097.2 | -12.0 | bot | S4 watch and wait | STP-GBPUSD-20261123-1200-13 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-23T12:30:00 | session sweep | buy | 13097.9 | -13.5 | bot | S4 watch and wait | STP-GBPUSD-20261123-1200-13 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-23T13:00:12 | Bollinger bounce 5m | buy | 13082.7 | -12.0 | bot | S4 watch and wait | STP-GBPUSD-20261123-1300-14 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-23T14:25:00 | New York open reversal | buy | 13076.8 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T14:25:14 | level reversal | buy | 13077.3 | -21.4 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T14:39:42 | EMA pullback | sell | 13061.4 | 30.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T14:50:51 | level reversal | sell | 13055.2 | 20.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T15:30:02 | Bollinger bounce | buy | 13043.8 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T15:30:02 | Bollinger bounce 5m | buy | 13043.2 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T15:54:54 | EMA pullback | sell | 13028.5 | 6.7 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T16:10:02 | Bollinger bounce | buy | 13025.5 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T16:15:07 | slow grind | sell | 13017.1 | -6.1 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T16:35:01 | Bollinger bounce | buy | 13022.1 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T17:00:07 | Bollinger bounce 5m | buy | 13020.7 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T18:00:03 | Bollinger bounce | buy | 13013.8 | 5.9 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-23T18:01:16 | Bollinger bounce 5m | buy | 13015.8 | 4.1 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T07:15:02 | session sweep | buy | 13038.3 | -2.3 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T08:55:01 | breakout | buy | 13050.3 | 50.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T08:55:01 | Asian range breakout | buy | 13050.3 | 8.4 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T08:55:13 | slow grind | buy | 13050.9 | 10.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T12:39:17 | slow grind | buy | 13089.9 | 8.9 | owner | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T13:20:03 | Bollinger bounce | sell | 13096.4 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T13:32:21 | Bollinger bounce 5m | sell | 13093.9 | -8.2 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T13:32:21 | level reversal | sell | 13093.9 | -16.6 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-24T15:30:26 | level reversal | buy | 13113 | 1.4 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T03:37:31 | slow grind | sell | 13096.5 | 20.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T07:40:01 | Asian range breakout | sell | 13079.1 | 5.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T08:05:00 | breakout | sell | 13071.6 | -6.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T11:00:10 | EMA pullback | sell | 13065 | -12.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T12:25:01 | session sweep | buy | 13076.3 | -6.0 | owner | S4 watch and wait | STP-GBPUSD-20261125-1200-29 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-25T15:00:02 | breakout | sell | 13053.7 | -6.0 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T15:05:01 | session sweep | buy | 13061.8 | 61.4 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | n/a |
| 11-25T17:06:04 | Bollinger bounce 5m | buy | 13106.9 | 4.7 | bot | S2 permit | S2 neutral: no live STP opportunity in a conflicting position | authorised STP-GBPUSD-20261125-1700-34#t1 |
| 11-25T18:02:03 | slow grind | buy | 13119 | -15.0 | bot | S4 watch and wait | STP-GBPUSD-20261125-1800-35 S4(a): the entry is at this live opposing zone, unresolved | n/a |
| 11-25T18:45:03 | slow grind | buy | 13127.1 | -5.1 | bot | S4 watch and wait | STP-GBPUSD-20261125-1800-35 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wa | n/a |
| 11-25T19:10:00 | EMA pullback | buy | 13126.9 | -5.7 | bot | S4 watch and wait | STP-GBPUSD-20261125-1800-35 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wa | n/a |
| 11-25T20:05:14 | Bollinger bounce 5m | sell | 13120.2 | -4.4 | bot | S1 permit | S1 aligned | authorised STP-GBPUSD-20261125-1800-35#t1 |
| 11-26T06:01:00 | Bollinger bounce 5m | buy | 13102.2 | 4.5 | bot | S5 permit | S5 confirmed rejection | authorised STP-GBPUSD-20261126-0000-37#t1 |
| 11-26T06:30:02 | Bollinger bounce 5m | sell | 13100.3 | -7.3 | bot | S5 permit | S5 confirmed rejection | authorised STP-GBPUSD-20261126-0400-38#t1 |
| 11-26T11:40:01 | Bollinger bounce 5m | buy | 13100.6 | 14.0 | bot | S6 permit | S6 confirmed breakout | authorised STP-GBPUSD-20261126-0000-37#t2 |
| 11-26T11:45:02 | breakout | sell | 13099.1 | -6.0 | bot | S4 watch and wait | STP-GBPUSD-20261126-0000-37 S4(a): the entry is at this live opposing zone, unresolved; STP-GBPUSD-20261126-04 | n/a |
| 11-26T11:55:14 | slow grind | sell | 13096.7 | -15.0 | bot | S4 watch and wait | STP-GBPUSD-20261126-0000-37 S4(a): the entry is at this live opposing zone, unresolved; STP-GBPUSD-20261126-04 | n/a |
| 11-26T12:51:33 | Bollinger bounce 5m | sell | 13104.6 | -6.4 | bot | S3 permit | S3 approaching opposing | authorised STP-GBPUSD-20261126-0400-38#t2 |
| 11-26T14:22:55 | Bollinger bounce 5m | sell | 13114.8 | 2.1 | bot | S1 permit | S1 aligned | authorised STP-GBPUSD-20261125-1800-35#t5 |
| 11-27T06:55:04 | Bollinger bounce 5m | buy | 13124.3 | -2.0 | bot | S6 permit | S6 confirmed breakout | authorised STP-GBPUSD-20261127-0300-56#t1 |
| 11-27T10:00:00 | breakout | buy | 13126.3 | -6.0 | bot | S7 permit | S7 confirmed continuation | n/a |
| 11-27T12:01:27 | Bollinger bounce 5m | buy | 13130 | -1.4 | owner | S7 permit | S7 confirmed continuation | refused: no live STP BUY opportunity whose zone the rejection candle (Fri 27 Nov 11:40 GMT) reached |
| 11-27T15:11:16 | Bollinger bounce 5m | sell | 13106.5 | 9.0 | owner | S5 permit | S5 confirmed rejection | authorised STP-GBPUSD-20261125-1800-35#t8 |
| 11-27T15:47:10 | slow grind | sell | 13102.6 | 4.3 | owner | S4 watch and wait | STP-GBPUSD-20261127-1500-58 S4(b): the entry is beyond this opposing zone's break price, which STP holds in Wa | n/a |

## Outcome counts (bot trades; owner closes kept apart)

- bot trades 70: refused by the SCA 11 (losers 11, winners 0, pips -125.9); permitted 59 (winners preserved 25)
- owner-closed trades 16: the SCA would refuse 3

## Breadth over every idea that reached Trading._place (495)

| State | Ideas | BUY | SELL |
|---|---|---|---|
| S1 aligned | 33 | 0 | 33 |
| S2 neutral | 260 | 104 | 156 |
| S3 approaching opposing | 12 | 4 | 8 |
| S4 within unresolved opposing | 88 | 53 | 35 |
| S5 confirmed rejection | 45 | 35 | 10 |
| S6 confirmed breakout | 23 | 18 | 5 |
| S7 confirmed continuation | 34 | 34 | 0 |
| UNKNOWN structure unknown | 0 | 0 | 0 |

## Ideas that could be released by an SCA refusal (changed behaviour, not simulated)

| Idea (UTC) | Strategy | Dir | Recorded refusal | Blocking trade(s), all refused by the SCA | SCA state of the idea |
|---|---|---|---|---|---|
| 11-23T06:05:03 | level reversal | buy | level reversal already has 1 trade(s) open (at most 1) | 11-23T06:00 level reversal | S4 |
| 11-23T12:31:08 | Bollinger bounce 5m | buy | Bollinger bounce 5m already has 1 buy trade(s) open (at most 1 each wa | 11-23T12:26 Bollinger bounce 5m | S4 |
| 11-25T19:10:03 | slow grind | buy | slow grind already has 1 trade(s) open (at most 1) | 11-25T18:02 slow grind, 11-25T18:45 slow grind | S4 |
| 11-25T19:27:11 | EMA pullback | buy | EMA pullback already has 1 trade(s) open (at most 1) | 11-25T19:10 EMA pullback | S4 |
| 11-25T19:29:23 | slow grind | buy | slow grind already has 1 trade(s) open (at most 1) | 11-25T18:02 slow grind, 11-25T18:45 slow grind | S4 |
| 11-25T20:18:20 | EMA pullback | buy | EMA pullback already has 1 trade(s) open (at most 1) | 11-25T19:10 EMA pullback | S4 |
| 11-27T16:05:02 | slow grind | sell | slow grind already has 1 trade(s) open (at most 1) | 11-27T15:47 slow grind | S6 |

7 idea(s). Any of them would still need every later rule to pass at its own time.


Run time 0:02:14.062182.

