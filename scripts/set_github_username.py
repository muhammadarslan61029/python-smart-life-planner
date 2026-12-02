"""Fill in your real GitHub username everywhere it appears (config, README, HTML preview).

    python scripts/set_github_username.py your-github-name

Validates the name, updates config/developer.json, README.md and index.html, and tells you to regenerate the sample
PDFs/screenshots (their footers were produced with the template value):  python scripts/capture_screenshots.py
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from utils.errors import ValidationError
from utils.validators import validate_github_username

PLACEHOLDER = "YOUR_ACTUAL_GITHUB_USERNAME"


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 2
    try:
        name = validate_github_username(argv[1])
    except ValidationError as exc:
        print(f"Error: {exc}"); return 1
    cfg = ROOT / "config" / "developer.json"
    data = json.loads(cfg.read_text(encoding="utf-8")); data["github_username"] = name
    cfg.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    for rel in ("README.md", "index.html"):
        path = ROOT / rel
        if path.exists():
            path.write_text(path.read_text(encoding="utf-8").replace(PLACEHOLDER, name), encoding="utf-8")
    print(f"GitHub username set to '{name}' in config/developer.json, README.md and index.html.")
    print(f"Repository URL will be: https://github.com/{name}/python-smart-life-planner")
    print("Next: python scripts/capture_screenshots.py   (refreshes sample PDFs/screenshots with your username in the footer)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
