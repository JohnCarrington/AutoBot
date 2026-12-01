# Operational resilience decision register: D-1 to D-12 (1 Dec 2026)

> **Revision 2 (1 Dec 2026), after the initial independent architectural review (OR-1 to OR-5):** the solutions for D-1
> to D-11 are superseded by `rev2/OPERATIONAL_RESILIENCE_DECISION_REGISTER_REV2.md` and
> `rev2/OPERATIONAL_RESILIENCE_ARCHITECTURE_REV2.md`. This file remains authoritative for D-12 (installed).

This register consolidates the findings of the IG DEMO stream incident (29–30 Nov 2026), the midnight rollover (1 Dec)
and the 06:44 automatic restart (1 Dec).

**Status:**
- D-12 was installed by the owner on 1 Dec at 07:21 UTC; see `D12_INSTALLATION_AND_SATURDAY_MAINTENANCE.md`.
- Nothing else here is implemented. Each item needs the owner's decision.
- No item changes a trading strategy, an entry confirmation, a stop loss, a take profit or trade management.
- Items marked **Phase 2 review** touch the STP lifecycle and go to the Phase 2 reviewer, not Phase 3.
- Detailed observations are in `OPERATIONAL_RESILIENCE_PROPOSALS.md`.

## Summary

| ID | Finding | Area | Priority | Depends on | Route | Decision |
|---|---|---|---|---|---|---|
| D-12 | OS updates restart both services in market hours | host config | **1, now** | none | owner sudo | **installed 1 Dec 07:21 UTC** (sha256 a283f6c9…); Wed 2 Dec run to confirm |
| D-1 | Silent stream not detected or recovered | price service | 1 | D-3 (shares the tick-age measure) | code | pending |
| D-3 | Dashboard and ready check show "connected" without prices | price service, dashboard | 1 | none | code | pending |
| D-11 | Restart across a 5m boundary loses the candle | price service | 2 | D-12 lowers how often it happens | code | pending |
| D-4 | Analyser and strategies resume straight after a long gap | analyser, entry gating | 2 | D-1/D-3 (gap signal) | code; entry *gating* only, strategy logic unchanged | pending |
| D-5 | Pivots from an incomplete daily | levels | 2 | owner choice (a) or (b) | code | pending |
| D-10 | Midnight consumers run before an incomplete daily exists | builder, levels, STP | 2 | D-5 | code, **Phase 2 review** for (b)/(c) | pending |
| D-6 | STP terminal decisions on incomplete candles (R1, R3) | STP lifecycle | 2 | D-8 | **Phase 2 review** | pending |
| D-2 | Stream not renewed after a REST re-login | IG client | 3 | D-1 (same reconnect path) | code | pending |
| D-8 | `build_due` skips bigger candles missing inside the store | builder | 3 | none | code | pending |
| D-9 | No supported "replace with IG's candle" operation | history_fill | 3 | D-8 | code | pending |
| D-7 | Test suite writes production logs | tests | 3 | none | tests only | pending |

**Proposed build order:** D-12 (configuration only), then D-3 → D-1 → D-2, then D-11, D-8 → D-9, then D-5 → D-10, then
D-4, then D-6 via the Phase 2 review, with D-7 at any time.

---

## D-1 Silent stream: detection and controlled recovery

**Finding:** from Sun 21:00 to Mon 11:58 the stream stayed connected with keep-alives but carried no prices. Only one
"NO PRICES" warning was raised.

**Dependencies:**
- `market_hours` calendar.
- The tick-age measure (shared with D-3).
- The one-IG-session rule.

**Solution:**
- **Threshold:** a stale-price limit during market hours. Suggested: 5 minutes in the main sessions, 15 minutes in quiet
  hours, and none in the first 30 minutes after the Sunday open.
- **Recovery steps:**
  1. Re-subscribe on the same session.
  2. If that fails, start a new Lightstreamer session on the existing REST login, at most once every 10 minutes with
     capped backoff.
- **Alerts:** at every step, repeated every 30 minutes while the silence lasts.

**Implementation risks:**
- A reconnect loop against an IG outage. Mitigated by the backoff and the cap.
- A second login breaking the one-session rule.
- False positives in genuinely quiet markets.
- Changes to the stream thread can affect candle building.

**Technical acceptance tests:**
- A fake-stream replay of the 29–30 Nov timeline:
  - re-subscribe at the threshold;
  - a reconnect after it;
  - no second REST login;
  - alerts repeated every 30 minutes.
