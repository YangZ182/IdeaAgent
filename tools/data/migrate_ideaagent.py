"""Command line entry for the one-time runtime data migration."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ideaagent.meetings.migration import main


if __name__ == "__main__":
    main()
