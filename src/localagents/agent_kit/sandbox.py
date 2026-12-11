"""CPU-only, offline, ephemeral process containers with one persistent task directory."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import threading
import uuid

MAX_RESULT = 48000
MAX_ARTIFACT_BYTES = 32 * 1024 * 1024


def safe_path(root, value):
    if not isinstance(value, str) or len(value) > 180 or not re.fullmatch(r'(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*', value):
        raise ValueError('invalid relative file path')
    root = Path(root).resolve()
    p = root / value
    if p.is_symlink() or not p.resolve().is_relative_to(root):
        raise ValueError('path leaves workspace')
    return p


def inventory(root):
    root = Path(root).resolve()
    result, total = [], 0
    for folder, dirs, names in os.walk(root, followlinks=False):
        for name in dirs + names:
            p = Path(folder) / name
            s = p.lstat()
            if p.is_symlink() or getattr(s, 'st_file_attributes', 0) & 0x400 or not p.resolve().is_relative_to(root):
                raise ValueError('linked/reparse artifact forbidden')
        for name in names:
            p = Path(folder) / name
            s = p.stat()
            if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                raise ValueError('non-regular or hardlinked artifact')
            total += s.st_size
            if total > MAX_ARTIFACT_BYTES or len(result) >= 128:
                raise ValueError('artifact size/count limit')
            result.append({'path':p.relative_to(root).as_posix(), 'bytes':s.st_size,
                           'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    return sorted(result, key=lambda x:x['path'])


class Sandbox:
    def __init__(self, workspace, image, docker='docker', timeout=60):
        if not re.fullmatch(r'(?:sha256:|[^\s]+@sha256:)[0-9a-f]{64}', image):
            raise ValueError('sandbox requires an immutable image ID or digest')
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=False)
        self.image, self.docker, self.timeout = image, docker, timeout
        self.receipts = []

    def run(self, code, timeout=None):
        if not isinstance(code, str) or len(code.encode()) > 96000:
            raise ValueError('Python source size limit')
        name = 'bbt-tool-' + uuid.uuid4().hex
        args = [self.docker, 'run', '--name', name, '--runtime=runc', '--network=none',
                '--read-only', '--user', '65534:65534', '--cap-drop=ALL', '--security-opt=no-new-privileges',
                '--pids-limit=128', '--memory=2g', '--memory-swap=2g', '--cpus=2',
                '--ulimit', 'fsize=67108864:67108864', '--ulimit', 'nofile=256:256',
                '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m', '-v', str(self.workspace)+':/workspace:rw',
                '--workdir', '/workspace', '-i', self.image, '-']
        receipt = {'container':name, 'code_sha256':hashlib.sha256(code.encode()).hexdigest(), 'image':self.image}
        self.receipts.append(receipt)
        # Disk-spooled output avoids an unbounded subprocess PIPE. The file size
        # limit also bounds each producer file inside the container.
        import tempfile
        with tempfile.TemporaryFile() as output:
            p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT)
            done, overflow = threading.Event(), threading.Event()
            def watch_output():
                while not done.wait(.1):
                    if os.fstat(output.fileno()).st_size > 2_000_000:
                        overflow.set()
                        subprocess.run([self.docker, 'rm', '-f', name], capture_output=True, timeout=30)
                        return
            watcher = threading.Thread(target=watch_output, daemon=True)
            watcher.start()
            try:
                # -I prevents startup/site injection; explicitly permit importing
                # task modules after Python has started inside the isolated box.
                source="import sys; sys.path.insert(0, '/workspace')\n"+code
                p.communicate(source.encode(), timeout=min(timeout or self.timeout, self.timeout))
                receipt['exit_code'] = p.returncode
                if overflow.is_set():
                    raise ValueError('tool output exceeded 2 MB; container terminated')
            except subprocess.TimeoutExpired:
                receipt['timed_out'] = True
                subprocess.run([self.docker, 'rm', '-f', name], capture_output=True, timeout=30)
                p.kill()
                p.wait(timeout=10)
                raise TimeoutError('tool timed out; entire task container terminated')
            finally:
                done.set()
                watcher.join(timeout=35)
                removed = subprocess.run([self.docker, 'rm', '-f', name], capture_output=True, timeout=30)
                check = subprocess.run([self.docker, 'container', 'inspect', name], capture_output=True, timeout=15)
                receipt['released'] = check.returncode != 0
                if not receipt['released']:
                    raise RuntimeError('container cleanup failed')
            output.seek(0)
            data = output.read(MAX_RESULT+1)
            receipt['output_truncated'] = len(data) > MAX_RESULT
            return {'exit_code':p.returncode, 'output':data[:MAX_RESULT].decode(errors='replace'),
                    'truncated':receipt['output_truncated']}

    def files(self):
        return inventory(self.workspace)
