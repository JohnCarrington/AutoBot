# Production preservation before the Saturday 5 Dec reboot (investigated 1 Dec 2026, 08:45 UTC, read-only)

Nothing was pushed, merged, reset or changed. The production checkout `/opt/autobot` was only read (`git log`,
`git status`, `git hash-object`, `git fetch` of remote refs).

## 1. Production branch state

| Item | Value |
|---|---|
| Checkout | `/opt/autobot`, branch `deploy-23nov`, upstream `origin/deploy-23nov` |
| Local HEAD (running code) | `695cfed5bca6414df8dd92adfe8cb4153514cd27` (Phase 2 review of fec364b, 27 Nov 18:52) |
| `origin/deploy-23nov` on GitHub | `fc4db27b881044f3ebb011c343c4e08a24f5bec5` (25 Nov 08:59) |
| Divergence (`git rev-list --left-right --count`) | **0 behind, 21 ahead.** GitHub holds nothing that local lacks; a push would be a fast-forward (no rewrite). |
| Size of difference | 159 files, +31,395 / −203 lines |
| Tracked modifications | **None.** `git diff` and `git diff --cached` are empty. |
| Stashes | None |
| `.git` size | 61 MB; `data/` 4.5 GB; 99 GB free on `/` |

## 2. The 21 local commits, and where GitHub already has them

**Every one of the 21 commits already exists on GitHub on at least one other branch.** Only the `deploy-23nov` branch
name on GitHub is stale. `695cfed` is an ancestor of `origin/stp-lifecycle-integrity` (now `6f71004`), so that one remote
branch alone contains the whole production history.

| # | Commit | Date (UTC) | Subject (short) | Already on GitHub in |
|---|---|---|---|---|
| 1 | 695cfed | 27 Nov 18:52 | Phase 2 review of fec364b: IG's own candle or refuse | stp-lifecycle-integrity, structural-coherence |
| 2 | fec364b | 27 Nov 17:58 | Phase 2 review R3.1 | stp-lifecycle-integrity, structural-coherence |
| 3 | b84d6d6 | 27 Nov 17:27 | Phase 2 review R1–R4 | stp-lifecycle-integrity, structural-coherence |
| 4 | 087b8c3 | 27 Nov 16:31 | Phase 2 implementation report and evidence | stp-lifecycle-integrity, structural-coherence |
| 5 | b49337e | 27 Nov 16:16 | Phase 2 WP3, market data integrity | stp-lifecycle-integrity, structural-coherence |
| 6 | 37aca0e | 27 Nov 16:02 | Phase 2 WP2, lifecycle accuracy | stp-lifecycle-integrity, structural-coherence |
| 7 | f4a7a13 | 27 Nov 15:36 | Phase 2 WP1, structural identity | stp-lifecycle-integrity, structural-coherence |
| 8 | fadf228 | 27 Nov 11:02 | Execution integrity, pre-deployment verification | exec-integrity, research/stp-lifecycle-integrity-20261127, … |
| 9 | b456873 | 27 Nov 10:45 | Execution integrity: owner approves order settings | exec-integrity, … |
| 10 | bd21821 | 27 Nov 10:06 | Execution integrity review R1–R4 | exec-integrity, … |
| 11 | 3e1dc1d | 27 Nov 09:49 | Execution integrity report | exec-integrity, … |
| 12 | 5902147 | 27 Nov 09:35 | Execution integrity: uncertain orders settled from IG | exec-integrity, … |
| 13 | fc127e1 | 25 Nov 14:13 | STP tab: chart follows the live market | exec-integrity, … |
| 14 | b2d4123 | 25 Nov 12:32 | Merge stp-integration/wp8-review into ema-pullback-no-hourly-gap-min | deploy-25nov-ema-stp-stage-b, exec-integrity, … |
| 15 | f9c426c | 25 Nov 11:33 | EMA pullback: hourly check without gap minimums (switch) | ema-pullback-no-hourly-gap-min, … |
| 16 | e861357 | 25 Nov 11:28 | Stage B procedure | deploy-25nov-ema-stp-stage-b, … |
| 17 | 2532e4f | 25 Nov 11:13 | STP Stage B preparation | deploy-25nov-ema-stp-stage-b, … |
| 18 | 6aff769 | 25 Nov 11:07 | Analyser trend holds / EMA entry past touch candle (switches) | analyser-trend-holds-entry-candle, … |
| 19 | 3256b21 | 25 Nov 10:08 | Merge ema-pullback-trend-rules into deploy-23nov | deploy-23nov-ema-trend-rules, … |
| 20 | fa2d9ea | 25 Nov 09:55 | Dashboard: strategies-allowed list | analyser-trend-holds-entry-candle, … |
| 21 | ba4f554 | 25 Nov 09:30 | EMA pullback trend rules: four switches | deploy-23nov-ema-trend-rules, … |

**Risk to the commits from the reboot itself:** none. Git objects are on disk and survive a reboot. The real exposures are
(a) loss of the droplet's disk and (b) confusion over which remote branch represents production, since
`origin/deploy-23nov` points at 25 Nov code that is not what is running.

## 3. Untracked files in production: six have no other copy anywhere

