"""Réglages communs aux tests : le code de src/ est importable sans installation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/rejeu.py

# Ce dépôt est public : les pages capturées (tests/collecte/pages_exemples/) n'y figurent pas, et le
# flux de production n'installe pas les bibliothèques de collecte. Les tests concernés sont alors
# laissés de côté plutôt que mis en échec.
import importlib.util

collect_ignore_glob: list[str] = []
if any(importlib.util.find_spec(m) is None for m in ("pandas", "jobspy", "bs4", "requests")):
    collect_ignore_glob = ["test_*.py"]
elif not (Path(__file__).resolve().parent / "pages_exemples").is_dir():
    collect_ignore_glob = ["test_hip.py", "test_sources_hors_ligne.py"]
