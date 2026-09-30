## 2026-08-22 · ingest_payload · decision · tooling
One-step append+commit via bin/jr-ingest.sh <payload.zip>. Payload = COMMIT.txt + facts.append.md + docs/*.append.md + sessions/*.md. Repo files never overwritten.

## 2026-08-22 · anchors_archived · decision · tooling
ENVSHAPE.BAS + CH0CAL.ASM archived as ground-truth anchors
(skill_create: "ENVSHAPE Anchor", "CH0CAL Anchor"). Repo is source of
truth: full listings now live at docs/anchors/ENVSHAPE.BAS and
docs/anchors/CH0CAL.ASM.
## 2026-08-22 · nmi_one_per_frame · manual-verified
NMI fires once per frame on start-bit leading edge (entry 93).
Keypress = make + break = 2 NMIs. Typematic rate unverified
(; VERIFY: against PCjr keyboard docs).

## 2026-08-22 · memory_matcher_semantics · analysis
BDS 'called' memory keys split on underscores and fire per token
(FAQ §20). Explains pcjr_* acting like always.

## 2026-08-22 · cartridge_basic_not_equal_operator · empirical
Cartridge BASIC not-equal is `<>`, never `!=`. `IF V!=0 THEN` parses the
`!=` as an `=` equality test and inverts the branch, silently zeroing the
encoded output. Verified on hardware. Line 2000 uses `if v!<>0 then 2030`.

## 2026-08-22 · no_free_timer_irq · manual-verified

Only maskable timer IRQ: CH0->IRQ0->INT 08h (time-of-day, 18.2 Hz =
1193180/65536). CH1 (41h) is CPU-read-only - KBDNMI polls it, never
interrupt-driven (entry 338, subroutine I30). CH2 (42h) = audio/PC5, no
interrupt output. Keyboard arrives on the NMI pin (INT 02h), not the
8259; no NMI->timer chaining on this board.

## 2026-08-24 · grep_repo_read_mode · decision
grep_repo `read` mode landed stdlib-pure (no git, no subprocess).
Args: path (root-relative, required), max_lines (default 2000).
Return: {path, lines, text, truncated, total_lines}; text is 1-based
`line_no\tcontent` lines. Safety guard rejects absolute paths, `..`
traversal, non-root first component (facts.md|sessions|docs),
non-text suffix, and symlink escapes outside repo root. Modes are now
query|read|stats|roots. Server handler returns read results as JSON;
query mode still returns text.

## 2026-08-24 · grep_repo_read_verified · empirical
Three MCP probes + one workflow trace passed after server/BDS restart.
- read facts.md max_lines=10 → lines=10, truncated=true, total_lines=346
- read ../facts.md → "path traversal refused"
- read refs/pcjr_repo_grep.py → "path must start with one of [...]"
- Workflow: query gap2_1126 → fact at facts.md:302 + owner session →
  read sessions/2026-08-24_agc_profile_probe.md → cross-check consistent.
BDS refreshed its fingerprint; path/max_lines now in the schema.

## 2026-08-24 · grep_repo_history_paste_first · policy
No revs/read_rev/diff modes. History stays paste-first:
`git log -- <path>` then `git show REV:path`.
Rationale: facts.md and sessions/ are append-only with `supersedes:`,
so the working tree is already the archive; docs/ regenerate from
facts + sessions.
Re-open trigger: if facts.md or sessions/ shift to edit-in-place,
revisit revs/read_rev.

## 2026-08-24 · tool_call_discipline · policy
Observed: every MCP tool call re-injects full context (skills, memory,
MCP fingerprint), so call count is the dominant token cost.
Repo lookup rule: one clustered grep_repo query → one read of the
owning file → cross-check in-model → second call only on conflict.
Target: two tool round-trips per repo workflow; never re-run guard
probes in normal operation.

## 2026-08-24 · memory_selection_heuristic · analysis
The injected memory block contains the ENTIRE batch every turn: all
always keys plus all called keys. The keyword gate is not pruning in
practice because trigger tokens are ubiquitous in this project
(system prompt says "PCjr" constantly; carrier/timer/frame/read/tool
terms pervade session text). Conclusion: the always vs called level
distinction buys almost no token savings here. The only real token
lever is shorter VALUES, not level placement. Static audit (keyword
specificity, value length, pointer-not-full-spec) is the best proxy
until platform hit-rate telemetry exists.

## 2026-08-24 · memory_keyword_audit_due · open item
Mandatory future pass (not now): evaluate keyword selections for the
BDS memory batch. Identify generic tokens poisoning called keys
(read, tool, frame, carrier, port); rename keys or demote values to
pointers. Hit-rate measurement is not possible from inside the
session; needs a platform-level memory-audit view (BDS feature
request). Until then: static audit only.
## 2026-08-24 · grep_repo_read_fullrepo · decision
grep_repo `read` mode scope extended from the three fact-layer roots
to the whole repo (root-relative path, text suffixes only).
Supersedes the three-root rule in grep_repo_read_mode (2026-08-24).
Guards unchanged and verified: absolute path refused, `..` refused,
any hidden path component refused (.git/config test), symlink escape
refused, non-text suffix refused, max_lines truncation explicit.
Verified: read pycjr.py max_lines=30 -> 30 lines, truncated=true,
total_lines=554.

## 2026-08-24 · grep_repo_grep_all · decision
New mode `grep_all`: whole-repo regex search over text files (same
guard set as read), capped by max_matches (default 50). Returns
total_matches, returned, truncated, files_searched, text. `query`
stays fact-layer-only; the split keeps curated fact search clean
while grep_all locates code/config symbols (flags, defines, handlers).
Cap is mandatory under tool_call_discipline: observed 190 matches for
a generic token, returned 5, truncated=true.
Verified end-to-end over MCP after server/BDS restart.
## 2026-08-24 · ground_truth_anchor_convention · policy
Every hardware-passed program gets `docs/anchors/<PROG>.BAS` and
`docs/anchors/<PROG>.ASM`. Session handoff gains a mandatory fifth
section, Ground truth, listing anchor paths. No listing present means
the session cannot close. DATA blocks must byte-match the ASM;
regenerate via `debug_asm`, never hand-roll. Retype path is
`docs/anchors/`, never back-issues of sessions.

## 2026-08-24 · agcprobe_anchor_restored · decision
AGCPROBE.BAS restored from user transcription; included in payload at
`docs/anchors/AGCPROBE.BAS`. DATA 1000-1100 byte-identical to the
ENVSHAPE block, matching the CH0CAL.ASM 100-byte image.

## 2026-08-24 · ch0cal_asm_anchor_restored · decision
CH0CAL.ASM included in payload at `docs/anchors/CH0CAL.ASM`; design
logic for the 100-byte image used by ENVSHAPE.BAS and AGCPROBE.BAS.

## 2026-08-25 · basload_naming · decision
BASLOAD adopted as the PCjr-side BASIC harness identifier (the full
runner: scalar pre-declare + DIM A + sentinel loader + CALL O + O+128
result map). Rule 3 "Sentinel Loader" heading is the loader-pattern
name only and stays unchanged; no SENTINEL program name exists. The
Pi-side `pycjr_run_test_harness` (pycjr.py --run_test) remains a
distinct name.

## 2026-08-25 · ch0cal_primary_regression · decision
CH0CAL is the primary full-path regression for custom-deserializer
work. IRPING is demoted to transport-only regression; its frozen DATA
stays in platform skill Rule 5. The split is additive, not a replace-
ment: no `supersedes:` on the IRPING fact. CH0CAL pass criterion is
functional (h decodes, keyboard intact), not exact ed — ed=38 is
environmental, not contractual.

## 2026-08-25 · basic_bp_preserve_contract · empirical

Any machine code entered via `CALL O` from Cartridge BASIC must
preserve bp across the call (push bp at entry after `pop ds`, pop bp
immediately before `retf`). Clobbering bp corrupts the interpreter
frame and yields `Division by zero in (blank)` with a dead keyboard —
unrecoverable, cold power-cycle only. S1 v1 violated this; IRPING and
CH0CAL already obey it. Promoted into platform skill Rule 1 via the
skill patch in this payload.

## 2026-08-25 · basload_loaded_byte_discriminator · analysis

BASLOAD prints `loaded N bytes` where N is the actual machine-code
length. N is the primary discriminator between DATA blocks: IRPING =
61, S1 v1 = 110, S1 v2 = 114. Earlier "S1 timeouts" were IRPING (61
bytes) finishing through BASLOAD's S1 result-map offsets, not S1
timeouts. Always gate on the printed byte count before arming.

## 2026-08-25 · basload_anchor_restore · decision
docs/anchors/BASLOAD.BAS restored: line 30 x=0 (was x="" type
mismatch under defint); sv!/sg! single-precision readback (DEFINT
256*peek overflowed on BIOS segment F000); line 200 prints flag/saved/
status in hex. loaded-N count stays decimal — it is a gate, not a value.
## 2026-08-26 · cartridge_basic_float16 · empirical

DEFINT overflows above 32767: S3V1 hit "Overflow in 190" constructing
the 61440 iteration count from peek() intermediates. Any 16-bit
reconstruction needs the float suffix (!) on the variable and 256! as
the multiplier, as ENVSHAPE/AGCPROBE already do. BASLOAD-family report
lines print via hex$() per the standing output rule.

## 2026-08-26 · memory_batch_spec · decision

Memory generation is formalized. Propose the full batch and wait for
approval; one batch per turn; never write silently. Key naming:
lowercase snake_case, no pcjr_ prefix. Optimize keyword hit rate: pick
tokens the user will type when recalling the decision (base26, ch0cal,
polling); never build a called key from generic tokens (cpu, port,
frame, direction). Value budget: target ~200 chars, hard cap 300; a
value is a route to the ledger, not the ledger, and ends with the
pointer (-> sessions/<file>.md or -> facts <heading>). Do not duplicate
facts.md: if a heading already owns the value, reference it and add
only the retrieval hook. Prefer few called keys, one per decision
cluster. Keep always keys near-empty. Anti-patterns: duplicating a
facts.md heading body-for-body, values over 300 chars, pcjr_ prefix,
writing before approval, mixing memory tags with prose in one message.
## 2026-08-26 · bare8_ceiling_revision · analysis

supersedes: 2026-08-25 · framing_only_2x · analysis

Bare-8 custom framing ceiling recalculated: 8×440us = 3.52ms CPU lock
+ 1.5ms frame gap (CPU free) ≈ 5.0-5.4ms wall/keypress → ~185-199
ch/s. Stock is 19.36ms/keypress (51.6/s). Gain ≈ 3.5-3.8×, not the
~2× committed in framing_only_2x. The earlier figure was a conservative
round from 60→120 emitter-throttle thinking; the 8×bit_time math
exposes the real ceiling. Bare-8 framing remains the S5 horizon, not
S4 scope.

## 2026-08-26 · code_region_128_ceiling · analysis

Machine code invoked via CALL O must end at offset <= 128 or it
overlaps the result region (BASIC PEEKs at O+128). S4A v2 is 112 bytes;
S4A v1's CH0 idiom was 139 bytes and overlapped. Hard constraint for
all future stages.

## 2026-08-28 · jr_api_refactor · decision
jr core logic extracted to jr.py: build, lint, verify, golden, dis, data, parse pure functions; JrError with exit_code; CLI wrapper thin; all side effects limited to subprocess and cache. test_jr.py passes all fixtures.

## 2026-08-28 · jr_mcp_integration · decision

MCP server imports jr.py directly (no subprocess). Smoke-tested via MCP: jr data, lint, parse, golden, lint on S4B1_ST2 anchor; all pass.

## 2026-08-28 · jr_mcp_docstring · decision

jr tool docstring reworked with bridge contract, defaults, output shapes, error format, workflow. Top-level merged docstring covers search_ref, grep_repo, jr.

## 2026-08-28 · jr_build_atomicity · decision

build CLI no longer deletes existing outputs on failure; writes only after lint passes.

## 2026-08-28 · jr_parse_comment_sentinel · decision

parse_bas_content now tolerates trailing comments after -1 sentinel; negative result args raise usage error.
## 2026-08-28 · jr_mcp_pipeline · decision

`jr` is now the single byte-pipeline tool registered on `pcjr-tools`
(server v8). `debug_asm` and `pjasm` are retired and not registered.
Seven commands: build, lint, verify, golden, dis, data, parse. Backing:
`refs/jr-tools/jr.py`; UASM assembles, NDISASM disassembles, both on
PATH. Inputs are inline-first: `asm_text` / `bin_hex` / `bas_text`
replace `src` / `binfile` / `bas` for development; file inputs only for
persistence. Construction gate is: `jr build` (UASM, at target stage) ->
`jr dis` (NDISASM review) -> `jr lint` (named invariants). Never
hand-roll bytes. References: `docs/jr_tool_spec.md`,
`refs/jr-tools/jr_rules.json`.

supersedes:

- pjasm_mcp_tool
- pjasm_r8_extension
- pjasm_selftest_merge
- pjasm_bracket_spacing
- pjasm_operand_rules
- pjasm_missing_r8_shapes

## 2026-08-28 · jr_mcp_inline_surface · empirical

Verified live against `pcjr-tools` (2026-08-28):

- `jr dis` with `bin_hex` "0E1F555DCB" returns NDISASM text
(push cs / pop ds / push bp / pop bp / retf).
- `jr build` with `asm_text` + `stage:1` returns status pass,
`bin_hex` 0E1F555DCB, `data_block`, and a float16-safe generated
`bas_source` (auto-sized `DIM`, `256!` multipliers).
- Omitting the UASM segment wrapper raises A2082 "Must be in segment
block". Canonical skeleton = `docs/jr_tool_spec.md` section 3.3
(option casemap:none / option segment:use16 / code segment ... code
ends / org 0).
- `jr build` defaults to `stage=6`; a bare stage-1 stub fails exit 4 on
the selfloc rule (min_stage 2). Pass `stage=1` explicitly for early
stages.
- Lint thresholds read from `jr_rules.json`: entry / retf-count /
epilogue / no-int21h (1), selfloc (2), budget (3), latch-read (4),
nmi-mask / nmi-restore (5). warn rules block only under `strict=true`.
## 2026-08-29 · hardware_map · manual-verified

Moved from platform skill v5 Rule 6. Authoritative register map for the
PCjr 4860/4861.

| Register | Address | Purpose | Status |
|---|---|---|---|
| PORT_A | 60h | 8255 Port A output | Confirmed + manual-verified |
| PORT_B | 61h | 8255 Port B output | Confirmed + manual-verified |
| PORT_C | 62h | 8255 Port C input | Confirmed + hardware-verified |
| CMD_PORT | 63h | 8255 control | Confirmed |
| TIMER0 | 40h | 8253 CH0, input 2.38636 MHz (14.31818/6 = CPU/2) | Confirmed; clock empirical |
| TIMER1 | 41h | 8253 CH1, keyboard de-serialize, 1.1925 MHz when A0h D5=0 | manual-verified (entries 31/34) |
| TIMER2 | 42h | 8253 CH2, sound source, IR test 40 kHz when A0h D6=1 | manual-verified (entries 31/34) |
| TIM_CTL | 43h | 8253 control | Confirmed |
| NMI_PORT | A0h | NMI mask / control | Confirmed + manual-verified |
| INTA00 | 20h | 8259 PIC | Confirmed |
| INTA01 | 21h | 8259 PIC | Confirmed |

8253 decode: A6=1, A1/A0 select 40h-43h. Manual `Hex Range` print
(40-47) is a formatting conflict; 44h-47h alias unverified.
`; VERIFY: 44h-47h decode against PCjr Technical Reference`.

Latch commands via 43h: CH0=00h, CH1=40h,
## 2026-08-29 · mcp_tool_surface_v9 · decision
search_ref gains grep mode (line-attributed hits; pages.jsonl joined as
meta). New tool bios_grep serves refs/ibm_pcjr-bios.lst. grep_repo modes
renamed by scope: facts, all, files, ls, read, facts_headings, stats,
roots. Stray path param dropped. jr unchanged.
supersedes: 2026-08-24 · grep_repo_grep_all

## 2026-08-29 · manual_port_spelling · empirical
Prose manual spells ports as bare hex: grep 'A0h' = 0 hits, grep 'A0'
~70 hits. Grep bare digits for register facts; do not include the h
suffix. Documented as a retrieval trap in the platform skills.

## 2026-08-29 · search_ref_peek_file_order · decision
search_ref peek indexes are strip-file order, not physical page order;
peek(1) = B-47. Accepted. peek is raw access only; locate content via
query/grep.

## 2026-08-29 · bios_lst_header_block · empirical
refs/ibm_pcjr-bios.lst begins with an ASCII IBM header of ~25 lines;
listing labels start past line 25. bios_grep grep/peek cover the whole
file including the header, which can match header-text queries.

## 2026-08-29 · facts_headings_status_field3 · decision
facts_headings parse: date=field1, name=field2, status=field3; a fourth
and later field is provenance, preserved as extra[]. Fixes the
parts[-1] bug that mislabeled the status of 4+ field headings.

## 2026-08-29 · mcp_server_v9_backend_paths · decision
Server v9 loads refs/pcjr_technical_reference.txt via
tech_ref_sanitize.segment_pages (Appendix A excluded), joins
refs/pages.jsonl as metadata only, serves refs/ibm_pcjr-bios.lst via
BiosStore. Archived pcjr_ref_tool.py / pcjr_repo_grep.py logic was
re-derived into fresh modules, never imported.

## 2026-08-29 · bds_memory_critical_only · policy
BDS memory writes are restricted to critical, ultra-relevant facts
only. Broad memories get injected far too often and accelerate
hallucination. Prefer facts.md / sessions/ as the ledger; BDS memory is
a hot pointer at most.
refines: memory_batch_spec

## 2026-08-29 · facts_heading_hygiene · open item
facts.md contains three bare headings (skill_create_semantics,
handoff_template, session_anchor_policy), one status outside the enum
(listing-verified), and compound statuses (empirical + analysis,
manual-verified + empirical). Normalize headings or extend the enum.

## 2026-08-30 · bios_lst_format · manual-verified

The flat BIOS listing `refs/ibm_pcjr-bios.lst` (served by `bios_grep`)
is a MASM-style `.LST`, OCR'd by GloriousCow 2026 from Technical
Reference Appendix A. 11511 lines. Column layout by line type:

- Header block: lines 1-7 banner (line 6 marks the ASM source column);
  lines 9-25 A-3 page banner + EQUATES header. Content starts line 26.
- EQU: `= VVVV ... LABEL EQU value ; comment`. The `= VVVV` column is
  the equate VALUE (60H -> 0060), not an offset.
- Directive (SEGMENT/ORG/LABEL/PROC/ENDP): 4-hex offset in col 0,
  blank opcode-bytes column, directive right-aligned. Routines open
  `PROC NEAR` and close `ENDP` — NEAR even for BIOS entries (farness
  via the IVT far pointer, not a FAR proc).
- Code: `OOOO BB BB ... [LABEL] MNEM OPERANDS ; comment`. Offset,
  opcode bytes (2 hex each), optional label, mnemonic, operands.
- Segment override appears IN the offset column: `06DC 26: C7 ...`.
- Local labels are numeric-colon in the label column (`L13:`, `D3:`).
- Data: `DW OFFSET label` / `DB` carry bytes in the opcode column.
- `R` suffix on an operand = relocatable (symbol not resolved).
- Comment-only lines: full-width `;`, no offset/bytes.

Unverified: whether a fully-resolved operand ever appears WITHOUT the
`R` suffix (all sampled memory operands were relocatable). Addresses
are relative to segment ABS0 (SEGMENT AT 0) and DATA_AREA at 0400.

## 2026-08-30 · bios_grep_whitespace_tolerance · manual-verified

`refs/pcjr_bios.py::BiosStore.grep` now collapses whitespace runs to
single spaces in both needle and haystack before matching, via
`_collapse_ws = " ".join((s or "").split())`. Matching uses the
collapsed form; the returned `text` field keeps the original
column-aligned line.

Trap that motivated it: grep was whitespace-sensitive. Single-space
`"PROC NEAR"` returned 0 hits (truncated=false, a false no-match)
against the listing's `PROC    NEAR` (four spaces). Multi-word
single-space greps false-negatived. A capped result was never a true
no-match; this one was a true no-match and still wrong.

Live probe after the change: `"PROC NEAR"` returns 119 total_hits
(first hits lines 1096 `BITS_ON_OFF PROC NEAR`, 1480 `Q35 PROC NEAR`).
`(s or "")` restores the pre-existing null-query contract (`query=None`
returns `{"error": "empty pattern"}`, not an AttributeError).

Regression tests added to `test_greps.py`:
`test_bios_grep_whitespace_collapse`, `test_bios_grep_preserves_column_spacing`,
`test_bios_grep_proc_near_corpus`. Module docstring line 13 updated.

## 2026-08-30 · irping2_transport_regression · decision

IRPING is retired. It never had anchor files in `docs/anchors/`; its
61-byte DATA existed only in history (byte-exact per pjasm selftest,
57/57 ALL_PASS). The `session_anchor_policy` claim that IRPING is a
"known anchor" was stale.

Replacement: IRPING2_MIN, a minimal transport-only both-edge detector
for port 62h bit 6. Mask NMI (OUT A0h,00h), dummy IN AL,0A0h to clear
the latch, finite poll (CX=0FFFFh), set saw_high (bit0) on bit set /
saw_low (bit1) on bit clear, early-exit when result byte = 3, restore
NMI (OUT A0h,80h), RETF. Result byte at O+128; pass value 3. 56 bytes.

`jr build stage=5` passed (errors [], warnings []); `jr dis` reviewed
byte-exact. All invariants confirmed: entry 0E1F55, selfloc +0x7A
(=122, no +128 trap), exactly one CB, no CD21/CF/E661, NMI masked
before 62h poll, NMI restored before RETF. This is emission-gate pass
ONLY — not hardware-verified. IRPING2 earns anchor files in the
session where the PCjr returns result_byte=3.

`ch0cal_primary_regression` architecture stands: CH0CAL is still the
functional primary; the named transport-only regression is now
IRPING2_MIN instead of IRPING.

supersedes: session_anchor_policy

## 2026-08-30 · jr_tool_spec_fixture_stale · open item

`docs/jr_tool_spec.md` section 8 still names "IRPING stage-5 DATA
(61 bytes)" as a normative fixture. IRPING is retired and its DATA is
not in the repo. Update the fixture entry to IRPING2_MIN after (and
only after) IRPING2_MIN passes hardware. Open until then.
## 2026-08-30 · irping2_min_hw_pass · empirical

IRPING2_MIN hardware pass: `loaded 56 bytes`, `RETURNED OK`,
`status= 3`, keyboard intact. Transport sanity confirmed (both
polarities of 62h bit 6 sampled in one finite masked poll). The
generic loader's rising/falling fields read 0 because the probe
writes only O+128; they are meaningless on this probe and are
dropped from the anchor runner.

## 2026-08-30 · irping2_anchor · empirical

IRPING2 anchored: `docs/anchors/IRPING2.BAS` (custom runner, no
rising/falling lines) + `docs/anchors/IRPING2.ASM`. DATA block is
56 bytes, byte-exact from `jr build stage=5`; runner-only edit, no
re-emission of bytes. This is the new transport regression probe,
replacing IRPING.

## 2026-08-30 · irping_regression_superseded · decision

`supersedes: irping_regression (platform skill Rule 5)`

IRPING (61 bytes) retired as the transport regression. Replacement
is IRPING2_MIN/IRPING2 (56 bytes, status=3 pass). Pending repo
edits by user: (1) platform skill Rule 5 wording IRPING →
IRPING2, re-import per `skill_create_semantics`; (2)
`docs/jr_tool_spec.md` §8 fixture name IRPING → IRPING2.

## 2026-08-30 · nmi_ptr_bios_word_only · manual-verified

bios_grep confirms NMI_PTR (ABS0 SEGMENT AT 0, label at 0008) is a WORD
label. Every write in the BIOS listing targets only the offset word via
C7 06 0008: 04D3=0F78 (POST init), 06B6=F815 (RAM-test temp handler D11),
06DC=0F78 (POST reset). The segment word at 000A is never written by the
BIOS. Contrast KEY62_PTR (0120), which does get its segment explicitly:
PUSH CS / POP AX / A3 0122. The BIOS treats NMI_PTR as a word, not a far
vector. Source: bios_grep lines 68, 1344, 1631, 1649.

## 2026-08-30 · stock_nmi_vector_empirical · empirical

READONLY probe (pure BASIC DEF SEG 0 + PEEK(8..11); no machine code
required) on a fresh boot reads 0000:0008 = 3960 (0F78), 0000:000A =
61440 (F000). Stock INT 02h vector at Cartridge BASIC runtime is
F000:0F78 on a clean boot, matching the BIOS POST write at 04D3. The
segment half is populated despite no BIOS write to 000A.

## 2026-08-30 · ivt_write_quiescent_sameboot · empirical

Same-boot probe (BASIC pre-read + IVTWR asm write probe + BASIC
post-read) on a fresh boot: pre = wr-readback = post = 3960:61440
(F000:0F78), RETURNED OK, keyboard fine. Clean run per contract
ivt_write_quiescent_sameboot; falsifier NOT observed. Verdict:
failed_to_disprove — the hypothesis survived one disproof attempt.
Not proven, not promoted to empirical fact. One clean
counter-observation to the premise of the 2026-08-25
int02_vector_write_ub decision, which remains unmodified.

## 2026-08-30 · ivt_zero_vector_session_residue · conflict

Earlier IVTWR run (same DATA bytes, non-fresh boot) read 0000:0000
from 0008/000A with keyboard fine. Later READONLY and same-boot probes
on fresh boots read F000:0F78. Two observations conflict. Leading
explanation (unverified): session residue — the machine had been up
through the day's KBDNMI experiments, the vector was already 0000:0000
before IVTWR ran, so its "no-op restore" was in fact a real write.
Untested; not promoted.

## 2026-08-30 · nmi_chain_detail_pointer_drift · open item

Rule 7 and the project doc point to facts.md heading nmi_chain_detail.
facts_headings (196 entries) has no such heading; hardware_map (line
1318) exists. Pointer drift — the NMI dispatch chain detail is not
stored under the name the rules reference. Needs either a facts.md
entry or a Rule 7 pointer correction.
## 2026-08-30 · ivt_write_safe_active_nmi · empirical

IVTWR-LOOP: 1024× byte-exact write/readback of saved vector (3960:61440)
to 0000:0008/000A. Mode 0 (NMI masked) and mode 1 (NMI enabled, held-key
stimulus) both RETURNED OK, mismatch=0, final vector 3960:61440, keyboard
alive. Fresh boot each mode. Build: jr build stage 6, pass, no warnings.

## 2026-08-30 · ivtwr_torn_vector_race_disproved · empirical

H = "IVT write is harmless quiescent; fatal only under active keyboard
NMI (torn-vector race)." F = "Mode B completes with keyboard alive and
mismatch=0." F observed on clean run (mode A clean first). Verdict:
DISPROVED. Caveat: NMI arrival mid-write inferred from held-key traffic,
not measured directly.

## 2026-08-30 · int02_write_act_safe · decision
supersedes: 2026-08-25 · int02_vector_write_ub

The INT 02h IVT write act (0000:0008/000A) is safe on a fresh boot:
quiescent and active-NMI 1024× write/readback loops, mismatch=0, vector
intact, keyboard alive. The 2026-08-25 kill is attributed to the known
code defects (S1 DS=0 store bug writing 0000:0002/0000:0004; S1 v1 BP
violation) whose listings were unverified, not to the write act itself.
Custom INT 02h handler dispatch remains untested and is not pre-authorized
by this decision.

## 2026-08-31 · jr_handler_ruleset_added · decision

New `refs/jr-tools/jr_rules_handler.json` — NMI chain-handler lint class.
Entry `0E 1F 55` (push cs / pop ds / push bp), epilogue `5D 53 50 CB`
(pop bp / push bx / push ax / retf far-jump to KBDNMI), `retf-count == 1`,
no latch-read/nmi-mask/nmi-restore rules (observer touches no port).
Invoked as `jr build --rules refs/jr-tools/jr_rules_handler.json`.
Rationale: bridge class demands `5D CB` RETF-to-BASIC; chain handler
exits by far jump, not RETF. Distinct machine shape needs distinct rules.

## 2026-08-31 · jr_iret_ruleset_added · decision

New `refs/jr-tools/jr_rules_iret.json` — NMI IRET-handler lint class.
Entry `0E 1F 55`, `retf-count == 0` (no CB), exactly one `CF`
(iret-has-iret), epilogue `5D CF` (pop bp / iret), plus no-int21h,
no-speaker, selfloc R-6, budget. Invoked as
`jr build --rules refs/jr-tools/jr_rules_iret.json`.
Rationale: NMI entry pushes FLAGS/CS/IP; only IRET restores the frame.
RETF in an NMI handler is a corruption, not a return.

## 2026-08-31 · jr_retf_count_cb_false_positive · analysis

`retf-count` (scans for `CB`) false-positives on `8C CB` = `mov bx, cs`.
The register field for BX in the `MOV r16, Sreg` encoding is `CB` as a
data byte, not a RETF opcode. First hit 2026-08-31 in N1-A wrapper.
Workaround: `push cs / pop bx` (`0E 5B`) avoids the byte. Same class as
documented `no-iret`/`no-speaker` CF/E661 false positives; rule message
should warn about `8C CB` specifically. Open item: patch message text.

## 2026-08-31 · basload_256_multiplier_drift · open item

`docs/anchors/BASLOAD.BAS` lines 170/180 use bare `256*peek(...)` under
`DEFINT A-Z`. Correct float16-safe idiom per jr-tool spec §5 is `256!`.
The drift only survives because observed segment high bytes are small.
Anchors used this session; not silently fixed. Decision needed: patch
BASLOAD.BAS or leave as historical anchor.

## 2026-08-31 · nmi_custom_dispatch_hostile · analysis

Three custom-dispatch runs, three `no_result` outcomes, no clean pass:
- N1-B0: 18-byte self-loc IRET handler. Screen corruption, dead keyboard.
- N1-B1: 2-byte `E4 A0 CF` handler. Screen clean, keyboard dead.
- N1-B2: no-key control of N1-B1. Identical failure to N1-B1.

Reducing the handler to bare latch-clear+IRET did not clear the
keyboard death — defect is upstream of the handler body, in dispatch or
wrapper. Screen corruption DID clear when the self-loc body went away.
NOT a disproof: all three runs are contaminated (`no_result`). The
disproof question remains open. Boundary is sharp and recorded: masked
write act passes (N1-A); every unmasked-fire variant has failed.
Surviving hypothesis untested: frame completion by KBDNMI is mandatory,
so swallowing a key without chaining desyncs the receiver. See
sessions/2026-08-31_nmi_dispatch_ladder.md.

# Handoff — NMI custom-dispatch ladder (single scope)

Date: 2026-08-31
Scope: prove, by disproof, whether a custom INT 02h handler can safely fire on the PCjr.

## 2026-08-31 · es_clobber_bridge_contract · empirical

ES must be preserved across the Cartridge BASIC machine-code bridge.
Controlled A/B, this session:

- DI-based NMIPEEK without an ES save corrupted BASIC on every run —
  `bytes` corruption signature, keyboard alive but frozen on string
  operations (Enter/parse).
- The same routine with `PUSH ES` after self-location and `POP ES`
  before `RETF` passed cleanly on repeated runs: `returned ok`,
  `m1=42`, `saved=3960:61440` (stock KBDNMI `0F78:F000`), keyboard
  alive and echoed.

ES clobber explains the original N1-A crash signature and the
nondeterminism (byte-identical rebuild passed once, then corrupted —
timing, not bytes). This fact extends `basic_bp_preserve_contract` to
BP + ES; Rule 1 of the platform skill must be revised accordingly.

supersedes: basic_bp_preserve_contract

## 2026-08-31 · contract_a_bridge_frozen · decision

Bridge entry contract frozen as Contract A, implementing the Rule 1
revision instructed by `es_clobber_bridge_contract`:

- Entry: `PUSH CS` / `POP DS` / `PUSH BP` / `PUSH ES` — bytes `0E 1F 55 06`
- Epilogue: `POP ES` / `POP BP` / `RETF` — bytes `07 5D CB`
- `PUSH ES` lands immediately after `PUSH BP`; `POP ES` immediately before `POP BP`.
- Selected over Contract B (push-ES-at-first-use, as in NMIPEEK v1) for
  uniform, unconditional, trivially-lintable semantics.
- Consequence: `get_ip` moves from offset 6 to offset 7; selfloc
  displacement becomes `R - 7`, not `R - 6`.

## 2026-08-31 · jr_rules_json_truncation · analysis

`refs/jr-tools/jr_rules.json` was truncated on disk: the `nmi-restore`
rule lost its `config`, `message`, and `rationale`, and the file ended
mid-structure at line 107 (tab-indented `}` at 106, bare `}` at 107).
The MCP server rejected every build at char 3725 before UASM ran —
identical error across three distinct `asm_text` payloads, localizing
the defect to the ruleset, not the assembly. Cause: paste lost the
tail. Fix: re-emitted the file wholesale. Lesson: read back and verify
long JSON after any paste.

## 2026-08-31 · jr_selfloc_hardcoded_offset · analysis

`jr.py` selfloc computed `expected_disp = R - 6` with a hardcoded 6,
assuming the old 3-byte bridge entry. Contract A's 4-byte entry shifts
`get_ip` to offset 7, so the correct displacement is `R - 7`. The
checker rejected correct Contract A code (`lea bp,[bp+121]` — found_r
127 vs expected 122). Fix: derive the entry offset from the located
marker — `entry = idx + 3`, `expected_disp = R - entry`,
`found_r = entry + disp`. Contract-proof: passes under both 3-byte and
4-byte entries. Requires MCP restart (module import).

## 2026-08-31 · rule9_nmidisp_carveout · decision

Rule 9 prohibition on custom INT 02h handler dispatch was lifted for
the NMIDISP (Probe A) scope only, by user decision 2026-08-31. The
prohibition remains on the books for all other scopes and for Probe B
(no-op redirect -> JMP FAR F000:0F78) until separately authorized.
## 2026-08-31 · int48_runtime_vector · manual-verified

The runtime INT 48h (hex) vector is KEY62_INT at F000:10C6, not
KEY_SCAN_SAVE at F000:F068. Exactly two writes to KEY62_PTR (IVT offset
0120h) exist in the BIOS listing:

- 04D9: MOV KEY62_PTR, OFFSET KEY_SCAN_SAVE — "POD INT HANDLER"; POST
  diagnostic only.
- 07C9: MOV KEY62_PTR, OFFSET KEY62_INT — "62 KEY CONVERSION"; installed
  in the "SET UP OTHER INTERRUPTS AS NECESSARY" block after the vector
  table copy loop (F7A).

The 07C9 write supersedes the F068 stub before the runtime keyboard path
is live. KBDNMI's success path (INT 48h at 0FF7) therefore reaches
KEY62_INT at runtime, not the POST stub.

## 2026-08-31 · kbdnmi_entry_contract · manual-verified

KBDNMI (F000:0F78) entry contract, from a full routine read (0F78–1003):

- Pushes SI, DI, AX, BX, CX, DX, DS, ES in that order and pops in reverse.
  Save/restore is transparent: whatever register value is present on entry
  is faithfully restored on IRET. A clobbered GPR therefore passes straight
  back to the interrupted program.
- Does NOT read ES in its body. The push at 0F80 and pop at 0FF9 bracket
  no ES dereference.
- Does NOT set DS on the success path. Only the error path (I9 at 1004)
  calls DDS to set DS=0040h.
- Success path (0FF7 INT 48h) relies on the INT 48h target to establish
  its own DS.

supersedes: handoff assumption that KBDNMI requires ES=DATA on entry.

## 2026-08-31 · key62_int_ds_self · manual-verified

KEY62_INT (F000:10C6) calls DDS (138B) at 10C8, establishing DS=0040h
itself before any buffer write. Its header comment states the register
contract explicitly: "IT IS ASSUMED THAT THIS ROUTINE IS CALLED FROM THE
NMI DESERIALIZATION ROUTINE AND THAT ALL REGISTERS WERE SAVED IN THE
CALLING ROUTINE. AS A CONSEQUENCE ALL REGISTERS ARE DESTROYED." KBDNMI is
the saving caller. KEY62_INT contains no halt path (no OUT 0A0h,0 / no
CALL E_MSG) in its first ~40 bytes.

## 2026-09-03 · jr_lint_v2_refactor_spec · decision

The `jr` lint v2 refactor spec plus implementation plan is authored and
locked. Full normative content and explicit next-session instructions
live in `docs/jr_lint_v2_refactor_spec.md`; that file is the source of
truth for the implementing session. No code, no config, no file
deletions, no fact supersedes were performed this session — all are
deferred to the implementing session per that spec.
## 2026-09-03 · jr_lint_v2_single_config · decision
supersedes: jr_handler_ruleset_added
supersedes: jr_iret_ruleset_added

`refs/jr-tools/jr_rules.json` v2 replaces the three v1 rulesets.
`jr_rules_handler.json` and `jr_rules_iret.json` are folded in and
deleted. One config holds `rules` / `groups` / `shapes`; load-time
validation rejects duplicate ids, unresolved references, and group
names used as rule ids in shapes or stage presets.
```

```
## 2026-09-03 · jr_lint_v2_shape_only_skip · decision

`jr build` / `jr lint` gain `--shape bridge|handler|iret`,
`--only`, `--skip`; `--rules` is retired and errors. `--stage` is
bridge-only and errors with handler/iret. `only`/`skip` take
comma-separated rule ids or group names. Active selection is always
printed.
```

```
## 2026-09-03 · jr_lint_v2_strict_decoupling · decision

`strict` is optional and orthogonal; never implied by stage 6 or any
shape. Stage-6 + `strict=False` reports warnings and passes exactly
as before the refactor.
```

```
## 2026-09-03 · jr_lint_v2_severity_escalation · decision

Deliberate default-behavior change under approved A: `no-iret` and
`no-speaker` move warn -> error in all shapes. Green code unaffected;
red code now blocks.
```

```
## 2026-09-03 · irping2_ch0cal_pre_contract_a · conflict

IRPING2 anchor pair (`.ASM` and `.BAS`, byte-identical to each
other) predates Contract A and omits ES preservation: entry bytes
`0E 1F 55 E8`, epilogue `5D CB` with no `07`/`06`. Measured under
v2 bridge stage 6 on 2026-09-03: entry and epilogue errors only.
This is anchor staleness, not a lint-v2 defect; v1 Contract A rules
would have failed the same bytes. CH0CAL not measured this session
but is flagged stale by inspection of the same pre-Contract-A
era.
```

```
## 2026-09-03 · jr_lint_v2_engine_verified · empirical

`jr build --stage=0` on a trivial stub returned `status=pass`,
`warnings=[]`, no `"LINTING SKIPPED"` (the old stage-0 bug).
`jr build stage=6 result=128` on IRPING2 bytes exercised config
load, id validation, resolution, ndisasm decode, and all seven
checker kinds; only the two expected Contract-A entry/epilogue
errors fired, proving the opcode-aware checkers (`int 0x21`,
`iret`, `out 0x61,al`) produced no false positives on a red
routine.
## 2026-09-04 · jr_single_config_consolidation · decision

supersedes: jr_handler_ruleset_added
supersedes: jr_iret_ruleset_added

The three ruleset files (`jr_rules.json`, `jr_rules_handler.json`,
`jr_rules_iret.json`) are replaced by one v2 config: `version: 2`, with
`rules` / `groups` / `shapes`. Stage gating is data (`stage_presets`),
not per-rule `min_stage`. The two handler/iret files are deleted.

## 2026-09-04 · jr_shape_only_skip_surface · decision

CLI and MCP expose `--shape` (`bridge` default, `handler`, `iret`),
`--only`, and `--skip`; `--rules` is retired. MCP schema: `shape`
(string), `only` / `skip` (string arrays). FastMCP derives the schema
from type annotations, so no separate JSON schema edit is needed.

## 2026-09-04 · jr_strict_decoupled · policy

`strict` is optional, orthogonal, and never implied — not by stage 6,
not by any shape. Stage-6 + `strict=False` reports warnings and passes
exactly as before.

## 2026-09-04 · jr_severity_escalation_no_iret_no_speaker · decision

`no-iret` and `no-speaker` move warn → error in all shapes. Correct
code is unaffected; red code now fails. This is the approved
A-driven default change.

## 2026-09-04 · contract_a_selfloc_entry_offset · empirical

Contract-A bridge entry is 7 bytes before `get_ip`:
`push cs` (0E), `pop ds` (1F), `push bp` (55), `push es` (06),
`call get_ip` (E8 00 00). After `pop bp`, BP = O + 7. The selfloc
displacement must be `R − 7`. For R = 128, disp = 121 (`79 00`).
The pre-Contract-A `R − 6` arithmetic is wrong.

## 2026-09-04 · jr_mcp_shape_none_boundary_fix · empirical

The MCP pass-through passed `shape=None` explicitly, defeating
`jr.py`'s signature default `shape="bridge"`. The engine guard then
raised `--stage is valid only for shape=bridge` for the None-shape
case with defaulted stage=6. Fixed at the boundary:
`shape=shape or "bridge"` at both build and lint call sites. Verified
pass on a bare lint call after the fix.

## 2026-09-04 · jr_rules_retirement_drift · empirical

Spec §7 says `--rules` errors with `use --shape handler|iret`.
Measured behavior differs by surface:

- CLI: argparse rejects `--rules` with rc=2
  (`unrecognized arguments`); the engine-level friendly message is
  unreachable on the CLI path.
- MCP: FastMCP silently drops the unknown `rules` key and proceeds as
  a default bridge lint; it does not reject the call.

Neither surface errors with the spec's wording.
## 2026-09-04 · anchor_irping2_pre_contract_a · empirical

`jr build --shape bridge --stage 6` on `docs/anchors/IRPING2.ASM` exits
4: `entry` rule finds `0E1F55E8` (no `06` ES push; `E8` is the selfloc
call), `epilogue` rule finds `A05DCB` (no `07`; trailing `E4 A0` clear
latch before `5D CB`). Exact two-rule failure, no selfloc/budget/NMI
false positives. The anchor remains hardware-validated; the source is
pre-Contract-A and its rebuild path via `jr build` is blocked until a
hardware-backed regeneration.

## 2026-09-04 · anchor_ch0cal_pre_contract_a · empirical

`jr build --shape bridge --stage 6` on `docs/anchors/CH0CAL.ASM` exits
4 with the identical signature as IRPING2: `entry` `0E1F55E8`,
`epilogue` `A05DCB`. CH0CAL staleness converts from era-suspicion to
measured fact. The `+122` selfloc form did not add a third failure in
this run; build short-circuited at entry/epilogue.

## 2026-09-04 · jr_lint_v2_phase6_negative_discrimination · empirical

Phase 6 negative side verified: the v2 bridge linter catches
pre-Contract-A anchors on exactly the drifted rules (`entry`,
`epilogue`) with no false positives on unchanged rules. A conforming
pure-bridge positive control does not exist in the repo — the only
post-ES anchor (NMIDISPB) is composite — so positive discrimination is
deferred to anchor regeneration.

## 2026-09-04 · jr_lint_v2_composite_epilogue_gap · open item

`docs/anchors/NMIDISPB.ASM` is a composite binary (bridge installer +
NMI handler + `chain_target` data), not a pure bridge. `entry` passes;
the positional `epilogue` suffix rule fails on the trailing
`0F 00 F0` chain data though the installer epilogue `07 5D CB` is
present mid-file. Correct behavior for a positional suffix matcher;
the spec offers no shape for composite binaries. Not a linter defect.
Decide in a follow-on whether a composite shape is needed or whether
composites stay lint-as-installer-only.

## 2026-09-04 · jr_ingest_replace_allowlist · decision

`bin/jr-ingest.sh` now applies two member classes: append journals
(`COMMIT.txt`, `facts.append.md`, `sessions/*.md`,
`docs/test_log.append.md`) and full-file replacement allowlist
(`bds/00_system_prompt.md`, `bds/10_skills/*.md`,
`bds/20_persona/*.md`, `bds/30_project/*.md`,
`docs/anchors/<PROG>.{BAS,ASM,bin,data}`). Any other zip member is a
hard error before any write. `bin/` is not ingestible. First-path
manual replace applies only to `bin/jr-ingest.sh` itself.

## 2026-09-04 · skill_repo_repair · decision

Repo/cache drift repaired. `pcjr_cartridge_basic_asm` v7→v8: Rule 1
gained the ES-preservation requirement and entry/epilogue byte strings
(`0E1F5506`, `075DCB`) that the repo skill was missing; Rule 4 selfloc
listing restored. `pcjr_test_workflow` confirmed v10 (stage-0 row,
strict-orthogonal). `pcjr_payload_generation` v2→v3 (replacement
allowlist contract). `pycjr_project.md` pointers corrected to v8/v10.
BDS cache re-imported from repo per `skill_create_semantics`.

# Handoff — jr lint v2 refactor close: Phase R repair + Phase 6 regression

Date: 2026-09-04
Scope: close the jr lint v2 refactor. Phase R (repo/cache context-doc
repair + jr-ingest replacement path) and Phase 6 (two-sided regression,
negative side measured). No hardware run, no new anchors.

## 2026-09-04 · facts_tail_scaffold_leak · conflict

`sessions/2026-09-04_jr_lint_v2_refactor_close.md` handoff, pasted
directly into the fact journal instead of being written as the session
file. The session file itself is absent from `sessions/`.

Consequences:
- `facts.md` tail is contaminated below the last intact fact heading;
  the journal appends raw tool markup.
- The jr lint v2 refactor close handoff was never committed as a
  session file.

Repair:
- `facts.md` is not payload-replaceable; the user strips lines
  2188–2198 manually and commits.
- This payload restores the missing session file
  `sessions/2026-09-04_jr_lint_v2_refactor_close.md` with a
  five-section handoff reconstructed from the 2026-09-04 facts.md
  headings that ARE recorded. It is not byte-identical to the lost
  original; the body beyond the leaked fragment was never captured.

## 2026-09-04 · jr_rules_retirement_resolution · decision

Resolve the `jr_rules_retirement_drift` open item by accepting the
measured argparse behavior: `--rules` on the CLI exits rc=2
(`unrecognized arguments`) and FastMCP drops the unknown key silently.
The engine's friendly `use --shape handler|iret` message is
unreachable on the CLI path.

Decision: update spec §7 and `refs/jr-tools/jr-manual.md` to document
the measured behavior instead of adding a custom argparse error path.

Note: both `docs/jr_tool_spec.md` and `refs/jr-tools/jr-manual.md` are
outside the payload replacement allowlist; these edits are manual.
## 2026-09-04 · anchor_regeneration_declined · decision

Contract-A anchor regeneration for IRPING2 and CH0CAL is declined.
The pre-Contract-A anchors stay as-is; their measured exit-4 signatures
(`entry` `0E1F55E8`, `epilogue` `A05DCB`) are the permanent `jr build`
state, not a blocked intermediate path.

Consequences recorded here:
- The rebuild path via `jr build` for IRPING2/CH0CAL is closed, not
  pending.
- No hardware-backed regeneration session is planned.
- Positive discrimination is supplied by the BRIDGEA lint fixture
  instead of a regenerated hardware anchor.

supersedes: anchor_irping2_pre_contract_a
supersedes: anchor_ch0cal_pre_contract_a

## 2026-09-04 · jr_lint_v2_refactor_spec_complete · decision

`docs/jr_lint_v2_refactor_spec.md` is complete: Phases 1–6 and the
repair phase R all landed and are recorded. The file is a finished
project plan, superseded as an active planning document by
`docs/jr_tool_spec.md` (living spec, already carries the v2 CLI,
config, stage-gating, and `--rules` drift content).

supersedes: jr_lint_v2_composite_epilogue_gap
## 2026-09-04 · anchor_identities · decision

Current hardware anchor set and contract status:

- IRPING2 — pre-Contract-A (no `PUSH ES`); exit 4 measured; transport
  regression anchor. `docs/anchors/IRPING2.{BAS,ASM}`
- CH0CAL — pre-Contract-A; exit 4 measured; CH0 clock calibration.
  `docs/anchors/CH0CAL.{BAS,ASM}`
- BRIDGEA — Contract-A; hardware pass 2026-09-04 (marker=66, keyboard
  intact). `docs/anchors/BRIDGEA.{BAS,ASM}`
- BASLOAD — sentinel loader pattern reference.
  `docs/anchors/BASLOAD.BAS`
## 2026-09-04 · bas_unsigned16_runner_overflow · empirical

DEFINT accumulator T0/T1 overflows when a 16-bit unsigned PEEK value
exceeds 32767. CH1LOOP line 190 failed on T1=50664 until DEFDBL T was
added. 16-bit unsigned 8253 counter reads need DEFDBL accumulators.

docs/anchors/LOOPCOUNT.BAS carries the same latent DEFINT T0/T1 typing;
its hardware pass did not trigger it because CH0 reads sat below 32768.
Retype hazard only — anchor bytes unaffected.
## 2026-09-05 · facts_tail_leak_reconciled · conflict

supersedes: 2026-09-04 · facts_tail_scaffold_leak

Two leaks in `facts.md`, one unrecorded:

1. **Unrecorded (lines 1768–1813):** raw `BDS:create_file` tags plus the full `sessions/2026-08-31_nmi_dispatch_ladder.md` body embedded between two legitimate facts. That session file is **absent** from `sessions/`.
2. **Recorded (lines 2181–2187):** bare handoff scaffold for `2026-09-04_jr_lint_v2_refactor_close.md`. The prior fact `facts_tail_scaffold_leak` said strip lines 2188–2198 (off — 2188 is the fact's own heading) and claimed that session file was absent, but `sessions/2026-09-04_jr_lint_v2_refactor_close.md` **is present** in the tree; its repair text is stale.

Repair is manual — `facts.md` is not payload-replaceable. Strip leak #1 (1768–1813) and #2 (2181–2187); leak #1 needs its session file restored from the embedded body before the strip.
## 2026-09-06 · cartridge_basic_has_no_timer · empirical

Cartridge BASIC has no `TIMER` function. A program line assigning `TIMER`
raised `Illegal function call` on hardware. This is a hard absence, not a
timing nuance. Pure-BASIC timing must use a PEEK of the BIOS timer counter,
a FOR/NEXT delay, or the CH0 bridge.

## 2026-09-06 · bios_timer_counter_006c · manual-verified

`bios_grep` listing line 236: `TIMER_LOW` at `0040:006C` (DW),
`TIMER_HIGH` at `0040:006E` (DW), `TIMER_OFL` at `0040:0070` (DB).
Incremented every timer interrupt at listing `FEAC` (system 18.2 Hz).
Readable via `DEF SEG=&H40` + `PEEK`.

## 2026-09-07 · irping2_fallback_policy · policy

Keyboard-alive over the IR link is a superset of IRPING2: it exercises
carrier -> receiver -> demod -> PC6 edge -> NMI -> BIOS -> keyboard
buffer -> BASIC, while IRPING2 checks only the 62h bit-6 edge count.
When the keyboard is confirmed working, IRPING2 is an optional fallback
for transport suspicion, not a mandatory gate. Record the actual
evidence (clean paste + responsive keyboard); never infer status=3.

## 2026-09-07 · jr_stage_model_change · decision

jr-tools has changed function: stages are no longer the sole gate for
counter reads. The latch-read rule is now a before-byte idiom check —
any timer read of 40/41/42 must be preceded by the latch idiom
(mov al,40h / out 43h,al). Stages select rule presets; the latch idiom
itself satisfies the rule. Empirical: a stage=6 build carrying masked
IN 41h with latch + 2 settle NOPs passed with zero warnings, while a
stage=1 build selected only entry/retf-count/epilogue/no-int21h/
no-iret/no-speaker.


## 2026-09-28 · cassio_migration · decision

Lab created. Cherry-picked from pcjr-ir-lab on 2026-09-28:
- 101 facts headings (meta-policy / hardware / bridge contracts /
  NMI infrastructure / jr tooling / IRPING2 chain / BASLOAD chain /
  anchor records / tooling)
- 22 sessions (see `sessions/`)
- 7 anchors: BASLOAD.BAS, IRPING2.{ASM,BAS}, BRIDGEA.{ASM,BAS},
  CH0CAL.{ASM,bas}
- 5 fresh docs stubs (project_state, test_log, ch0_calibration,
  changelog, FAQ)

Deliberately left in ir-lab: IR-decode clusters (AGC staircases,
DENSETRAIN, base26, paste throughput, kbdnmi verbatim decode),
historical anchors (22 files), remaining 43 sessions.

## 2026-09-28 · refs_copy_drift_accepted · decision

`refs/` copied verbatim from pcjr-ir-lab at 2026-09-28. This lab does
not track upstream changes to `refs/jr-tools/jr.py`,
`refs/jr-tools/jr_rules.json`, `refs/pcjr_repo_grep.py`,
`refs/pcjr_manual.py`, `refs/pcjr_bios.py`. Divergence is invisible
until pycjr consolidation.

## 2026-09-28 · inherited_gaps_carried · conflict

Three headings referenced by the skills are absent in this lab's
facts.md, matching the ir-lab source (pre-existing, not migration loss):
- `nmi_chain_detail` (Rule 7) — recorded absent 2026-08-30
- `ir_protocol_frozen` (Rule 8) — recorded absent 2026-09-04
- `research_track_state` (Research Track) — recorded absent 2026-09-04

`hardware_map` terminates mid-sentence at line 1341 (`CH0=00h, CH1=40h,`);
CH2 entry missing (inherited from ir-lab).

## 2026-09-28 · rule4_selfloc_conflict_inherited · conflict

`pcjr_cartridge_basic_asm` Rule 4 says `lea bp,[bp+128-6]`.
`docs/jr_tool_spec.md` §3.3 (Contract-A, normative) says `[bp+N-7]`.
BRIDGEA (Contract-A, hw pass 2026-09-04) emits `79h` = `R-7`.
Spec wins. Skill correction pending. Do not use `+128-6` in new code.

## 2026-09-28 · cassio_migration · decision

Lab created. Cherry-picked from pcjr-ir-lab on 2026-09-28:
- 101 facts headings (meta-policy / hardware / bridge contracts /
  NMI infrastructure / jr tooling / IRPING2 chain / BASLOAD chain /
  anchor records / tooling)
- 22 sessions (see `sessions/`)
- 7 anchors: BASLOAD.BAS, IRPING2.{ASM,BAS}, BRIDGEA.{ASM,BAS},
  CH0CAL.{ASM,bas}
- 5 fresh docs stubs (project_state, test_log, ch0_calibration,
  changelog, FAQ)

Deliberately left in ir-lab: IR-decode clusters (AGC staircases,
DENSETRAIN, base26, paste throughput, kbdnmi verbatim decode),
historical anchors (22 files), remaining 43 sessions.

## 2026-09-28 · refs_copy_drift_accepted · decision

`refs/` copied verbatim from pcjr-ir-lab at 2026-09-28. This lab does
not track upstream changes to `refs/jr-tools/jr.py`,
`refs/jr-tools/jr_rules.json`, `refs/pcjr_repo_grep.py`,
`refs/pcjr_manual.py`, `refs/pcjr_bios.py`. Divergence is invisible
until pycjr consolidation.

## 2026-09-28 · inherited_gaps_carried · conflict

Three headings referenced by the skills are absent in this lab's
facts.md, matching the ir-lab source (pre-existing, not migration loss):
- `nmi_chain_detail` (Rule 7) — recorded absent 2026-08-30
- `ir_protocol_frozen` (Rule 8) — recorded absent 2026-09-04
- `research_track_state` (Research Track) — recorded absent 2026-09-04

`hardware_map` terminates mid-sentence at line 1341 (`CH0=00h, CH1=40h,`);
CH2 entry missing (inherited from ir-lab).

## 2026-09-28 · rule4_selfloc_conflict_inherited · conflict

`pcjr_cartridge_basic_asm` Rule 4 says `lea bp,[bp+128-6]`.
`docs/jr_tool_spec.md` §3.3 (Contract-A, normative) says `[bp+N-7]`.
BRIDGEA (Contract-A, hw pass 2026-09-04) emits `79h` = `R-7`.
Spec wins. Skill correction pending. Do not use `+128-6` in new code.
## 2026-09-28 · cassio_toolchain_verified · empirical

All four pcjr-tools verified against pcjr-cassio-lab at lab open: `grep_repo` (roots, ls, read, files, facts), `search_ref` (stats: 501 pages / 473 content / jsonl_covered=501), `bios_grep` (stats: 11511 lines), `jr` (build stage=1 → bin_hex `0E1F5506075DCB`, disasm clean, zero warnings, lint selection {entry, retf-count, epilogue, no-int21h, no-iret, no-speaker}, DATA block terminated by `-1`). Stage-1 bridge stub byte-exact round-trip via UASM → lint → ndisasm. First move of a cassio hardware session is IRPING2 (Rule 5); this fact records that the tool surface is proven before any cassette probe.
## 2026-09-30 · relay_pb4_toggles · empirical

Cartridge BASIC `OUT 97,v` drives the cassette motor relay audibly.

| v (dec) | v (hex) | PB4 | direction | result |
|---|---|---|---|---|
| 4 | 04h | 0 | energize | upward click |
| 20 | 14h | 1 | de-energize | downward click |

Five alternating commands, five corresponding clicks. PB2=1 throughout;
PB3 held at 0 throughout — PB3's effect on the relay is unverified.

`OUT` confirmed present in Cartridge BASIC by execution.

Cold-boot test: `OUT 97,20` at post-boot produced no click; `OUT 97,4`
clicked. Implies BIOS leaves PB4=1 at boot. Matches §2-321.

Click is relay coil actuation only; no cassette motor load connected.

## 2026-09-30 · mc_port61_rmw_fail · open item

A 57-byte Contract-A machine routine called from Cartridge BASIC — one
that reads port 61h, modifies bits 3/4, and writes back — produced no
relay click. Five BASIC `OUT` writes in the same session did produce
clicks. Not investigated; root cause unknown.

Blocks: machine-code relay control. Workaround: BASIC `OUT`.
## 2026-09-30 · cassette_connector_pinout · manual-verified

IBM PCjr Technical Reference page 2-41 (Cassette Connector Specifications).

| Pin ↕▾ | Signal ↕▾ |
|---|---|
| −A01 | LOGIC GND |
| A02 | CASS AUDIO IN |
| A03 | MIKE AUDIO OUT |
| A04 | MOTOR CONTROL |
| B01 | KEY PLUG |
| B02 | AUX DATA OUT |
| B03 | MOTOR CONTROL SW |
| B04 | SHIELD GND |
⚙

## 2026-09-30 · cassette_motor_circuit · manual-verified

IBM PCjr Technical Reference pages 2-39, 2-41, B-14.

PB3 ──► 74LS04 ──► SN75475 In ──┐
PB4 ──► 74LS04 ──► SN75475 S  ──┴──► Relay coil ──► clamp diode ──► +5V
│
Relay contact ──► A04 / B03

Relay coil energizes only when PB3=0 and PB4=0; either bit set alone
disables the relay (2-32). PB4=1 also disables the internal beeper (2-32).

A04 and B03 are the two relay contact terminals, brought out separately
to the connector. The cassette deck completes the circuit; on a bare
connector with no load across A04↔B03, the contact switches an open
circuit.

## 2026-09-30 · cassette_driver_part_conflict · conflict

Prose page 2-39 names the cassette motor relay driver "7547". Schematic
page 2-41 (Cassette-Motor Control Block Diagram) labels it "SN75475".
Same circuit position, same function. Unresolved whether the prose is
shorthand for the schematic part or names a different device.

## 2026-09-30 · pb3_relay_gate · analysis

H: PB3 independently opens the cassette motor relay with PB4 held at 0.

Cartridge BASIC `OUT 97,v`, PB4 constant, PB3 flipped:

| v (dec) | v (hex) | PB3 | PB4 | result |
|---|---|---|---|---|
| 4 | 04h | 0 | 0 | audible transition |
| 12 | 0Ch | 1 | 0 | audible transition |

Verdict: failed_to_disprove. Survived one disproof attempt; NOT empirical,
NOT manual-verified.
