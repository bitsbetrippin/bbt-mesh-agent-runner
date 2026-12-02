import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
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
            self.assertEqual(received[0]["response_format"]["type"], "json_schema")
            self.assertTrue((root/"progress.json").is_file())


if __name__ == "__main__":
    unittest.main()
