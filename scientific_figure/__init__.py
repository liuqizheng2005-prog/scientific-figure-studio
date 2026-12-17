"""Studio's local Python API. No network, GUI or installation required."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
# The extracted CLI keeps its original sibling imports and standalone replay tree.
sys.path.insert(0, str(ROOT / "scripts"))
from .core import inspect_image, export, project_image, render_panel, VERSION
