import importlib.util
import json
import os
from pathlib import Path


PROJECT = Path(os.environ.get("CHAPTER_PATH", "/project"))
PROFILE = json.loads((PROJECT / "profile.json").read_text())
spec = importlib.util.spec_from_file_location("chapter_domain", PROJECT / "backend" / "domain.py")
domain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(domain)


def load_entry(name):
    target = PROJECT / "backend" / f"{name}.py"
    entry = importlib.util.spec_from_file_location(f"chapter_{name}", target)
    module = importlib.util.module_from_spec(entry)
    entry.loader.exec_module(module)
    return module