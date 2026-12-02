"""Smart Life Planner - entry point.

    python main.py                 # console menu (default)
    python main.py --gui           # open the web dashboard in your browser
    python main.py --gui --port 8765 --no-browser

Use --data-dir / --reports-dir / --config-dir to keep your records elsewhere
(handy for demos so the repository's sample data stays untouched).
"""
from __future__ import annotations

import argparse
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Smart Life Planner - Pakistan Trip Planner & Monthly Budget Manager")
    parser.add_argument("--gui", action="store_true", help="start the local web dashboard instead of the console menu")
    parser.add_argument("--port", type=int, default=8765, help="port for the web dashboard (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window automatically")
    parser.add_argument("--data-dir", help="folder containing destinations.json, trips.json, budgets.json")
    parser.add_argument("--reports-dir", help="folder where PDF reports are written")
    parser.add_argument("--config-dir", help="folder containing developer.json")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    from services.smart_life_planner import SmartLifePlanner
    app = SmartLifePlanner(data_dir=args.data_dir, reports_dir=args.reports_dir, config_dir=args.config_dir)
    if args.gui:
        from ui.web_server import serve
        serve(app, port=args.port, open_browser=not args.no_browser)
    else:
        from ui.cli import ConsoleUI
        ConsoleUI(app).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