`git status` shows 7 untracked paths. Each file's blob hash was checked against all git history (`git log --all
--find-object`), and the file names were searched under `/home/autobot`:

| Path | Size | Modified | In git history? | Other copy? |
|---|---|---|---|---|
| `docs/research/hourly_range_plan_20261113.md` | 27 KB | 13 Nov 17:05 | **No** | **None** |
| `docs/research/hourly_range_plan_20261113_edge_test.csv` | 374 KB | 13 Nov 17:03 | **No** | **None** |
| `docs/research/hourly_range_replay_20261113.md` | 79 KB | 13 Nov 18:03 | **No** | **None** |
| `research/tick_replay.py` | 24 KB | 11 Nov 21:34 | **No** | **None** |
| `research/ticks.py` | 10 KB | 11 Nov 20:50 | **No** | **None** |
| `tests/technical/test_tick_replay.py` | 15 KB | 11 Nov 21:51 | **No** | **None** |
| `research/2026-11-20_losing_trades/` (23 files) | ~0.5 MB | 20 Nov | Yes, every file byte-identical in `d579bbe` (pushed branch `research/losing-trades-20261120-cc`) | GitHub |

The six 11–13 Nov research files are the only unprotected production content. They survive a reboot, but not a disk
loss. Note: `tests/technical/test_tick_replay.py` is untracked in production, so it is not part of any reviewed suite.

## 4. Other development state found (from the 1 Dec inventory; re-check on Saturday)

- **Worktrees with uncommitted changes:** `stp-impl` (25), `autobot-sg-trend-day` (64, mostly generated),
  `autobot-losing-trades` (5), `autobot-stp-technical` (1).
- **Lost at reboot (`/tmp` is cleared):**
  - `/tmp/autobot-stp-replay` (detached `aee7756`);
  - `/tmp/claude-1000/...` scratchpads, including a detached `fadf228` worktree with 3 changes.
- **Ended by reboot:** tmux sessions `phase2-maintenance` and `phase3-research`.

## 5. Preservation proposal (each step needs the owner's approval; none modifies the production branch)

Recommended, in order of increasing reach:

**P-1. Local bundle and file copy. No GitHub change; Claude can run it, no sudo.**
```bash
D=~/backups/pre-reboot-$(date -u +%Y%m%d); mkdir -p "$D"
git -C /opt/autobot bundle create "$D/autobot-all-refs.bundle" --all           # every branch, every worktree HEAD
git -C /opt/autobot bundle verify "$D/autobot-all-refs.bundle"
tar -C /opt/autobot -czf "$D/prod-untracked.tgz" $(git -C /opt/autobot ls-files --others --exclude-standard)
for w in $(git -C /opt/autobot worktree list --porcelain | awk '/^worktree/{print $2}'); do
  n=$(echo "$w" | tr / _); git -C "$w" diff HEAD > "$D/wt$n.diff"
  git -C "$w" ls-files --others --exclude-standard -z | grep -zv '^.venv' | tar -C "$w" --null -czf "$D/wt$n-untracked.tgz" -T -
done
cp -a /tmp/autobot-stp-replay "$D/" 2>/dev/null
( cd "$D" && find . -type f -exec sha256sum {} + > SHA256SUMS )
```
This protects everything against the reboot. It does not protect against disk loss, because it stays on the same disk.

**P-2. Preservation tag on GitHub. Recommended; does not touch any branch.**
```bash
git -C /opt/autobot tag -a prod-695cfed-20261201 695cfed -m "Production code running on IG DEMO since 28 Nov 14:28 UTC (deploy-23nov)"
git -C /opt/autobot push origin prod-695cfed-20261201
```
This records exactly what production runs, under a name that cannot be confused with a development branch. No commits
are sent that GitHub lacks; the tag only names `695cfed`, which GitHub already has.

**P-3. Off-host copy of the six unique untracked files.** Two options for the owner:
- **(a)** Commit them on a new branch in a **separate worktree** (not in `/opt/autobot`, whose index is shared) and push
  it. Example: `research/prod-untracked-20261113` from `695cfed`, adding only those six files. Production's working tree
  and branch are untouched; the files simply also live on GitHub.
- **(b)** Download `prod-untracked.tgz` from P-1 to the owner's own machine.

**P-4. Bring `origin/deploy-23nov` up to date (optional, owner decision).**
```bash
git -C /opt/autobot push origin deploy-23nov      # fast-forward fc4db27 → 695cfed; no force needed
```
This is safe in git terms: it is a fast-forward, nothing is rewritten, and every commit is already on GitHub. It changes
what the remote branch name means, though, so it is listed separately from P-2. P-2 achieves the preservation goal without
it.

**Not recommended:** `git push --force`, rebasing or resetting `deploy-23nov`, committing the untracked files inside
`/opt/autobot`, or cleaning (`git clean`) the production tree.

**Saturday verification (after P-1/P-2, before the reboot):**
- `git bundle verify` passes.
- `git ls-remote origin refs/tags/prod-695cfed-20261201` returns `695cfed…`, if P-2 is approved.
- `sha256sum -c SHA256SUMS` passes in the backup folder.
- `git -C /opt/autobot status --porcelain` and `rev-parse HEAD` are identical before and after.

**Owner decisions:** see PP-1 to PP-4 in the decision register.
