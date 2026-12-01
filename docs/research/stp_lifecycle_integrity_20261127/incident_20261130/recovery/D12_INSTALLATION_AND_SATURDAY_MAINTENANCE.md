# D-12 installation evidence and Saturday maintenance procedure (1 Dec 2026)

## Installation (by the owner, 1 Dec 2026, 07:21:11 UTC)

**Installed file:**

| File | Mode | Owner | Installed |
|---|---|---|---|
| `/etc/needrestart/conf.d/50-autobot.conf` | `-rw-r--r--` | root:root | 2026-12-01 07:21:11 UTC |

- sha256 `a283f6c976fd0bbf050e95dddc9e7b1ae24902c77802ba0a39eb4590d35c2f3f`.
- This is byte-identical to the reviewed proposal `recovery/50-autobot.conf` (`diff` reports no difference).

**Owner's check:** `sudo needrestart -r l -v` loads the file without parse errors, and neither AutoBot service is listed
for restart.

**Post-installation verification (07:23 UTC, unprivileged, read-only):**

1. **Configuration loads with the overrides.** Evaluating `/etc/needrestart/needrestart.conf`, which evals `conf.d/*.conf`,
   gives:
   ```
   (?^:^autobot-dashboard\.service$) => 0
   (?^:^autobot-prices\.service$) => 0
   ```
   An earlier test of the same file through needrestart's own `override_rc` loop gave: `autobot-prices` 0 (deferred),
   `autobot-dashboard` 0 (deferred), `nginx` 1 (still restarted).
2. **Nothing pending for AutoBot.** `needrestart -b -r l` lists only `dbus-daemon=64287` and `tmux: server=64285`; no
   `NEEDRESTART-SVC: autobot-*`.
3. **Services not restarted by the installation:**
   - `autobot-prices.service`: PID 1506924, started 2026-12-01 06:44:54 UTC, NRestarts 0, active.
   - `autobot-dashboard.service`: PID 1506864, started 2026-12-01 06:44:53 UTC, NRestarts 0, active.
   - The last SIGTERM in `logs/prices.log` is 06:44:53, the D-12 incident itself.
4. **Trading:**
   - `status.json`: `trading_on: true`, `paused: false`, `open_trades: []`, live price at 07:22:59.
   - No pause file in `data/control/`.
   - `STP_AUTHORISES_ENTRIES=off`.
   - Commit 695cfed, `.env` c414e0ff…, settings e4f9106f…, all unchanged.
5. **Units covered:** exactly `autobot-prices.service` and `autobot-dashboard.service`, the only `autobot*` units.

## Baseline for Wednesday's automatic update (`apt-daily-upgrade.timer`, next Wed 2 Dec 2026 06:46:21 UTC)

| Unit | MainPID | ExecMainStartTimestamp |
|---|---|---|
| autobot-prices.service | **1506924** | Tue 2026-12-01 06:44:54 UTC |
| autobot-dashboard.service | **1506864** | Tue 2026-12-01 06:44:53 UTC |

**After the run, check:**
- `systemctl show autobot-prices autobot-dashboard -p MainPID -p ExecMainStartTimestamp` gives the same values.
- There is no "Received SIGTERM" in `logs/prices.log` after 06:44:53 on 1 Dec.
- There is no new 5m gap in `data/candles/GBPUSD/gaps.csv`.
- `/var/log/apt/history.log` shows Wednesday's unattended upgrades, if any.
- `sudo grep -A5 deferred /var/log/unattended-upgrades/unattended-upgrades-dpkg.log` lists `autobot-*` if an upgraded
  library was mapped by them.
- `needrestart -b -r l` shows any AutoBot restart now pending for Saturday.

**Pass condition:** both PIDs are unchanged and there is no gap, whether or not any upgrades were installed. If no
library used by the services was upgraded, the test is passed but not exercised. In that case repeat the check after the
next run with library upgrades.

## Pending for Saturday 5 Dec 2026 maintenance

- **Kernel:** running `6.8.0-149-generic`; installed `6.8.0-151-generic` (`/boot/vmlinuz-6.8.0-151-generic`, upgraded by
  unattended-upgrades on 26 Nov).
- **`/var/run/reboot-required`:** "System restart required". `reboot-required.pkgs` lists `libc6`,
  `linux-image-6.8.0-151-generic` and `linux-base`.
