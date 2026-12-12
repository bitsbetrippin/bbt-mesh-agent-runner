import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from localagents.mesh import run, usage, code_files, endpoint, canonical


class MeshAdapterTests(unittest.TestCase):
    def test_unqualified_agent_loop_is_refused_before_model_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            work = {"model_id":"fixture","packet":{"task_type":"coding.patch.v1","coding":{"harness":"localagents","files":[],"max_total_tokens":200000}}}
            result = run(work, {"harness":"localagents"}, Path(directory)/"attempt")
            self.assertFalse(result["ok"])
            self.assertIn("disabled",result["error"])
            self.assertEqual(result["usage"]["calls"],0)
            self.assertEqual(result["usage"]["input_tokens"],0)

    def test_usage_keeps_missing_counts_unknown_and_cache_is_subset(self):
        self.assertFalse(usage([{"usage": None}], "m")["complete"])
        self.assertIsNone(usage([{"usage": None}], "m")["input_tokens"])
        u = usage([{"usage": {"prompt_tokens": 20, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 7}}}], "m")
        self.assertEqual((u["input_tokens"], u["output_tokens"], u["cached_input_tokens"]), (20, 5, 7))
        self.assertIsNone(usage([{"usage": {"prompt_tokens": 20, "completion_tokens": 5}}], "m")["cached_input_tokens"])

    def test_remote_runtime_and_duplicate_artifacts_rejected(self):
        for bad in ["https://api.example.com", "http://localhost:8080", "http://127.0.0.1.evil/", "http://user:pw@127.0.0.1:8080", "http://127.0.0.1/a"]:
            with self.assertRaises(ValueError):
                endpoint(bad)
        with self.assertRaises(ValueError):
            code_files({"files": [{"path": "a.py", "content": ""}]*2}, ["a.py"])

    def test_streamed_typed_delivery_preserves_code_and_audits_usage(self):
        self._check_stream()

    def test_windows_progress_replace_denial_does_not_abort_stream_or_repeat_call(self):
        original = Path.replace
        blocked = []

        def busy_once(path, target):
            if path.name == "progress.tmp" and not blocked:
                blocked.append(path)
                exc = PermissionError("progress reader still holds destination")
                exc.winerror = 5
                raise exc
            return original(path, target)

        with patch.object(Path, "replace", busy_once):
            self._check_stream()
        self.assertEqual(len(blocked), 1)

    @unittest.skipUnless(os.name == "nt", "Windows file sharing")
    def test_windows_reader_holds_actual_progress_file_during_stream(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            from localagents.mesh import publish_progress
            publish_progress(root, 1)
            dest = root / "progress.json"
            with dest.open("rb") as reader:
                publish_progress(root, 2)
                self.assertEqual(json.load(reader), {"bytes": 1})
            publish_progress(root, 3)
            self.assertEqual(json.loads(dest.read_bytes()), {"bytes": 3})
            self.assertFalse((root / "progress.tmp").exists())

    def test_other_progress_storage_failures_are_not_hidden(self):
        from localagents.mesh import publish_progress
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(Path, "replace", side_effect=OSError("disk error")):
                with self.assertRaisesRegex(OSError, "disk error"):
                    publish_progress(Path(directory), 17)

    def test_nullable_prompt_details_preserve_unknown_cache_usage(self):
        value = usage([{"usage": {"prompt_tokens": 21, "completion_tokens": 3,
                                 "prompt_tokens_details": None}}], "fixture")
        self.assertTrue(value["complete"])
        self.assertEqual((value["input_tokens"], value["output_tokens"]), (21, 3))
        self.assertIsNone(value["cached_input_tokens"])

    def _check_stream(self):
        content = "def answer():\n    return 'é'\n"
        payload = canonical({"files": [{"path": "a.py", "content": content}]})
        received = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.send_response(200); self.end_headers()
                self.wfile.write(b'{"default_generation_settings":{"n_ctx":8192},"total_slots":1}' if self.path == '/props' else b'{"data":[{"id":"fixture"}]}')
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append(body)
                self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
                items = [{"id": "call-1", "choices": [{"delta": {"content": payload[:12]}, "finish_reason": None}]},
                         {"id": "call-1", "choices": [{"delta": {"content": payload[12:]}, "finish_reason": "stop"}]},
                         {"id": "call-1", "choices": [], "usage": {"prompt_tokens": 123, "completion_tokens": 42}}]
                for item in items:
                    self.wfile.write(("data: "+canonical(item)+"\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "attempt"
            work = {"model_id": "fixture", "packet": {"task_type": "coding.patch.v1", "max_output_tokens": 512,
                "coding": {"files": [], "allowed_paths": ["a.py"], "requirements": "Implement answer.", "harness": "completion", "max_turns": 1, "max_total_tokens": 8192}}}
            cfg = {"runtime_url": f"http://127.0.0.1:{server.server_port}", "harness": "completion", "context_tokens": 8192}
            result = run(work, cfg, root)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["files"][0]["content"], content)
            self.assertEqual(result["files"][0]["sha256"], hashlib.sha256(content.encode()).hexdigest())
            self.assertEqual(result["usage"]["output_tokens"], 42)
            self.assertEqual(result["usage"]["ledger_sha256"], hashlib.sha256((root/"ledger.json").read_bytes()).hexdigest())
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0]["response_format"]["type"], "json_schema")
            self.assertTrue((root/"progress.json").is_file())


if __name__ == "__main__":
    unittest.main()