- No action in the closed market or in the first 30 minutes after the open.
- The existing stream tests are unchanged.

**Functional acceptance:**
- On DEMO, an induced unsubscribe produces an alert within the threshold and automatic recovery.
- Candles are continuous apart from the silent minutes.

## D-2 Renew the stream after a REST re-login

**Finding:** the `client-token-invalid` re-logins at 22:00:02 and 12:00:03 left the stream on its old session.

**Dependencies:** D-1's reconnect path.

**Solution:**
- After a REST re-login, re-establish the stream at the next candle boundary with the new tokens.
- At minimum, check that a tick arrives within N seconds of the re-login.

**Implementation risks:**
- Reconnecting at a boundary could drop the candle in progress. Mitigated by doing it just after the boundary (see
  D-11).

**Technical acceptance tests:**
- A simulated `client-token-invalid` leads to one re-login and one stream renewal, with no candle lost across the
  boundary.

**Functional acceptance:** a forced token expiry on DEMO is recovered with no gap in `gaps.csv`.

## D-3 Accurate price-feed health on the dashboard and in the ready checks

**Finding:**
- The 06:00 ready check said "stream connected: OK" after 7 hours without prices.
- The 1 Dec ready check said READY while pivots came from an incomplete daily.

**Dependencies:** none. It feeds D-1 and D-4.

**Solution:**
- Add to `status.json`: last-tick age, the last 5m candle, and ticks in the last 5 and 60 minutes.
- **Dashboard:** a GREEN/AMBER/RED feed indicator, by market hours.
- **Ready check:** "prices arriving (last tick N s ago)" in place of "stream connected", plus "pivots from N of M parts"
  and "service restart pending (needrestart)" (with D-12).

**Implementation risks:**
- Extra `status.json` writes. These are small.
- Dashboard layout regressions on mobile.

**Technical acceptance tests:**
- Unit tests for the fields.
- The ready check with a stale feed reads RED; with an incomplete daily it reads AMBER.

**Functional acceptance:** the owner sees feed age and colour on the phone dashboard.

## D-4 Analyser and strategies after a significant candle gap

**Finding:**
- At 12:00 and 12:25 on 30 Nov the analyser classified "trend" across a 13-hour gap, and two slow grind trades followed.
- Neither state existed on the recovered candles.

**Dependencies:** a reliable gap signal (`gaps.csv`, already there; D-1/D-3 for live detection).

**Solution:**
- After a recorded market-hours 5m gap longer than 30 minutes, the analyser shows "warming up" until 21 post-gap
  candles exist, or 2 hours have passed.
- During warm-up, new entries are refused with a reason, like the pause. Open trades keep their normal management.
- A successful recovery ends warm-up.
- A start-up replay difference raises an alert.

**Implementation risks:**
- This changes *when* entries are permitted, not *how* any strategy decides. It is gating only, but it must be reviewed
  so that no strategy logic changes.
- If misconfigured, it could suppress entries for too long.

**Technical acceptance tests:**
- A replay of 30 Nov 11:55–14:00 on the as-recorded store: warm-up until about 13:40, with the 12:15 and 12:59 entries
  refused for "warming up".
- On the recovered store: no warm-up.
- Open-trade management is unchanged, compared trade by trade.

**Functional acceptance:** after an induced 35-minute gap on DEMO, the dashboard shows warming up and entries resume
automatically.

## D-5 Daily pivots from an incomplete daily candle

**Finding:**
- Monday's pivots came from a Sunday daily of 3 of 36 parts.
- Tuesday's come from 274 of 288 parts, and the missing parts could hold the true high or low.

**Dependencies:** owner choice.
- **(a)** Refuse pivots below a completeness threshold (suggested 80%).
- **(b)** Use Friday's daily (or Friday plus Sunday) for Monday.

**Solution:**
- As chosen.
- The ready check flags incomplete-source pivots (D-3).

**Implementation risks:**
- (a) removes levels that the strategies and STP use. They refuse rather than use bad levels, which can reduce
  entries.
- (b) changes which levels exist on Mondays. The functional effect needs the owner's acceptance.

**Technical acceptance tests:**
- A daily of 3/36 gives no pivots and a warning under (a), or Friday-based pivots under (b).
- A daily of 274/288 is accepted (above 80%) with its warning.
- Complete days are unchanged.

**Functional acceptance:** the Monday 7 Dec levels match the chosen rule.

## D-6 STP lifecycle decisions on incomplete higher-timeframe candles (R1, R3)

