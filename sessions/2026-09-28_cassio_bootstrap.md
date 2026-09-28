# 2026-09-28 · cassio_bootstrap

## Verified this session

- **pcjr-tools verified against pcjr-cassio-lab.** `grep_repo` (roots, ls, read, files, facts), `search_ref` (stats: 501 pages / 473 content / jsonl_covered=501), `bios_grep` (stats: 11511 lines), `jr` (build stage=1, pass).
- **Stage-1 bridge stub round-tripped.** Source emitted `0E1F5506075DCB`; `jr dis` matched; lint selection {entry, retf-count, epilogue, no-int21h, no-iret, no-speaker}; DATA block terminated by `-1`. No warnings. See facts `cassio_toolchain_verified`.
- **Migration landed from pcjr-ir-lab.** 101 facts headings / 1032 lines, 7 anchors, 22 sessions, 5 docs stubs. Four migration facts recorded (`cassio_migration`, `refs_copy_drift_accepted`, `inherited_gaps_carried`, `rule4_selfloc_conflict_inherited`).
- **Cassio tooling notes.** Server `_REPO_ROOT` is `__file__`-derived — lab swap requires kill + relaunch, no env override. `refs/` is a 1:1 copy, not a submodule.
- **Facts read but not modified.** `hardware_map`, `anchor_identities`, `memory_batch_spec`, plus anchors `BASLOAD.BAS`, `IRPING2.ASM`, `BRIDGEA.ASM`.

## Open questions

- **Rule 4 vs spec conflict.** `pcjr_cartridge_basic_asm` Rule 4 says `lea bp,[bp+128-6]`. `docs/jr_tool_spec.md` §3.3 (Contract-A, normative) says `[bp+N-7]`. BRIDGEA — Contract-A, hardware-pass 2026-09-04, marker=66 — emits `79h` = `R-7`. Repo wins: spec is correct, skill correction pending. See facts `rule4_selfloc_conflict_inherited`.
- **Three headings absent, inherited from ir-lab.** `nmi_chain_detail` (Rule 7), `ir_protocol_frozen` (Rule 8), `research_track_state` (Research Track). Recorded absent in ir-lab before migration; not caused by cherry-pick. See facts `inherited_gaps_carried`.
- **`hardware_map` truncation inherited.** Section ends mid-sentence at line 1341 (`CH0=00h, CH1=40h,`); CH2 latch command absent.
- **Cassette port semantics unverified against primary source.** PB3/PB4 relay polarity, A01/A02/A03/B01/B02/B03/B04 pin assignments, and the A02-wrap-at-connector question all carry from the scope draft. None have been checked against manual §2-39.

## Loose ends

- **Server root patch not applied.** The `_REPO_ROOT = os.environ.get("PCJR_REPO_ROOT", _SERVER_DIR.parent)` one-liner would let both labs share one server. Not done — noted as a future improvement.
- **`refs/` drift is silent.** Any upstream change to `refs/jr-tools/jr.py`, `refs/jr-tools/jr_rules.json`, or the four `pcjr_*.py` helpers in ir-lab does not reach cassio. Consolidation at `pycjr` resolves this; until then, the copy date is the truth boundary.
- **`docs/` mixed scope.** `jr_tool_spec.md`, `jr_lint_v2_refactor_spec.md`, and `PCjr_Technical_Reference_Nov83.pdf` are shared infrastructure and stay. Lab-scoped docs (`project_state.md`, `test_log.md`, `ch0_calibration.md`, `changelog.md`, `FAQ.md`) are fresh stubs.
- **Anchors are inherited, not lab-earned.** All 7 predate this lab. Cassio has earned no anchors of its own yet; the next session that passes hardware must create its anchor files in-session per the Anchor Ground Truth rule.

## Suggested next scope

**Stage-0 regression and cassette-pinout retrieval.** Two prerequisites before any hardware probe:

1. **Retrieve manual §2-39.** Via `search_ref` (grep for "cassette", "motor relay", "PB3", "PB4", and the cassette connector pinout prose). Label each retrieved value as `manual-verified` / `unverified`. This grounds the relay and pin facts that the original scope draft assumed — PB3/PB4 polarity, A01/A02/A03 and B01/B02/B03/B04, and where the A02 wrap sits.
2. **Run IRPING2 from `docs/anchors/IRPING2.BAS`.** Rule 5 first-move. Pass = status=3. Fails → diagnose transport before anything else. Passes → transport sane, proceed to Stage 1 (relay clunk, audible).

Do not emit CASPOKE or any stage-2+ probe until §2-39 is retrieved and labelled. The earlier scope draft carried unverified assumptions about PB3=1 meaning "motor off" and A03/B02 sharing a source; both need primary-source grounding before they become test premises.

## Ground truth

- `docs/anchors/BASLOAD.BAS` — sentinel loader pattern reference
- `docs/anchors/IRPING2.ASM` / `docs/anchors/IRPING2.BAS` — pre-Contract-A transport regression
- `docs/anchors/BRIDGEA.ASM` / `docs/anchors/BRIDGEA.BAS` — Contract-A positive-control fixture (hardware pass 2026-09-04, marker=66)
- `docs/anchors/CH0CAL.ASM` / `docs/anchors/CH0CAL.bas` — pre-Contract-A CH0 clock calibration

