from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from ideaagent import app as _app
sys.modules[__name__] = _app
