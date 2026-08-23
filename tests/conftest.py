"""
pytest configuration.
Adds the backend/ directory to sys.path so `from app.xxx import yyy` works.
"""
import sys
from pathlib import Path

# Make `app` importable in tests
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