**Finding:**
- 2200-65 was invalidated by a 4h close from 3 of 36 parts, which was not a break on the recovered data.
- Lineage counting skips hours with no stored candle.

**Dependencies:**
- D-8, so that recovered hours exist.
- The Phase 2 PD-5 reconciliation.

**Solution:**
- **(a)** Terminal decisions need a complete candle; otherwise the opportunity becomes "pending evidence"
  (fail-closed).
- **(b)** After recovery, re-check INVALIDATED endings that were based on incomplete candles. Record a correction event;
  the ending stands.
- **(c)** Hours with no candle at all are recorded as uncertain.

**Implementation risks:**
- Lifecycle state-machine changes.
- Duplicate or ending interactions.
- Migration of live records.

**Route:** **Phase 2 review.**

**Technical acceptance tests:**
- A replay of the 29–30 Nov as-recorded store:
  - 2200-65 is pending evidence rather than INVALIDATED;
  - after recovery, a correction event is recorded and nothing is reopened;
  - 0000-17 records the 13 empty hours as uncertain.

**Functional acceptance:** the reviewer accepts the replay evidence; STP authorisation stays off throughout.

## D-7 Test suite isolation from production logs

**Finding:** the tests write `/opt/autobot/logs/history.log` and load production folder paths. The suite ran (pre-commit
hook) while production was live.

**Dependencies:** none.

**Solution:**
- A session fixture redirects every folder setting to a temporary directory.
- An autouse guard fails any test that opens `/opt/autobot/data` or `/opt/autobot/logs`.

**Implementation risks:**
- Tests that relied on real paths will fail and need fixing (test-only changes).

**Technical acceptance tests:**
- A full suite run leaves the mtimes and sizes of `/opt/autobot/logs/*` and `/opt/autobot/data/**` unchanged.
- The guard catches a deliberate violation.

**Functional acceptance:** a commit-hook run during market hours leaves no trace in the production logs.

## D-8 `build_due` cannot build bigger candles missing inside the store

**Finding:** after the gap fill, the 1h Mon 00:00–10:00 and 4h 00:00/04:00 candles were skipped as "would overlap". They
were built by hand.

**Dependencies:** none.

**Solution:**
- The gap fill builds every missing bigger candle whose bucket now has 5m parts, keeping the never-replace rule.
- Or provide a `history_fill build-missing` command.

**Implementation risks:**
- Overlap with the old 22h-layout candles that the skip protects. These must be kept.

**Technical acceptance tests:**
- On a copy of the 30 Nov pre-recovery store plus the recovered 5m candles:
  - builds exactly the 13 candles the hand build made, identical OHLC;
  - leaves `archive_22h_layout` cases untouched.

**Functional acceptance:** the next gap fill needs no hand build.

## D-9 Supported "replace with IG's candle" operation

**Finding:** replacing the two approved Sunday candles needed a one-off script.

**Dependencies:** D-8; the one-session rule; the price service stopped.

**Solution:** a `history_fill replace --from --to` command that:
- fetches IG's candles;
- shows the differences;
- requires an explicit confirmation;
- archives the old candles to `archive_replaced/`;
- rebuilds and archives the aggregates.

**Implementation risks:**
- It is destructive if misused. Mitigated by confirmation, archives and a refusal while the service is running.

**Technical acceptance tests:**
- Re-running the 30 Nov replacement on a store copy reproduces `replace_two.py`'s result byte for byte.
- It refuses while the service is active.
- It refuses without confirmation.

**Functional acceptance:** the owner can perform a replacement from the documented procedure alone.

## D-10 Midnight sequencing: consumers run before an incomplete daily exists

**Finding (1 Dec):**
- Monday's daily (274/288) was built at 00:05 because of the late-part wait (`prices/builder.py:71`).
- The 00:00 level update had no pivots.
- STP's daily re-plan ran at 00:00:03 on that map. It retired Monday's levels correctly, but created 0000-73 without
  Tuesday's R1 13084.6, which lies inside its zone.
- 0000-73 is not revised afterwards.
- The same wait delayed the 06:00 hour to 07:05 after the 06:40 gap.

**Dependencies:** D-5 (what an incomplete daily may be used for).

**Solution:**
- **(a)** At the day boundary, build the previous daily at once from stored parts. A late part triggers the existing
  `rebuild_incomplete`.
- **(b)** Defer STP's daily re-plan while the previous daily is absent, rather than marking the day as re-planned.
- **(c)** When the pivots appear later that day, re-check the day's live opportunities against the new map, as an event
  only.

