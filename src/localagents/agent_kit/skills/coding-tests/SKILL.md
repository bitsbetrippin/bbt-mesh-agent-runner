---
name: coding-tests
description: Implement Python modules and execute meaningful tests in the task sandbox. Use for coding assignments, repairs and executable verification.
---

Write source and tests under `/workspace`. Run `subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider'], capture_output=True, text=True, timeout=30)` from `python_run`; print return code and output. Pytest is installed. Check normal cases, empty/boundary inputs and invalid values required by the specification. Repair observed failures within the task budget.

Do not redefine the acceptance oracle to fit your answer. Hidden acceptance tests run independently after your task. Avoid background processes. Every tool invocation runs in a new process container; only files persist. Test exit status, not the presence of a test file, establishes that tests ran.
