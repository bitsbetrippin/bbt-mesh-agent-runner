# BBT Mesh worker integration

This fork pins [ccebelenski/localagents](https://github.com/ccebelenski/localagents) at
`e31b559aef8f1b8c3cca8600c017b102e7b46c9c`. The upstream MIT license and notices
remain intact. Upstream commands remain available; BBT adds `python -m localagents.mesh`.

## Implemented boundary

BBT Core owns project authorization, placement, leases, cancellation and acceptance.
The new worker entry point consumes one JSON work packet on stdin and produces a
typed file bundle plus request usage. It calls one explicitly named model on one
loopback endpoint. It neither accepts frontier credentials nor chooses a fallback.
Model IDs, configured context and one exclusive inference slot must match live
`/v1/models` and `/props` responses before generation.

The `completion` harness makes one bounded, streamed `/v1/chat/completions` call.
It uses JSON-schema output, checks path and size limits, preserves raw usage and
hashes the request, ledger and each UTF-8 source file. Cache-read tokens are a
subset of input, not an additional token charge. Missing usage stays unknown.
A refused preflight records zero model calls; an interrupted request does not.

The worker does **not** execute returned source. Core's separately configured
evaluator executes it in a process sandbox, then a signer outside that sandbox
binds the test result, artifact hashes, model, task and attempt. An accepted
receipt is compact; retrieving source is a separate authorized operation.

## Qualification boundaries

The upstream `localagents` multi-turn harness is intentionally disabled in the BBT
entry point. Enabling it needs a sandbox with explicit model-network access,
per-request cumulative budget enforcement, measured harness overhead, cancellation
and cleanup tests. A worktree or environment flag is not a process sandbox.
The installed Codestral v0.1 has a 32,768-token native window; it cannot qualify a
100k fixed-input workload. BBT's current measured candidate is a 24,576-token
total window, with output and prompt overhead reserved inside it.

Strata remains an optional backend through the upstream registry and compatible
OpenAI endpoint. Its upstream fixture tests are separate from physical acceptance;
no BBT Strata deployment is claimed. Delegent is a design/evaluation reference,
not a replacement for BBT scheduling and not copied into this fork.

## Run and test

```sh
uv sync --locked --group dev
uv run python -m unittest discover -s tests -p test_mesh_bbt.py -v
uv run pytest tests/test_strata.py tests/test_shim_openai.py -q
uv run python -m localagents.mesh --config /operator/runner.json \
  --work-dir /operator/attempts/new-unique-directory < /operator/work.json
```

Example operator-owned runtime configuration:

```json
{"harness":"completion","backend":"llamacpp","runtime_url":"http://127.0.0.1:8080","context_tokens":24576,"timeout_s":180}
```

Run the entry point with a minimal environment. Keep the runtime private to the
worker, reserve its one inference slot for this lease, and keep verifier keys
outside source workspaces and sandbox mounts. Model licenses remain separate
from this repository's MIT license. Hosted rollout and multi-client qualification
are not established by this first isolated integration pilot.

The [BBT integration specification](docs/BBT-INTEGRATION-SPEC.md) records cross-repository ownership, evidence rules and public maintenance boundaries.
