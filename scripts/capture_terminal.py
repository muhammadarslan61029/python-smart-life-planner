"""Run REAL console sessions and the REAL pytest suite, save the raw output to docs/sample_outputs/ and render each
as a terminal-style PNG in docs/screenshots/.   Usage:  python scripts/capture_terminal.py
Uses temporary data folders, so repository data is never modified."""
import html, shutil, subprocess, sys, tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "sample_outputs"
SHOTS = ROOT / "docs" / "screenshots"

SESSIONS = {
    "main_menu": "4\n9\n5\n",
    "cli_trip_plan": "1\n1\n150000\n4\n4\nHunza\nLahore\n5\n4\n2\n\n\n\n4\n",
    "cli_budget_analysis": "2\n1\n\n1\n120000\nn\n3\n3\nGrocery\n35000\n3\nRent\n40000\n3\nElectricity\n12000\n0\n"
                           "4\n38500\nGrocery\nMonthly ration\n\n4\n40000\nRent\nNovember rent\n\n4\n14200\nElectricity\nWAPDA bill\n\n8\n0\n5\n",
}


def run_cli(stdin, workdir):
    (workdir / "data").mkdir(); (workdir / "config").mkdir()
    shutil.copy(ROOT / "data/destinations.json", workdir / "data/destinations.json")
    shutil.copy(ROOT / "config/developer.json", workdir / "config/developer.json")
    (workdir / "data/trips.json").write_text('{"trips": []}'); (workdir / "data/budgets.json").write_text('{"budgets": []}')
    cmd = [sys.executable, "main.py", "--data-dir", str(workdir / "data"), "--reports-dir", str(workdir / "reports"),
           "--config-dir", str(workdir / "config")]
    return subprocess.run(cmd, input=stdin, capture_output=True, text=True, cwd=ROOT, timeout=60).stdout


def render(page, title, text, name):
    page.set_content(f"""<body style="margin:0;background:#0f1720"><div style="width:900px;box-sizing:border-box;padding:0">
    <div style="background:#1c2733;color:#9fb3c8;font:13px system-ui;padding:8px 14px">{html.escape(title)}</div>
    <pre style="margin:0;padding:16px;color:#d7e3ee;font:13px/1.35 'DejaVu Sans Mono',monospace;white-space:pre-wrap">{html.escape(text)}</pre></div></body>""")
    box = page.query_selector("div").bounding_box()
    page.set_viewport_size({"width": 900, "height": int(box["height"]) + 2})
    page.screenshot(path=str(SHOTS / f"{name}.png")); print("captured", name)


def main():
    OUT.mkdir(parents=True, exist_ok=True); SHOTS.mkdir(parents=True, exist_ok=True)
    texts = {}
    for name, stdin in SESSIONS.items():
        tmp = Path(tempfile.mkdtemp(prefix="slp-cli-"))
        try:
            texts[name] = (f"$ python main.py   (scripted session: {name})", run_cli(stdin, tmp))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    proc = subprocess.run([sys.executable, "-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider"], capture_output=True,
                          text=True, cwd=ROOT)
    texts["pytest_full"] = ("$ python -m pytest -v", proc.stdout)
    short = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider"], capture_output=True, text=True, cwd=ROOT).stdout
    texts["pytest_results"] = ("$ python -m pytest", short)
    for name, (title, text) in texts.items():
        (OUT / f"{name}.txt").write_text(text, encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(); page = browser.new_page(viewport={"width": 900, "height": 600})
        for name in ("main_menu", "cli_trip_plan", "cli_budget_analysis", "pytest_results"):
            title, text = texts[name]
            if name == "main_menu":
                text = text[:text.index("Choose an option (1-5):", text.index("Invalid option")) + 24] if "Invalid option" in text else text
            render(page, title, text, name)
        browser.close()
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
