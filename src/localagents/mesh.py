"""BBT worker adapter. Core owns placement; this process receives one leased task.

The completion harness supports bounded implementation on smaller-context models.
The upstream agent-loop harness remains gated pending independent qualification.
No frontier credential is accepted and no fallback model is selected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.request
from urllib.parse import urlsplit

from .shim_openai import row_usage

PATH = re.compile(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\Z")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def endpoint(value):
    p = urlsplit(value)
    if p.scheme != "http" or p.hostname not in ("127.0.0.1", "::1") or p.username or p.password or p.path not in ("", "/") or p.query or p.fragment:
        raise ValueError("mesh runtime must be an explicit loopback HTTP endpoint")
    return value.rstrip("/")


def runtime_headers(base):
    """Only the declared private loopback server may receive this ephemeral key."""
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("BBT_OFFICE_RUNTIME_KEY")
    if key is None:
        return headers
    if (not re.fullmatch(r"[0-9a-f]{64}", key)
            or not re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{0,4}", base)
            or base != os.environ.get("BBT_OFFICE_RUNTIME_URL")
            or not 1 <= urlsplit(base).port <= 65535):
        raise ValueError("invalid office runtime binding")
    headers["Authorization"] = "Bearer " + key
    return headers


def request(base, path, payload=None, timeout=120):
    req = urllib.request.Request(base + path, data=None if payload is None else canonical(payload).encode(), headers=runtime_headers(base))
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("runtime redirect forbidden")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("runtime output limit")
        return json.loads(raw)


def publish_progress(root, size):
    """Publish a heartbeat hint. Usage and artifacts are recorded separately."""
    progress = root / "progress.tmp"
    progress.write_text(canonical({"bytes": size}), encoding="utf-8")
    try:
        progress.replace(root / "progress.json")
    except PermissionError as exc:
        # A Windows reader may temporarily hold the last snapshot without
        # FILE_SHARE_DELETE. The next event publishes a newer byte count.
        if getattr(exc, "winerror", None) not in (5, 32, 33):
            raise
        progress.unlink(missing_ok=True)


def streamed_completion(base, body, root, entry, timeout):
    body = {**body, "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request(base + "/v1/chat/completions", data=canonical(body).encode(), headers=runtime_headers(base))
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("runtime redirect forbidden")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    content, finish, size, ended = "", None, 0, False
    with opener.open(req, timeout=timeout) as response:
        for line in response:
            size += len(line)
            if size > 1_000_000:
                raise ValueError("runtime output limit")
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                ended = True
                break
            item = json.loads(data)
            entry["provider_request_id"] = item.get("id", entry.get("provider_request_id"))
            if item.get("usage"):
                entry["usage"] = item["usage"]
            for choice in item.get("choices", []):
                content += choice.get("delta", {}).get("content") or ""
                finish = choice.get("finish_reason") or finish
            publish_progress(root, size)
            (root / "ledger.json").write_text(canonical([entry]), encoding="utf-8")
    if not ended:
        raise ValueError("incomplete inference stream")
    return {"id": entry.get("provider_request_id"), "usage": entry.get("usage"), "choices": [{"finish_reason": finish, "message": {"content": content}}]}


def valid_path(root, value):
    if not isinstance(value, str) or len(value) > 160 or not PATH.fullmatch(value):
        raise ValueError("invalid artifact path")
    p = root / value
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("artifact path escapes workspace")
    return p


def usage(entries, model):
    complete = all(e.get("usage") is not None and type(e["usage"].get("prompt_tokens")) is int and type(e["usage"].get("completion_tokens")) is int and e["usage"]["prompt_tokens"] >= 0 and e["usage"]["completion_tokens"] >= 0 for e in entries)
    # Preserve the upstream normalization, then restore prompt's inclusive-cache convention.
    normalized = [row_usage(e.get("usage")) for e in entries]
    return {"calls": len(entries), "complete": complete,
            "input_tokens": sum(n["input_tokens"] + n.get("cache_read_input_tokens", 0) for n in normalized) if complete else None,
            "output_tokens": sum(n["output_tokens"] for n in normalized) if complete else None,
            "cached_input_tokens": sum(n.get("cache_read_input_tokens", 0) for n in normalized) if complete and all(type((e["usage"].get("prompt_tokens_details") or {}).get("cached_tokens")) is int for e in entries) else None,
            "tokenizer": model, "ledger_sha256": digest(canonical(entries))}


def code_files(raw, allowed):
    if not isinstance(raw, dict) or set(raw) != {"files"} or not isinstance(raw["files"], list) or not 1 <= len(raw["files"]) <= 8:
        raise ValueError("invalid file envelope")
    out = []
    for f in raw["files"]:
        if not isinstance(f, dict) or set(f) != {"path", "content"} or f["path"] not in allowed or not isinstance(f["content"], str):
            raise ValueError("invalid output file")
        if len(f["content"]) > 16000:
            raise ValueError("file output limit")
        out.append({**f, "sha256": digest(f["content"])})
    if len({f["path"] for f in out}) != len(out) or len(canonical(out).encode()) > 40000:
        raise ValueError("duplicate or oversized output")
    return sorted(out, key=lambda f: f["path"])


def completion(work, config, root, ledger):
    p = work["packet"]["coding"]
    if p["max_turns"] != 1:
        raise ValueError("completion requires max_turns=1")
    base = endpoint(config["runtime_url"])
    models = request(base, "/v1/models", timeout=10)
    if work["model_id"] not in [m["id"] for m in models.get("data", [])]:
        raise ValueError("resident model mismatch")
    props = request(base, "/props", timeout=10)
    if props.get("default_generation_settings", {}).get("n_ctx") != config["context_tokens"] or props.get("total_slots") != 1:
        raise ValueError("runtime context or exclusive slot mismatch")
    # Reserve the whole context window for this single request. Context includes output.
    if config["context_tokens"] > p["max_total_tokens"]:
        raise ValueError("token budget smaller than the reserved context")
    schema = {"type": "object", "properties": {"files": {"type": "array", "minItems": 1, "maxItems": len(p["allowed_paths"]), "items": {"type": "object", "properties": {"path": {"type": "string", "enum": p["allowed_paths"]}, "content": {"type": "string"}}, "required": ["path", "content"], "additionalProperties": False}}}, "required": ["files"], "additionalProperties": False}
    body = {"model": work["model_id"], "temperature": 0, "stream": False,
            "max_tokens": work["packet"]["max_output_tokens"],
            "response_format": {"type": "json_schema", "json_schema": {"name": "code_files", "strict": True, "schema": schema}},
            "messages": [{"role": "system", "content": "Implement the requirements. Return exactly the requested JSON files object. File content must be complete source text; no Markdown fences or commentary. Change only allowed_paths. Tests are run independently after delivery."},
                         {"role": "user", "content": canonical({"requirements": p["requirements"], "allowed_paths": p["allowed_paths"], "files": p["files"]})}]}
    (root / "request.json").write_text(canonical(body), encoding="utf-8")
    entry = {"request_index": 1, "model_id": work["model_id"], "request_sha256": digest(canonical(body)), "usage": None}
    ledger.append(entry)
    result = streamed_completion(base, body, root, entry, config.get("timeout_s", 180))
    entry.update({"provider_request_id": result.get("id"), "usage": result.get("usage")})
    (root / "response.json").write_text(canonical(result), encoding="utf-8")
    if result["choices"][0].get("finish_reason") != "stop":
        raise ValueError("generation did not finish")
    return code_files(json.loads(result["choices"][0]["message"]["content"]), p["allowed_paths"])


def run(work, config, root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    repo = root / "repo"
    repo.mkdir()
    p = work["packet"]["coding"]
    if work["packet"]["task_type"] != "coding.patch.v1" or config["harness"] != p["harness"]:
        raise ValueError("coding harness mismatch")
    for f in p["files"]:
        if digest(f["content"]) != f["sha256"]:
            raise ValueError("input hash mismatch")
        target = valid_path(repo, f["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f["content"], encoding="utf-8", newline="")
    ledger = []
    started = time.monotonic()
    try:
        if p["harness"] == "localagents":
            raise ValueError("native harness disabled pending per-request budget and sandbox qualification")
        else:
            files = completion(work, config, root, ledger)
        result = {"ok": True, "files": files}
    except Exception as e:
        result = {"ok": False, "error": type(e).__name__ + ": " + str(e)[:300]}
    result["usage"] = usage(ledger, work["model_id"])
    if result["usage"]["complete"] and result["usage"]["input_tokens"] + result["usage"]["output_tokens"] > p["max_total_tokens"]:
        result.update(ok=False, error="token budget exceeded")
    result["elapsed_s"] = round(time.monotonic() - started, 3)
    (root / "ledger.json").write_text(canonical(ledger), encoding="utf-8")
    (root / "result.json").write_text(canonical(result), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--work-dir", required=True)
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    work = json.loads(sys.stdin.buffer.read(65537))
    print(canonical(run(work, config, args.work_dir)))


if __name__ == "__main__":
    main()
