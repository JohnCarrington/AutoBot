"""Review R5 (opt-in, STP_FULL_REPLAY=1; about 35 minutes): the REAL engine and the REAL ten strategies over 22-27 Nov
on the final recovered candles (tests/structure/engine_replay.py), no constructed idea.
  * STRUCTURAL_COHERENCE off restores today's admission exactly: the decisions, paper orders and trades are identical
    to those the untouched deployed 695cfed engine writes on the same days (its digests, recorded with
    docs/research/phase3_structural_coherence_20261127/implementation/review_20261128/r5_engine_replay.py);
  * on, the check sits in every admission path in its place and bypasses nothing: no structure line after an STP gate
    or entry-filter refusal; exactly one structure decision before every order the gate and the filters let through;
    every gated admission STP-authorised first; no Watch & Wait refusal reaches the order sender; every sent order
    went through the safety rules (the order sender's own journal); rule 11's keys stay distinct;
  * with the check's own lines removed, the journal with it on equals the journal with it off up to its first refusal."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("STP_FULL_REPLAY") != "1", reason="opt-in: STP_FULL_REPLAY=1")
DIGESTS = json.loads((Path(__file__).resolve().parents[1] / "structure" / "fixtures" /
                      "engine_replay_695cfed_digests.json").read_text())
GATED = ("Bollinger bounce", "Bollinger bounce 5m", "level reversal")


@pytest.fixture(scope="module")
def stp(tmp_path_factory):
    from tests.structure import recovered_replay as RR
    r = RR.run(tmp_path_factory.mktemp("stp"))
    return RR.fixture_dir(), r["snapshots"]


@pytest.fixture(scope="module", params=["gateoff", "gateon"])
def runs(request, stp, tmp_path_factory):
    from tests.structure import engine_replay as E
    fix, snaps = stp
    gate = request.param == "gateon"
    off = E.run(fix, snaps, tmp_path_factory.mktemp("off"), False, gate)["records"]
    on = E.run(fix, snaps, tmp_path_factory.mktemp("on"), True, gate)["records"]
    return request.param, off, on


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def test_switch_off_is_identical_to_the_deployed_695cfed_engine(runs):
    gate, off, _ = runs
    for k in ("decisions", "orders", "trades"):
        assert digest(off[k]) == DIGESTS[f"base_{gate}"][k], k
    assert not any(str(r.get("kind", "")).startswith("structure ") for r in off["decisions"])


def test_switch_on_the_check_is_in_every_admission_path_in_its_place(runs):
    gate, _, on = runs
    d = on["decisions"]
    orders = 0
    for i, r in enumerate(d):
        if r["kind"] != "order":
            continue
        orders += 1
        layers, j = [], i - 1
        while j >= 0 and d[j]["kind"] not in ("order", "idea") and d[j].get("strategy") == r.get("strategy"):
            layers.insert(0, d[j]["kind"])
            j -= 1
        sca = [k for k in layers if k.startswith("structure ")]
        if r["result"] in ("STP refused", "entry filter refused"):
            assert sca == [], (r, layers)
        elif r["result"] == "structure: watch and wait":
            assert sca == ["structure refused"], (r, layers)
        else:
            assert sca in (["structure assessed"], ["structure unknown"]), (r, layers)
            if gate == "gateon" and r["strategy"] in GATED:
                assert layers[0] == "STP authorised", (r, layers)
    assert orders > 100
    refused = [r for r in d if r["kind"] == "structure refused"]
    assert refused and all(r["state"] == "S4" for r in refused)
    sends = [r for r in on["orders"] if r.get("event") == "sending"]
    opened = [r for r in d if r["kind"] == "order" and r["result"] == "opened"]
    assert len(sends) == len(opened)
    sigs = [r["signal"] for r in sends if r.get("signal")]
    assert len(sigs) == len(set(sigs))


def test_switch_on_the_journal_equals_switch_off_until_the_first_structure_refusal(runs):
    _, off, on = runs

    def strip(rows):
        return [r for r in rows if not str(r.get("kind", "")).startswith("structure ")]
    so, sf = strip(on["decisions"]), off["decisions"]
    k = next(i for i, (a, b) in enumerate(zip(so, sf)) if a != b)
    first = next(r["time_utc"] for r in on["decisions"] if r["kind"] == "structure refused")
    assert sf[k]["time_utc"] == first and so[k]["result"] == "structure: watch and wait"