No new hardware anchor earned this session.# 2026-09-28 · cassio_bootstrap

## Verified this session

- **pcjr-tools verified against pcjr-cassio-lab.** `grep_repo` (roots, ls, read, files, facts), `search_ref` (stats: 501 pages / 473 content / jsonl_covered=501), `bios_grep` (stats: 11511 lines), `jr` (build stage=1, pass).
- **Stage-1 bridge stub round-tripped.** Source emitted `0E1F5506075DCB`; `jr dis` matched; lint selection {entry, retf-count, epilogue, no-int21h, no-iret, no-speaker}; DATA block terminated by `-1`. No warnings. See facts `cassio_toolchain_verified`.
- **Migration landed from pcjr-ir-lab.** 101 facts headings / 1032 lines, 7 anchors, 22 sessions, 5 docs stubs. Four migration facts recorded (`cassio_migration`, `refs_copy_drift_accepted`, `inherited_gaps_carried`, `rule4_selfloc_conflict_inherited`).
- **Cassio tooling notes.** Server `_REPO_ROOT` is `__file__`-derived — lab swap requires kill + relaunch, no env override. `refs/` is a 1:1 copy, not a submodule.
- **Facts read but not modified.** `hardware_map`, `anchor_identities`, `memory_batch_spec`, plus anchors `BASLOAD.BAS`, `IRPING2.ASM`, `BRIDGEA.ASM`.

## Open questions

- **Rule 4 vs spec conflict.** `pcjr_cartridge_basic_asm` Rule 4 says `lea bp,[bp+128-6]`. `docs/jr_tool_spec.md` §3.3 (Contract-A, normative) says `[bp+N-7]`. BRIDGEA — Contract-A, hardware-pass 2026-09-04, marker=66 — emits `79h` = `R-7`. Repo wins: spec is correct, skill correction pending. See facts `rule4_selfloc_conflict_inherited`.
- **Three headings absent, inherited from ir-lab.** `nmi_chain_detail` (Rule 7), `ir_protocol_frozen` (Rule 8), `research_track_state` (Research Track). Recorded absent in ir-lab before migration; not caused by cherry-pick. See facts `inherited_gaps_carried`.
- **`hardware_map` truncation inherited.** Section ends mid-sentence at line 1341 (`CH0=00h, CH1=40h,`); CH2 latch command absent.
- **Cassette port semantics unverified against primary source.** PB3/PB4 relay polarity, A01/A02/A03/B01/B02/B03/B04 pin assignments, and the A02-wrap-at-connector question all carry from the scope draft. None have been checked against manual §2-39.

## Loose ends

- **Server root patch not applied.** The `_REPO_ROOT = os.environ.get("PCJR_REPO_ROOT", _SERVER_DIR.parent)` one-liner would let both labs share one server. Not done — noted as a future improvement.
- **`refs/` drift is silent.** Any upstream change to `refs/jr-tools/jr.py`, `refs/jr-tools/jr_rules.json`, or the four `pcjr_*.py` helpers in ir-lab does not reach cassio. Consolidation at `pycjr` resolves this; until then, the copy date is the truth boundary.
- **`docs/` mixed scope.** `jr_tool_spec.md`, `jr_lint_v2_refactor_spec.md`, and `PCjr_Technical_Reference_Nov83.pdf` are shared infrastructure and stay. Lab-scoped docs (`project_state.md`, `test_log.md`, `ch0_calibration.md`, `changelog.md`, `FAQ.md`) are fresh stubs.
- **Anchors are inherited, not lab-earned.** All 7 predate this lab. Cassio has earned no anchors of its own yet; the next session that passes hardware must create its anchor files in-session per the Anchor Ground Truth rule.

## Suggested next scope

**Stage-0 regression and cassette-pinout retrieval.** Two prerequisites before any hardware probe:

1. **Retrieve manual §2-39.** Via `search_ref` (grep for "cassette", "motor relay", "PB3", "PB4", and the cassette connector pinout prose). Label each retrieved value as `manual-verified` / `unverified`. This grounds the relay and pin facts that the original scope draft assumed — PB3/PB4 polarity, A01/A02/A03 and B01/B02/B03/B04, and where the A02 wrap sits.
2. **Run IRPING2 from `docs/anchors/IRPING2.BAS`.** Rule 5 first-move. Pass = status=3. Fails → diagnose transport before anything else. Passes → transport sane, proceed to Stage 1 (relay clunk, audible).

Do not emit CASPOKE or any stage-2+ probe until §2-39 is retrieved and labelled. The earlier scope draft carried unverified assumptions about PB3=1 meaning "motor off" and A03/B02 sharing a source; both need primary-source grounding before they become test premises.

## Ground truth

- `docs/anchors/BASLOAD.BAS` — sentinel loader pattern reference
- `docs/anchors/IRPING2.ASM` / `docs/anchors/IRPING2.BAS` — pre-Contract-A transport regression
- `docs/anchors/BRIDGEA.ASM` / `docs/anchors/BRIDGEA.BAS` — Contract-A positive-control fixture (hardware pass 2026-09-04, marker=66)
- `docs/anchors/CH0CAL.ASM` / `docs/anchors/CH0CAL.bas` — pre-Contract-A CH0 clock calibration

No new hardware anchor earned this session.