**Implementation risks:**
- (a) changes the candle store's timing for one candle a day. Building twice must not duplicate (archive_rebuilt
  handles it).
- (b) and (c) touch the STP lifecycle: **Phase 2 review**.

**Technical acceptance tests:**
- Replaying 30 Nov 23:50 → 1 Dec 01:05 on the stored candles:
  - (a) the daily and the pivots exist at 00:00;
  - (b)/(c) the 00:00 plan sees Tuesday's levels, or is re-checked at 00:05 with an event;
  - Monday's levels are still retired.
- Complete days are unchanged.

**Functional acceptance:** the morning after a gap day, the first STP plan's zones list the new daily pivots.

## D-11 A restart that spans a 5-minute boundary loses that candle

**Finding:**
- At 06:44:53 on 1 Dec, both services were restarted (see D-12).
- The stream subscribed at 06:45:16, after the 06:40 candle ended, so the candle was lost. It was recorded, alerted, and
  marked PD-5 on three STP opportunities.

**Dependencies:**
- The history budget and the one-session rule.
- D-12 removes the most common cause.

**Solution:**
- At start-up, if the newest stored 5m candle is older than the current candle, fetch the missing finished candles of
  the last hour from IG history on the service's own login. This is the existing gap-fill path, limited in scope.
- Interim (already documented): restart only in the first 3 minutes of a 5-minute candle.

**Implementation risks:**
- An extra IG history call at start-up. Small (≤12 points), but a blocked or failed call must not delay the stream.

**Technical acceptance tests:**
- A start-up simulation with the store ending 1 candle back: one history request is made, the candle is stored, the gap
  is not recorded (or is recorded and then closed), and the stream subscribes within the usual time.
- With IG history refusing: the stream still starts and the gap is recorded.

**Functional acceptance:** a DEMO restart at :x4:50 leaves no gap.

## D-12 Automatic OS-update restarts of both AutoBot services during market hours

**Finding (investigated 1 Dec):**
- **Host:** Ubuntu 24.04.5. `unattended-upgrades` 2.9.1 is enabled daily (`20auto-upgrades`), with the origins being
  release, security and ESM security (not -updates), and no package blacklist. There is no `Automatic-Reboot`, so it defaults to off.
- **Timer:** `apt-daily-upgrade.timer` runs at 06:00 + up to 60 minutes random delay, every day including weekdays. The
  next run is Wed 2 Dec 06:46:21 UTC.
- **needrestart 3.6-7ubuntu4.6:**
  - It is called after every dpkg run by `/etc/apt/apt.conf.d/99needrestart` (`apt-pinvoke -m u`).
  - With no `$nrconf{restart}` set, Ubuntu mode applies, which means `restart = 'a'` (automatic). See
    `/usr/sbin/needrestart` lines 262–273.
  - So any service still mapping an upgraded library is restarted. `conf.d` is empty; `override_rc` has only the
    packaged defaults, none of which matches `autobot-*`.
- **Evidence:**
  - 1 Dec: `libexpat1` was upgraded at 06:44:52, and both services got SIGTERM at 06:44:53.
  - 27 Nov: `libexpat1` was upgraded at 06:38:50, and the price service got SIGTERM at 06:38:51.
  - Unattended runs fall at 06:14–06:44 UTC, which is the Asian/London-open window. On 26–27 Nov and 1 Dec they ran 6–7
    times a day.
- **Not explained:** a SIGTERM on 28 Nov at 06:18:34 has no matching upgrade (no apt record that day). It may have been
  a manual stop.
- **Units:** the two units have no PartOf or BindsTo links, so they are not restarted through each other.
- **No restart pending now:** `needrestart -b -r l`, run as autobot, shows no pending AutoBot restart.

**Dependencies:** owner sudo. No code.

**Recommended mechanism (supported by needrestart): `override_rc` in a `conf.d` drop-in.**
- Security updates keep installing daily.
- needrestart keeps restarting other services (nginx, ssh and the rest) as now.
- The two AutoBot units are listed as "Service restarts being deferred" instead of restarted.
- The owner restarts them in the weekend window.

**Rejected alternatives:**
- Moving `apt-daily-upgrade` to the weekend: it delays every security fix by up to 6 days.
- `$nrconf{restart}='l'`: it stops automatic restarts for every service, and setting `restart` disables Ubuntu mode
  globally.
