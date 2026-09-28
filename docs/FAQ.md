# FAQ — cassio-lab

Q: Why a separate lab from pcjr-ir-lab?
A: The ledger is per-lab. Cassette measurement is a distinct research
   track from IR keyboard decode.

Q: Where do shared tooling specs live?
A: In-repo (`docs/jr_tool_spec.md`, `docs/jr_lint_v2_refactor_spec.md`).
   Both labs share `refs/` by copy at 2026-09-28; drift is possible and
   will be reconciled at `pycjr` consolidation.

Q: Where do I find the cassio port register facts?
A: `facts.md` heading `hardware_map`, and manual §2-39.
