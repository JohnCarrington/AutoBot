## STP authorisation OFF

- 695cfed vs Phase 3 with STRUCTURAL_COHERENCE off: identical decisions / orders / trades = {'decisions': True, 'orders': True, 'trades': True} (1403 / 315 / 109 lines)
- every one of 164 orders has its layers in order (gate, entry filters, SCA, order sender); exceptions: []
- Watch & Wait refusals: 10, all S4: True; by strategy {'session sweep': 1, 'slow grind': 6, 'breakout': 2, 'range trade': 1}
- order sender: 50 'sending' rows, 50 opened; a refusal never reaches it (sending rows = ideas that passed the SCA and the safety rules: True)
- rule 11: 15 signal keys sent, all distinct: True
- with the SCA's own lines removed, the ON journal equals the OFF journal up to line 680 of 1403; first difference at 2026-11-25T12:25:00Z; first structure refusal at 2026-11-25T12:25:00Z
  - OFF line: {"time_utc": "2026-11-25T12:25:00Z", "kind": "order", "paper": true, "strategy": "session sweep", "direction": "buy", "result": "opened", "reference": "REF37", "reasons": [], "level": "13077.8"}
  - ON line:  {"time_utc": "2026-11-25T12:25:00Z", "kind": "order", "paper": true, "strategy": "session sweep", "direction": "buy", "result": "structure: watch and wait", "reference": "", "reasons": ["STP-GBPUSD-20261125-1200-29 S4(a)

## STP authorisation ON

- 695cfed vs Phase 3 with STRUCTURAL_COHERENCE off: identical decisions / orders / trades = {'decisions': True, 'orders': True, 'trades': True} (2325 / 352 / 82 lines)
- every one of 483 orders has its layers in order (gate, entry filters, SCA, order sender); exceptions: []
- Watch & Wait refusals: 10, all S4: True; by strategy {'session sweep': 1, 'slow grind': 6, 'breakout': 2, 'range trade': 1}
- order sender: 37 'sending' rows, 37 opened; a refusal never reaches it (sending rows = ideas that passed the SCA and the safety rules: True)
- rule 11: 21 signal keys sent, all distinct: True
- with the SCA's own lines removed, the ON journal equals the OFF journal up to line 989 of 2325; first difference at 2026-11-25T12:25:00Z; first structure refusal at 2026-11-25T12:25:00Z
  - OFF line: {"time_utc": "2026-11-25T12:25:00Z", "kind": "order", "paper": true, "strategy": "session sweep", "direction": "buy", "result": "opened", "reference": "REF21", "reasons": [], "level": "13077.8"}
  - ON line:  {"time_utc": "2026-11-25T12:25:00Z", "kind": "order", "paper": true, "strategy": "session sweep", "direction": "buy", "result": "structure: watch and wait", "reference": "", "reasons": ["STP-GBPUSD-20261125-1200-29 S4(a)