- **Outdated libraries** (per the owner's `needrestart -r l -v` and the list above): several system services, `dbus-daemon`
  and the `tmux` server. A reboot clears all of these.

## Saturday maintenance procedure, including a controlled reboot

**Window:** Saturday, between Friday's close and Sunday's open (IG DEMO prices on 29 Nov resumed at about 21:00 UTC; the
exact hours are in `market_hours`).
- Complete by Saturday evening, leaving Sunday free for a fallback.
- Never later than Sun 19:00 UTC.

**Who:** the owner runs every sudo step. Claude may run the read-only checks and the preservation commands that need no
sudo.

### 1. Pre-checks (market closed)
1. Confirm the market is closed: the last 5m candle is Friday's close and no ticks are arriving.
2. Confirm no open positions or working orders:
   - `data/trade_manager/GBPUSD/open_trades.json` is `{}`;
   - the last `data/orders/GBPUSD/orders.jsonl` records are settled;
   - the IG DEMO platform shows no positions.
3. Confirm no other session is mid-task. Check `tmux ls` and any running Claude or terminal sessions. Ask before
   stopping them.
4. Record the baseline:
   - `uname -r`;
   - `systemctl show autobot-prices autobot-dashboard -p MainPID -p ExecMainStartTimestamp`;
   - `git -C /opt/autobot rev-parse HEAD`;
   - `sha256sum /opt/autobot/.env /opt/autobot/config/settings.toml /etc/needrestart/conf.d/50-autobot.conf`;
   - `needrestart -b -r l`;
   - `cat /var/run/reboot-required.pkgs`.

### 2. Preserve development work
`/tmp` is cleared at every boot (`/usr/lib/tmpfiles.d/tmp.conf`: `D /tmp`). Running tmux and Claude sessions end.

**State found on 1 Dec** (re-check on Saturday):

| Location | State | Action before reboot |
|---|---|---|
| `/opt/autobot` (production, branch `deploy-23nov`) | 21 commits ahead of `origin/deploy-23nov`, up to 695cfed; 7 untracked research files | **Owner decision:** push `deploy-23nov`, or make a bundle (`git bundle create ~/backups/deploy-23nov-<date>.bundle deploy-23nov`). The files are on disk and survive a reboot; a bundle protects against disk loss. |
| `~/worktrees/stp-impl` (`stp-integration/dev`) | 25 uncommitted changes, no upstream | Commit to a WIP branch or bundle; owner to decide. |
| `~/worktrees/autobot-sg-trend-day` | 64 uncommitted (mostly generated) | Same. |
| `~/worktrees/autobot-losing-trades` | 5 uncommitted, no upstream | Same. |
| `~/worktrees/autobot-stp-technical` | 1 uncommitted | Same. |
| `/tmp/autobot-stp-replay` (detached worktree, 14 MB) | **Lost at reboot** | Re-creatable from its commit. Copy to `~/backups/` if needed, then `git worktree prune` after the reboot. |
| `/tmp/claude-1000/...` (session scratchpads, including a detached fadf228 worktree with 3 changes) | **Lost at reboot** | Copy anything wanted to `~/backups/`. |
| tmux sessions `phase2-maintenance`, `phase3-research` | Ended by reboot | Ask those sessions to finish and commit first. |
| Several branches without an upstream (`trail-fix`, `stp-targeted-corrections`, `stp-improvements` and others) | Committed locally, survive a reboot | Optional: push or bundle. |

**Preservation commands** (no sudo). Re-run the inventory on Saturday:
```bash
cd /opt/autobot
for w in $(git worktree list --porcelain | awk '/^worktree/{print $2}'); do
  echo "$w $(git -C $w rev-parse --abbrev-ref HEAD) dirty=$(git -C $w status --porcelain | grep -vc '^?? .venv')"
done
mkdir -p ~/backups/pre-reboot-$(date -u +%Y%m%d)
git bundle create ~/backups/pre-reboot-$(date -u +%Y%m%d)/all-branches.bundle --all
cp -a /opt/autobot/data ~/backups/pre-reboot-$(date -u +%Y%m%d)/data    # candle store, state, orders
```
After the copy, verify with a `find … | sha256sum` listing.

### 3. Controlled reboot (owner, sudo)
1. `sudo systemctl stop autobot-prices autobot-dashboard`. This is a clean stop: the price service logs out of IG.
2. `sudo reboot`.

### 4. Post-reboot operational validation
1. **Host:**
   - `uname -r` gives `6.8.0-151-generic`;
   - `/var/run/reboot-required` is absent;
   - `needrestart -b -r l` lists no outdated processes;
   - `systemctl --failed` is empty;
   - `tailscaled` and `nginx` are active.
2. **Services:**
   - both `autobot-*` units are active, enabled and started at boot, with NRestarts 0;
   - `logs/prices.log` shows a store check with "0 problem(s); 0 new gap(s)", an IG login and "Price stream connected";
   - the dashboard answers 200 on `http://100.66.71.2:3000/` and the login works from the phone over Tailscale.
3. **Integrity:**
   - `git rev-parse HEAD` is unchanged;
   - the `.env`, settings and `50-autobot.conf` hashes are unchanged;
   - `STP_AUTHORISES_ENTRIES` is unchanged;
   - the pause switch is in the state left on Friday;
   - `gaps.csv` has no new rows;
   - the analyser start-up replay ran.
4. **Worktrees:** `git worktree prune` removes the `/tmp` entries. Every other worktree is still listed with the state
   recorded in step 2.
5. **Sunday open (about 21:00 UTC):**
   - ticks within the first minutes;
   - continuous 5m candles from the open;
   - spreads normalising after the open;
   - the 06:00 Monday ready check.
   This doubles as the interim D-1 measure, "restart before each Sunday open".

### 5. Rollback
- **If the new kernel fails to boot or misbehaves:** select `6.8.0-149-generic` from the GRUB "Advanced options" menu
  through the droplet's recovery console. Then pin it with `sudo grub-set-default` or `GRUB_DEFAULT` and investigate.
- **If a service fails after the reboot:** read its logs. Do not change code. Run `sudo systemctl restart <unit>` only
  after the cause is understood. If needed, set the pause switch before the Sunday open.
