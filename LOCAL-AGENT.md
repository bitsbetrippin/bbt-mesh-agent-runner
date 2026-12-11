# BBT local agent kit

The first Qwen4 35B profile passed a 51,200-token task with all five skills on the
local RTX 5090: 8 model turns, 11 tool calls, 43.936 seconds, and independently
verified code, math, DOCX/PDF, CSV/XLSX and chart files. Full context passed at
65,536 tokens. [Results, sample bundle and architecture](https://github.com/bitsbetrippin/bbt-gpu-mesh/blob/feat/local-agent-qualification/evaluations/agent-qualification/RESULTS-2026-12-10.md).
This is local qualification; production worker eligibility is separately gated.

The kit adds a bounded native OpenAI-compatible tool loop for local Qwen4 qualification. It is separate from the existing one-completion `coding.patch.v1` adapter and does not enable the previously gated upstream native harness.

Five installed skills cover real workspace files, Python/math, coding/tests, DOCX/PDF, and CSV/XLSX/charts. `load_skill` returns repository-owned instructions; `python_run` executes in an offline CPU container; `list_artifacts` records actual file hashes. Skills do not grant host permissions. The model receives tool results and can repair failures within a finite budget.

```powershell
py -3 scripts/bbt-agent.py --list-skills
docker build -t bbt-agent-toolbox:local sandbox
docker image inspect bbt-agent-toolbox:local --format '{{.Id}}'
py -3 scripts/qualify-sandbox.py --image <immutable-sha256-image-id> --output <new-check-directory>
py -3 scripts/bbt-agent.py --endpoint <verified-session/endpoint.json> --sandbox-image <immutable-sha256-image-id> --prompt <packet/prompt.txt> --run-dir <new-run-directory> --total-parameters-billions 35
```

The endpoint comes from Core's `evaluations/agent-qualification/serve.py`. Default limits are 16 model turns, 24 tool calls, up to 3,072 output tokens per request, 1,000,000 aggregate measured input/output tokens and 20 minutes per task. Every call tokenizes the complete native chat/tool template before reserving its budget. The output reserve shrinks to remaining context/aggregate capacity, with a 256-token minimum; source and conversation input are never truncated. An output truncated at its limit fails the run. Reported usage must match. Runtime configuration and physical token-pool capacity are checked separately from the checkpoint's native context limit. Inference is literal-loopback HTTP only, with proxies and redirects disabled.

Each tool invocation uses an immutable toolbox image, `runc`, no network, no GPU, a read-only root, UID 65534, no capabilities, no-new-privileges, 2 CPU cores, 2 GiB RAM without swap and bounded PIDs, output and time. Only the dedicated task workspace is mounted read/write. No credentials, home directories or Docker socket enter the box. The entire container is removed on completion/timeout, including descendants. Python starts with `-I`; the workspace is explicitly added afterward so task modules can be imported without startup-file injection. Files persist between invocations. Artifact inspection rejects symlinks, reparse points, hardlinks, oversized filesets and paths outside the workspace.

The pinned base and Python dependency lock are in `sandbox/`. OS packages resolve during the build; `/opt/system-packages.tsv` records their exact versions. The immutable **built image ID**, not a mutable tag or a claim of bit-for-bit rebuilds, is required for execution and stored in every receipt. Rebuilds require a fresh sandbox qualification. The image is installed on the local Docker engine; it has not been published to a registry.

Run evidence contains exact usage, native tool-call identifiers, skill hashes, runtime-configuration hash, artifact hashes, timing and cleanup. Raw model responses and tool results are private evidence and can contain source material; do not publish them blindly. `completed` means the loop finished; `accepted` stays false. Core's independent artifact/context gate and explicit visual review decide local eligibility. Hosted Core/Dashboard promotion is separate.

The model admission lane requires **>=27B total parameters** and **>=50K measured input**. The reusable process and model backlog live in [BBT Core](https://github.com/bitsbetrippin/bbt-gpu-mesh/tree/feat/local-agent-qualification/evaluations/agent-qualification). Per-model tokenizer, parser, reasoning and quantization settings must be qualified independently.

```powershell
$env:PYTHONPATH='src'
py -3 -m unittest discover -s tests -p test_agent_kit.py -v
```
