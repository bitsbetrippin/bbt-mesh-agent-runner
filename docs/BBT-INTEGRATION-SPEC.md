# BBT Mesh integration specification

Contract: `coding.patch.v1`, review date 2026-12-01. Read [BBT-MESH](../BBT-MESH.md)
for commands and the pinned upstream base. This document covers BBT additions;
upstream feature documentation does not enable those features in the Mesh adapter.

| Boundary | Owner and invariant |
|---|---|
| Work admission | Core authenticates project, allowed paths, base revision, input hashes, test profile, deadline and token budget |
| Placement | Core selects an allocated, qualified slot; the adapter never routes to a frontier fallback |
| Runtime | Operator config selects one loopback endpoint; live alias, context and exclusive slot must match |
| Generation | `completion` makes one bounded streamed request and emits a typed UTF-8 file bundle |
| Execution | Adapter does not execute source; Core's operator-owned evaluator runs it in a separate sandbox |
| Acceptance | Core verifies the signed task/attempt/profile/model/runtime binding, tests, hashes and cumulative usage |
| Delivery | Core returns a compact receipt; an authorized planner retrieves accepted files and performs integration |
| Display | Dashboard exposes only allowlisted measurements, not code or private work packets |

The current input envelope is 24,000 JSON bytes with at most eight input files.
It is not a 100k-token context transport. The installed Codestral v0.1 has a
32,768-token native window; a larger server flag is not model qualification.
Native `localagents` multi-turn execution is disabled in this adapter pending
per-request budget enforcement, sandbox/network qualification and descendant
cancellation tests. Strata backend fixtures do not establish a deployed BBT
Strata worker. Delegent is a design reference, not vendored code.

## Evidence and retention

Retain raw per-call usage, request and ledger digests, file hashes and statistics.
Cached tokens are a subset of input. A refused preflight has zero model calls;
an interrupted request may have unknown usage. Do not fabricate zero usage.
Keep failed-attempt usage in the comparison even when source fails validation.
Worker artifacts and private evaluator keys have different storage boundaries.

The isolated interval test produced 19/100 then 26/100 passing cases, both
rejected. It does not qualify a production coding worker. A fair frontier-token
comparison also measures planning, schemas, polling, review, retries and
reassembly against the same oracle and retry policy in a frontier-only arm.

## Public maintenance

Preserve upstream MIT notices, public contributor attribution and model/runtime
licenses. BBT configuration examples use loopback, synthetic identities and no
credentials. BBT commits use a public noreply identity. Private host settings,
operating transcripts and deployment evidence belong in the private operations
workspace. Rewriting BBT branch metadata cannot erase already distributed copies.

Test BBT contract changes with `tests/test_mesh_bbt.py`, affected backend tests,
Core schema/evaluator tests and Dashboard receipt/export tests. Pin a reviewed
fork commit for deployment and record it in private release provenance. Hosted
rollout, native loops and multi-client reassembly each need their own acceptance.
