"""Run from a source checkout without installing the upstream service dependencies."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from localagents.agent_kit.loop import main

if __name__ == '__main__':
    main()