- Blacklisting library packages: it blocks the security fixes themselves.
- `RefuseManualStop=` in the units: it also blocks the owner's restarts and deployments.

**Exact proposed change (one new file; nothing else is edited):**

`/etc/needrestart/conf.d/50-autobot.conf`
```perl
# AutoBot (owner decision, December 2026): do not restart the AutoBot services automatically after
# package upgrades. Security updates still install daily; these two services are restarted by the
# owner in the weekend maintenance window (market closed). Pending restarts: needrestart -b -r l
$nrconf{override_rc}{qr(^autobot-prices\.service$)} = 0;
$nrconf{override_rc}{qr(^autobot-dashboard\.service$)} = 0;
```

**Install:**
```bash
sudo install -m 0644 -o root -g root /home/autobot/incidents/20261130_price_stream_stall/recovery/50-autobot.conf /etc/needrestart/conf.d/50-autobot.conf
```

**Pre-install check (done 1 Dec, unprivileged, nothing installed):**
- `perl -c 50-autobot.conf` reports syntax OK.
- Loading the installed `needrestart.conf` plus the drop-in and applying needrestart's own `override_rc` matching loop
  (lines 1092–1096) gives:
  - `autobot-prices.service` restart=0 (deferred);
  - `autobot-dashboard.service` restart=0 (deferred);
  - `nginx.service` restart=1 (unchanged).

**Verification:**
1. **Syntax and loading:**
   - Run `sudo needrestart -b -r l`. It must print `NEEDRESTART-VER: 3.6` and no `Error parsing`.
   - Run `sudo needrestart -r l -v 2>&1 | grep 50-autobot`. It must show `eval /etc/needrestart/conf.d/50-autobot.conf`.
2. **Override present:**
   ```bash
   sudo perl -e 'our %nrconf; do "/etc/needrestart/needrestart.conf"; print "$_\n" for grep /autobot/, keys %{$nrconf{override_rc}}'
   ```
   It must print both patterns.
3. **Next unattended run (Wed 2 Dec ≈06:46):**
   - Record `systemctl show -p MainPID autobot-prices autobot-dashboard` before and after. The PIDs must be unchanged.
   - `sudo grep -A5 "deferred" /var/log/unattended-upgrades/unattended-upgrades-dpkg.log` lists `autobot-*` if a library they
     use was upgraded.
   - `logs/prices.log` shows no SIGTERM.
4. **Weekend functional test** (market closed), if a restart is pending:
   - `needrestart -b -r l` (as autobot) shows `NEEDRESTART-SVC: autobot-…`.
   - `sudo needrestart -r a` lists them under "Service restarts being deferred", and the PIDs are unchanged.
   - Then the owner restarts them deliberately.
5. **Both services covered:** step 2 shows both patterns. The unit names are exactly `autobot-prices.service` and
   `autobot-dashboard.service` (`systemctl list-units 'autobot*'`).

**Weekend maintenance procedure** (Saturday, market closed Fri 22:00 → Sun 22:00 UK):
1. Run `needrestart -b -r l` as autobot. No sudo is needed for its own processes.
2. Check for `/var/run/reboot-required`.
3. If either service is listed, or before every Sunday open (interim measure D-1), the owner runs
   `sudo systemctl restart autobot-prices autobot-dashboard`.
4. Check the start-up log: store check with 0 new gaps, "Price stream connected", and the dashboard answering.
5. Reboot for a kernel update in the same window.
6. Urgent mid-week security fix for Python, OpenSSL or similar: the owner restarts at a quiet moment inside the first 3
   minutes of a 5-minute candle (D-11).

**Rollback:**
```bash
sudo rm /etc/needrestart/conf.d/50-autobot.conf
```
- needrestart reads its configuration on every run, so there is nothing to reload.
- Behaviour returns to automatic restarts.

**Implementation risks:**
- The services run on the old in-memory copy of an upgraded library until the weekend. Exposure is small: the price
  service makes only outbound connections to IG, and the dashboard data service listens on 127.0.0.1 behind nginx on the
  Tailscale address.
- nginx still restarts on nginx upgrades, causing a brief dashboard blip but no trading effect.
- A future needrestart package could change its `conf.d` handling. The file lives in `conf.d` precisely so that package
  upgrades leave it alone.

**Technical acceptance tests:** verification steps 1–2 and 5.

**Functional acceptance:** verification steps 3–4: no automatic AutoBot restart on a weekday morning with library
upgrades, and security updates still installed (`/var/log/apt/history.log`).
