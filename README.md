# Smart Life Planner - Pakistan Trip Planner & Monthly Budget Manager

> A Python application that plans affordable trips within Pakistan and manages a household or personal monthly budget - with calculated alternatives, savings and overspending analysis, professional PDF reports, JSON persistence and an automated Pytest suite.

![System architecture](docs/diagrams/system_architecture.svg)

**Repository:** `python-smart-life-planner` | **Python:** 3.10+ | **Tests:** Pytest (453 passing) | **PDF:** ReportLab | **Storage:** JSON

## Table of Contents

1. [Project Title](#1-project-title)
2. [Project Overview](#2-project-overview)
3. [Problem Statement](#3-problem-statement)
4. [Project Objectives](#4-project-objectives)
5. [Topic Key Points](#5-topic-key-points)
6. [Features](#6-features)
7. [Application Modules](#7-application-modules)
8. [System Architecture](#8-system-architecture)
9. [UML Diagrams](#9-uml-diagrams)
10. [SVG Diagrams](#10-svg-diagrams)
11. [Technologies Used](#11-technologies-used)
12. [Python Concepts Used](#12-python-concepts-used)
13. [OOP Classes and Responsibilities](#13-oop-classes-and-responsibilities)
14. [Python Collections Used](#14-python-collections-used)
15. [Destination Cost Assumptions](#15-destination-cost-assumptions)
16. [Project Folder Structure](#16-project-folder-structure)
17. [Installation Requirements](#17-installation-requirements)
18. [Python Installation Instructions](#18-python-installation-instructions)
19. [Project Installation](#19-project-installation)
20. [Application Execution](#20-application-execution)
21. [Git Installation on Windows](#21-git-installation-on-windows)
22. [Git Configuration](#22-git-configuration)
23. [Git Commands and Usage](#23-git-commands-and-usage)
24. [GitHub Repository Workflow](#24-github-repository-workflow)
25. [HTML Project Preview](#25-html-project-preview)
26. [Live Deployment Link or Local Preview Path](#26-live-deployment-link-or-local-preview-path)
27. [Application Screenshots](#27-application-screenshots)
28. [Sample Code Outputs](#28-sample-code-outputs)
29. [Test Cases and Results](#29-test-cases-and-results)
30. [Pytest Execution Instructions](#30-pytest-execution-instructions)
31. [PDF Report Samples](#31-pdf-report-samples)
32. [JSON Data Persistence](#32-json-data-persistence)
33. [Developer Configuration](#33-developer-configuration)
34. [Author Information](#34-author-information)
35. [Future Improvements](#35-future-improvements)
36. [Project Conclusion](#36-project-conclusion)

---

## 1. Project Title

**Smart Life Planner - Pakistan Trip Planner & Monthly Budget Manager**

## 2. Project Overview

Smart Life Planner combines two everyday tools in one program:

1. **Pakistan Trip Planner** - estimates what a trip costs, tells you whether it fits your budget, explains *why* it does not, and computes real alternatives.
2. **Monthly Budget Manager** - tracks planned versus actual household or personal spending, savings and overspending.

It can be used from a **menu-driven console** (`python main.py`) or a **local web dashboard** (`python main.py --gui`) that runs on your own machine using only the Python standard library. Both interfaces call the same service classes, so a number shown on screen, saved to JSON, or printed in a PDF always comes from the same tested code.

## 3. Problem Statement

* **Unaffordable trips:** people find it hard to estimate travel costs, compare destinations and learn what would make an unaffordable plan work.
* **Unclear monthly money:** household and personal expenses are scattered, so planned versus actual spending, savings and overspending are hard to see.

## 4. Project Objectives

* Calculate realistic trip costs from transport, rooms, food, activities, miscellaneous costs and an emergency allowance.
* Classify every plan as *Within Budget*, *Exactly Within Budget* or *Over Budget*.
* Calculate alternatives dynamically; recommend only options whose **complete recalculated cost fits the budget**.
* Let users modify a trip and review, confirm or cancel the change without losing the confirmed plan.
* Manage monthly budgets with categories, expenses, savings and overspending detection.
* Persist records as JSON and generate PDF reports **only after confirmation**.
* Prove behaviour with automated Pytest tests that include boundary cases.

## 5. Topic Key Points

1. **Intelligent Pakistan Trip Planning and Budget Optimization.** The planner prices a trip from first principles, classifies it against the budget and, when it does not fit, calculates and ranks alternatives (more budget, fewer travellers, shorter trip, another destination, different preferences) by re-running the real cost calculation for each one.
2. **Monthly Household and Personal Financial Management.** Users create a Home & Kitchen or Personal Finance budget, add custom categories, set planned amounts and record, edit or delete actual expenses, all validated and saved.
3. **Automated Expense Calculations, Savings Analysis, and Overspending Detection.** Totals, remaining balance, savings, savings percentage, unallocated money and category-wise and overall overspending update automatically whenever an expense changes.
4. **Professional PDF Reporting, Data Persistence, and Automated Testing.** ReportLab produces multi-page PDFs with PKR tables and a developer footer on every page, JSON files preserve all records safely (even when a file is corrupted), and 453 Pytest tests verify calculations and edge cases.

## 6. Features

* Nine required destinations plus Multan and Taxila, with costs held in `data/destinations.json` (not in code).
* Separate **days** and **nights**; zero-night (day) trips supported with zero accommodation cost.
* Limits: 1-50 travellers, 1-30 days; nights 0 to days.
* Feasibility classification with an explanation of the biggest cost drivers.
* Six alternative strategies and a weighted ranking.
* Draft / review / confirm / cancel workflow for trip changes.
* Day-wise itinerary that adapts to the real days and nights.
* Two budget types with default categories, custom categories, full expense CRUD with unique IDs.
* Overspending, savings and unallocated-amount analysis.
* JSON persistence with safe handling of missing, empty and corrupted files.
* Trip and monthly-budget PDFs with unique IDs, page numbers and developer footer.
* System date, time and **time zone** read from the operating system (never hard-coded).
* Two interfaces (console and web dashboard), 453 automated tests.

## 7. Application Modules

### Module 1 - Pakistan Trip Planner (how it works)

1. **Input and validation** - `TripPlanner.build_request()` validates budget, travellers, destination, departure city, days, nights, category and preferences (`utils/validators.py`) and returns a `TripRequest`.
2. **Calculation** - `TripCostCalculator.calculate()` applies the formulas below using the reusable functions in `utils/calculations.py`:

   | Item | Formula |
   |---|---|
   | Transportation | cost per person x travellers |
   | Required rooms | ceiling(travellers / room capacity) |
   | Accommodation | room cost x rooms x nights (**0 when nights = 0**) |
   | Food | food per person/day x travellers x days |
   | Activities | activities per person x travellers |
   | Miscellaneous | misc per person/day x travellers x days |
   | Emergency allowance | 10% of the subtotal (set in `destinations.json`) |
   | Total / per person | subtotal + emergency; total / travellers |
   | Remaining / shortage | budget - total (shortage when negative) |

3. **Feasibility** - `TripFeasibilityChecker.classify()` returns *Within Budget* (cost < budget), *Exactly Within Budget* (cost = budget) or *Over Budget* (cost > budget) using whole-rupee comparison, so PKR 1 above/below is detected exactly.
4. **Optimisation** - when over budget `TripOptimizer.recommend()` builds the alternatives described in the next section.
5. **Modification** - `TripPlanner.modify()` creates a *draft* with every affected cost recalculated; `review_changes()` shows before/after; `confirm()` saves, `cancel()` discards. The confirmed plan is never overwritten by an unconfirmed draft.
6. **Itinerary** - `ItineraryGenerator` produces exactly as many days as selected (departure day, sightseeing days, final day with the return journey; stays only for the real nights).
7. **Confirm -> save -> PDF** - confirmed plans are written to `data/trips.json`; the PDF is available only for confirmed plans.

### Intelligent recommendation and optimisation approach

Nothing is hard-coded. For an over-budget plan the optimiser:

| # | Strategy | How it is calculated |
|---|---|---|
| 1 | Increase budget | Minimum required = the plan's complete total; additional = total - budget |
| 2 | Reduce travellers | Tries 1 fewer traveller, then 2 fewer and so on, re-pricing each with the real calculator; the first (largest) group that fits is kept |
| 3 | Reduce duration | Tries shorter day/night combinations (most days first), re-priced the same way; the first that fits is kept |
| 4 | Change destination | Re-prices every destination with the same group, duration and preferences |
| 5 | Adjust preferences | Re-prices cheaper travel-category / transport / accommodation combinations |
| 6 | Compare and rank | Weighted score: travellers kept 25%, days kept 20%, destination preference 20%, preferences kept 15%, affordability 10%, money left 10% |

An alternative is accepted **only if its full recalculated total is less than or equal to the budget** (including the emergency allowance). If nothing fits, the app says so instead of recommending anything.

### Module 2 - Monthly Budget Manager (how it works)

1. **Create** a budget for a month (`YYYY-MM`), choosing *Home & Kitchen* or *Personal Finance*; the matching default categories are added (`HomeKitchenBudget` / `PersonalFinanceBudget` inherit from `Budget`).
2. **Categories** - add custom categories, rename, remove (optionally reassigning their expenses) and set planned amounts. Duplicates and invalid names are rejected.
3. **Expenses** - add, update and delete with an ID, date, category, amount and description. Amounts must be positive numbers and IDs unique.
4. **Analysis** - `MonthlyBudgetManager.analysis()` returns total planned, total actual (`Counter`), remaining balance, savings, savings percentage, unallocated amount, per-category difference and overspent categories.
5. **Confirm and report** - confirming a month enables the Monthly Financial Report PDF. Editing the budget afterwards withdraws the confirmation, so a PDF always matches the numbers.
6. **Persistence** - all budgets and expenses live in `data/budgets.json`.

Formulas: *remaining = available - actual*, *savings = available - actual*, *savings % = savings / available x 100*, *unallocated = available - planned*, *difference = planned - actual (negative means overspent)*.

## 8. System Architecture

The code is layered so each class has one responsibility: **UI** (`ui/`) -> **facade** (`SmartLifePlanner`) -> **services** (planner, calculator, checker, optimizer, itinerary, budget manager, report generator, activity log) -> **models** (destination, trip, budget, expense) -> **utilities** (validators, calculations, time utils, data manager) -> **storage** (JSON files, PDFs).

![System architecture](docs/diagrams/system_architecture.svg)

## 9. UML Diagrams

Diagrams were generated from `scripts/generate_diagrams.py` and drawn to match the real classes and modules in this repository.

### Use Case Diagram
Actors: the **User** and the **Developer** (who edits `config/developer.json`).

![Use case diagram](docs/diagrams/use_case_diagram.svg)

### Class Diagram
Key attributes, methods and relationships (inheritance: `HomeKitchenBudget` / `PersonalFinanceBudget` extend `Budget`; composition: `TripPlan` holds a request, breakdown and itinerary; `Budget` holds `Expense` objects).

![Class diagram](docs/diagrams/class_diagram.svg)

### Activity Diagram
Plan, adjust, confirm or cancel a trip.

![Activity diagram](docs/diagrams/activity_diagram.svg)

### Sequence Diagram
Message flow from the user through the planner, calculator, checker, optimiser, data manager and PDF generator.

![Sequence diagram](docs/diagrams/sequence_diagram.svg)

## 10. SVG Diagrams

The workflow diagrams (all SVG files are in `docs/diagrams/`, with PNG previews beside them).

### Application Workflow
![Application workflow](docs/diagrams/application_workflow.svg)

### Trip Planner Workflow
![Trip planner workflow](docs/diagrams/trip_planner_workflow.svg)

### Monthly Budget Manager Workflow
![Budget manager workflow](docs/diagrams/budget_manager_workflow.svg)

## 11. Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.10+ | Application language (developed and tested on Python 3.13) |
| Python standard library | `collections`, `json`, `datetime`, `decimal`, `pathlib`, `argparse`, `http.server`, `uuid` |
| ReportLab | PDF generation |
| Pytest (+ pypdf) | Automated tests; `pypdf` only reads PDFs back inside the tests |
| HTML / CSS / JavaScript | Web dashboard (`ui/web/`) and project preview (`index.html`) |
| Playwright (optional, development only) | Used by the scripts in `scripts/` to capture screenshots and render diagrams; not needed to run the app |
| Git and GitHub | Version control and submission |

> **Interface choice:** the brief suggests CustomTkinter or another GUI framework. The web dashboard was chosen because it needs no extra packages, works on any operating system, and provides sidebar navigation, cards, tables and charts. The console menu remains available for the menu-driven requirement.

## 12. Python Concepts Used

| Concept | Where it is used |
|---|---|
| Variables and data types | `int`, `float`, `str`, `bool`, `None` throughout; whole-rupee `int` money values |
| Conditions | Feasibility classification, validation, optimiser filtering (`services/feasibility_checker.py`, `utils/validators.py`) |
| Loops | Menus (`ui/cli.py`), optimiser search over travellers/days, itinerary generation |
| Functions and reusable calculations | `utils/calculations.py` (used by calculator, optimiser, tests and PDF layer) |
| String handling and formatting | `format_pkr()`, f-strings, text tables, PDF text, input normalisation |
| Lists, dictionaries, sets, tuples | Destination tables (dict), expenses (list), unique-ID checks and categories (set), `(field, old, new)` records (tuple) |
| List / dict comprehensions | Filtering affordable alternatives, building category summaries |
| File handling | Atomic JSON writes, backups of corrupted files, PDF files (`utils/data_manager.py`) |
| Exception handling | Custom hierarchy in `utils/errors.py` (`ValidationError`, `NotFoundError`, `DuplicateError`, `NotConfirmedError`, `DataError`, `ConfigError`, `ReportGenerationError`) |
| OOP | 25+ classes; encapsulation with private attributes and validating `@property` setters (`Expense`, `Budget`); inheritance (`Budget` -> `HomeKitchenBudget`, `PersonalFinanceBudget`; `SmartPlannerError` hierarchy) |
| `collections` module | See section 14 |
| Date/time | `datetime.now().astimezone()` (system time zone) in `utils/time_utils.py` |
| Pytest | `tests/` - fixtures, parametrisation, `tmp_path`, boundary tests |

## 13. OOP Classes and Responsibilities

| Class | File | Responsibility |
|---|---|---|
| `Destination`, `DestinationCatalog` | `models/destination.py` | Destination data, option resolution, catalogue loaded from JSON |
| `TripRequest`, `TripCostBreakdown`, `ItineraryDay`, `TripPlan` | `models/trip.py` | Trip inputs, priced result, itinerary, and a plan that can be serialised |
| `Expense` | `models/expense.py` | One expense; validates every field through properties |
| `Budget`, `HomeKitchenBudget`, `PersonalFinanceBudget` | `models/budget.py` | Categories, expenses and all financial calculations; two budget types by inheritance |
| `DeveloperConfig` | `models/developer.py` | Validated developer information for PDFs and screens |
| `TripCostCalculator` | `services/trip_calculator.py` | Prices a trip (one place for all trip arithmetic) |
| `TripFeasibilityChecker` | `services/feasibility_checker.py` | Classifies status and explains shortages |
| `TripOptimizer` | `services/trip_optimizer.py` | Calculates and ranks the six kinds of alternatives |
| `ItineraryGenerator` | `services/itinerary.py` | Day-wise plan matching days and nights |
| `TripPlanner` | `services/trip_planner.py` | Plan lifecycle: draft, modify, review, confirm, cancel, save |
| `MonthlyBudgetManager` | `services/budget_manager.py` | Budget, category and expense CRUD, analysis, persistence |
| `ReportGenerator` | `services/report_generator.py` | Builds report data, enforces confirmation, creates unique report IDs and references |
| `PDFReportGenerator` | `pdf/pdf_generator.py` | ReportLab layout: tables, headings, footer and page numbers |
| `ActivityLog` | `services/activity_log.py` | Recent activity history |
| `DataManager` | `utils/data_manager.py` | All JSON reading/writing and corruption handling (separate from business logic) |
| `SmartLifePlanner` | `services/smart_life_planner.py` | Facade that wires the services together for both interfaces |
| `ConsoleUI` | `ui/cli.py` | Menu-driven terminal interface |
| `Router`, request handler | `ui/web_server.py` | JSON API for the web dashboard |

## 14. Python Collections Used

| Structure | Where | Why |
|---|---|---|
| `Counter` | `Budget.actual_by_category()` | Sums actual spending per category; the sum of its values is the total actual spending |
| `defaultdict(list)` | `Budget.expenses_by_category()` | Groups expense records by category without key checks |
| `deque(maxlen=...)` | `ActivityLog` | Keeps a bounded history of recent activity (dashboard "Recent activity") |
| `namedtuple` | `CategoryRow`, `FieldChange`, `ActivityRecord` | Lightweight, readable records for category rows, change reviews and log entries |

All four are imported **and** used; none is imported without being used.

## 15. Destination Cost Assumptions

> **All costs are rough planning ESTIMATES in PKR, not guaranteed market prices.** Real prices change with season, availability, fuel costs and negotiation. Always confirm current prices before booking.

Data lives in `data/destinations.json`; edit it to update prices without touching code.

| Destination | Category | Room capacity | Transport per person (round trip from Lahore) | Room per night | Food per person/day (Budget / Standard / Premium) | Activities per person (B / S / P) | Misc per person/day |
|---|---|---|---|---|---|---|---|
| Murree | Mountains | 4 | 3,000 - 5,500 | 6,000 - 26,000 | 1,800 / 3,000 / 5,500 | 1,500 / 3,000 / 6,000 | 400 |
| Nathiagali | Mountains | 3 | 3,800 - 7,000 | 6,500 - 28,000 | 1,800 / 3,000 / 5,500 | 1,500 / 3,000 / 6,000 | 400 |
| Swat | Mountains | 3 | 6,500 - 11,000 | 5,500 - 24,000 | 1,700 / 2,800 / 5,200 | 2,000 / 3,500 / 7,000 | 450 |
| Kalam | Lakes & Nature | 3 | 7,500 - 12,500 | 6,000 - 25,000 | 1,800 / 3,000 / 5,500 | 2,500 / 4,500 / 8,500 | 500 |
| Hunza | Mountains | 2 | 14,000 - 32,000 | 7,000 - 32,000 | 2,000 / 3,500 / 6,500 | 3,000 / 5,500 / 11,000 | 600 |
| Skardu | Mountains | 2 | 15,000 - 34,000 | 7,500 - 35,000 | 2,200 / 3,800 / 7,000 | 3,500 / 6,500 / 12,500 | 600 |
| Naran | Lakes & Nature | 3 | 5,500 - 10,000 | 6,000 - 27,000 | 1,800 / 3,000 / 5,500 | 2,500 / 4,500 / 8,000 | 450 |
| Lahore | Historical Places | 2 | 2,500 - 18,000 | 6,000 - 30,000 | 1,500 / 2,800 / 6,000 | 1,500 / 3,000 / 6,500 | 400 |
| Islamabad | Lakes & Nature | 2 | 2,800 - 17,000 | 6,500 - 32,000 | 1,700 / 3,000 / 5,800 | 1,500 / 3,000 / 6,000 | 400 |
| Multan | Historical Places | 3 | 3,500 - 14,000 | 5,000 - 22,000 | 1,400 / 2,400 / 4,800 | 1,200 / 2,500 / 5,000 | 350 |
| Taxila | Historical Places | 3 | 2,600 - 4,800 | 4,500 - 20,000 | 1,400 / 2,400 / 4,600 | 1,200 / 2,500 / 4,800 | 350 |

*Ranges show the cheapest and most expensive option (e.g. Bus vs Private Car / Flight; Guest House vs Premium Hotel).*

Assumptions (also stored in the JSON file):

* Transport cost is the **round-trip cost per person from Lahore**; other departure cities scale it by a factor: Lahore x1.0, Islamabad x0.7, Rawalpindi x0.7, Peshawar x0.9, Sialkot x0.9, Faisalabad x1.1, Multan x1.4, Karachi x2.2, Quetta x2.3.
* If the departure city is the destination itself, the destination's local transport cost is used.
* Accommodation is per room per night; **rooms = ceiling(travellers / room capacity)**.
* Food is per person per day and depends on the travel category (Budget / Standard / Premium).
* Activities are per person for the whole trip; miscellaneous is per person per day.
* Emergency allowance is **10%** of the subtotal.
* Zero nights means zero accommodation cost.

## 16. Project Folder Structure

```text
python-smart-life-planner/
|-- main.py                      # entry point (console menu, or --gui for the web dashboard)
|-- config/developer.json        # developer name, GitHub username, email (used in PDF footers)
|-- models/                      # destination, trip, expense, budget, developer
|-- services/                    # trip_planner, trip_calculator, feasibility_checker, trip_optimizer,
|                                #   itinerary, budget_manager, report_generator, activity_log, smart_life_planner
|-- utils/                       # validators, calculations, time_utils, data_manager, errors
|-- pdf/pdf_generator.py         # ReportLab PDF layout
|-- ui/                          # cli.py, web_server.py, web/ (index.html, app.css, app.js)
|-- data/                        # destinations.json, trips.json, budgets.json (sample/empty records)
|-- reports/                     # generated PDFs (.gitkeep keeps the folder; PDFs are git-ignored)
|-- tests/                       # 9 test modules + conftest.py (453 tests)
|-- scripts/                     # screenshot / diagram / test-table generators, set_github_username.py
|-- docs/
|   |-- diagrams/                # 8 SVG diagrams (+ PNG previews)
|   |-- screenshots/             # genuine application, PDF and terminal screenshots
|   |-- sample_reports/          # sample trip and monthly PDFs
|   |-- sample_outputs/          # raw terminal outputs and the generated test-case table
|-- index.html, css/style.css, js/script.js   # static HTML project preview
|-- requirements.txt, pytest.ini, .gitignore, README.md
```

## 17. Installation Requirements

* Python **3.10 or newer**
* `pip`
* Git (optional, for version control)
* Packages in `requirements.txt`: `pytest`, `reportlab`, `pypdf` (tests only)

## 18. Python Installation Instructions

1. Download Python from <https://www.python.org/downloads/>.
2. Run the installer and **tick "Add python.exe to PATH"** on Windows.
3. Verify in a terminal:

```bash
python --version
```

(On macOS/Linux use `python3 --version`.)

## 19. Project Installation

```bash
git clone https://github.com/muhammadarslan61029/python-smart-life-planner.git
cd python-smart-life-planner

# optional but recommended: virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
```

## 20. Application Execution

```bash
python main.py                      # console menu
python main.py --gui                # web dashboard (opens http://127.0.0.1:8765/)
python main.py --gui --port 9000 --no-browser
```

Use `--data-dir`, `--reports-dir` and `--config-dir` to keep records elsewhere (handy for demos). The dashboard and the console both stay open until you choose **Exit**.

**Main menu:** 1 Pakistan Trip Planner - 2 Monthly Budget Manager - 3 View Previous Reports - 4 Developer Information - 5 Exit. Each module has its own submenu (web: its own sidebar section).

## 21. Git Installation on Windows

**What is Git?** Git is a program that remembers every version of your project. Each saved snapshot is a *commit*, so you can see what changed, undo mistakes and share the project through GitHub.

1. Open the official site <https://git-scm.com/downloads> and download **Git for Windows**.
2. Run the installer and accept the defaults (choose your preferred editor when asked).
3. Open **Git Bash** (Start menu) or Windows Terminal / PowerShell.
4. Verify the installation:

```bash
git --version
```

Documentation: <https://git-scm.com/doc>

## 22. Git Configuration

Tell Git who you are (done once per computer):

```bash
git config --global user.name "Your Name"
git config --global user.email "your-email@example.com"
```

* `user.name` - the name shown on every commit you create.
* `user.email` - the email attached to your commits (use the one linked to your GitHub account to get credit).

## 23. Git Commands and Usage

| Command | What it does |
|---|---|
| `git init` | Turns the current folder into a Git repository |
| `git status` | Shows which files are new, changed or ready to commit |
| `git add .` | Stages all changes for the next commit |
| `git commit -m "Initial project setup"` | Saves the staged changes as a snapshot with a message |
| `git branch` | Lists branches (the current one has a `*`) |
| `git remote add origin REPOSITORY_URL` | Links the local project to the GitHub repository |
| `git push -u origin main` | Uploads your commits to GitHub and remembers `origin main` |
| `git pull origin main` | Downloads and merges the latest changes from GitHub |

## 24. GitHub Repository Workflow

1. **Create an account** at <https://github.com/signup>.
2. **Create a public repository** named `python-smart-life-planner` (New repository -> Public; do not add a README, the project has one).
3. **Initialise Git locally:** `git init`
4. **Connect the repository:** `git remote add origin https://github.com/<your-username>/python-smart-life-planner.git`
5. **Add files:** `git add .`
6. **Create commits:** `git commit -m "Add trip cost calculator"` - make small, meaningful commits as you work.
7. **Push:** `git branch -M main` then `git push -u origin main`
8. **Update later:** edit files, `git add .`, `git commit -m "Describe the change"`, `git push`.

This project already contains a local commit history (`git log --oneline`). **The repository has not been pushed to GitHub from this environment**; follow the steps above with your own account. Then submit the repository URL on the LMS.

## 25. HTML Project Preview

`index.html` (with `css/style.css` and `js/script.js`) is a static, responsive **showcase** of the project: introduction, problem, objectives, features, both modules, architecture, UML diagrams, screenshots, technologies and author information. It is **not** the running Python application and has no backend.

## 26. Live Deployment Link or Local Preview Path

* **Local preview path:** `index.html` in the repository root. Open it by double-clicking, or run `python -m http.server 8000` in the project folder and visit <http://localhost:8000/index.html>.
* **Deployed URL:** *none yet - the project has not been deployed.*

**Optional Vercel deployment (static site):**

1. Push the repository to GitHub.
2. Sign in at <https://vercel.com> with GitHub and choose **Add New -> Project**, then import `python-smart-life-planner`.
3. Framework preset: **Other**. Leave build command and output directory empty (the root `index.html` is served as-is).
4. Click **Deploy**. Add the URL Vercel gives you here once it exists.

## 27. Application Screenshots

All screenshots were captured from the real running application (`scripts/capture_screenshots.py` starts the server against temporary demo data and drives it with a browser; `scripts/capture_terminal.py` records real console sessions and the real Pytest run). The PDF images are rendered from the generated PDFs.

**Main application menu (console)**

![Main application menu (console)](docs/screenshots/main_menu.png)

*Real console session: the 5-option main menu, an invalid option (9) rejected, then Exit.*

**Main dashboard (web)**

![Main dashboard (web)](docs/screenshots/dashboard.png)

*Monthly budget, spending, remaining balance, savings, recent transactions, saved trips and activity.*

**Trip planner input screen**

![Trip planner input screen](docs/screenshots/trip_planner.png)

*All required inputs, including separate days and nights (0 nights allowed).*

**Destination selection**

![Destination selection](docs/screenshots/destination_selection.png)

*Every destination priced with the same inputs and compared against the budget.*

**Trip cost breakdown**

![Trip cost breakdown](docs/screenshots/trip_cost_breakdown.png)

*Transport, rooms x nights, food, activities, misc, emergency allowance, total and cost per person.*

**Trip feasibility results**

![Trip feasibility results](docs/screenshots/trip_results.png)

*Status banner, the reason a plan is unaffordable and the first three calculated alternatives.*

**Alternative recommendations**

![Alternative recommendations](docs/screenshots/recommendations.png)

*Hunza, 5 travellers, 5 days / 4 nights, PKR 320,000: every ranked option was fully re-priced and fits the budget.*

**Day-wise itinerary**

![Day-wise itinerary](docs/screenshots/itinerary.png)

*Departure, sightseeing, activities, accommodation and return, matching the real days and nights.*

**Dynamic trip modification**

![Dynamic trip modification](docs/screenshots/trip_modification.png)

*Four parameters changed together; before/after costs shown. Nothing is saved until Confirm.*

**Monthly budget dashboard**

![Monthly budget dashboard](docs/screenshots/budget_manager.png)

*Planned versus actual per category for a Home & Kitchen budget.*

**Expense management**

![Expense management](docs/screenshots/expense_management.png)

*Expense history with IDs, dates, categories and amounts.*

**Budget analysis**

![Budget analysis](docs/screenshots/expense_analysis.png)

*Category-wise planned, actual and difference.*

**Savings overview**

![Savings overview](docs/screenshots/savings_overview.png)

*Savings amount and percentage of the available amount.*

**Overspending analysis**

![Overspending analysis](docs/screenshots/overspending_analysis.png)

*Categories that exceed their allocation (Grocery, Electricity, Transportation in the demo data).*

**Generated trip PDF (page 1)**

![Generated trip PDF (page 1)](docs/screenshots/trip_report.png)

*Produced by ReportLab after the plan was confirmed.*

**Generated monthly budget PDF (page 1)**

![Generated monthly budget PDF (page 1)](docs/screenshots/budget_report.png)

*Category table, savings, overspending and developer footer.*

**Successful Pytest execution**

![Successful Pytest execution](docs/screenshots/pytest_results.png)

*Output of `python -m pytest` on the final code.*

**Console trip plan with alternatives**

![Console trip plan with alternatives](docs/screenshots/cli_trip_plan.png)

*Over-budget Hunza trip in the terminal: shortage, six alternative types and itinerary.*

**Console budget analysis**

![Console budget analysis](docs/screenshots/cli_budget_analysis.png)

*Budget created, planned amounts set, expenses added and analysed from the terminal menu.*

## 28. Sample Code Outputs

Real console output (`docs/sample_outputs/cli_trip_plan.txt`) for Hunza, 4 travellers, 5 days / 4 nights, PKR 150,000:

```text
  Cost item                                    Amount
  --------------------------------------  -----------
  Transportation                           PKR 96,000
  Accommodation (2 room(s) x 4 night(s))  PKR 112,000
  Food                                     PKR 70,000
  Activities                               PKR 22,000
  Miscellaneous                            PKR 12,000
  Subtotal                                PKR 312,000
  Emergency allowance (10%)                PKR 31,200
  TOTAL ESTIMATED COST                    PKR 343,200
  Cost per person                          PKR 85,800
  Available budget                        PKR 150,000
  Shortage                                PKR 193,200
  Note: 2 rooms are needed because each room holds 2 travellers.

  FEASIBILITY: OVER BUDGET
1. INCREASE BUDGET: you need at least PKR 343,200 (an extra PKR 193,200).
2. REDUCE TRAVELLERS: up to 1 traveller(s) can go (total PKR 116,600, PKR 33,400 left).
3. REDUCE DURATION: 1 day(s)/0 night(s) fits (total PKR 147,840, PKR 2,160 left).
4. CHANGE DESTINATION: no destination fits this budget with the same group and duration.
5. ADJUST PREFERENCES: 0 cheaper combination(s) of travel category, transport and stay fit the budget.
```

Real budget analysis output (`docs/sample_outputs/cli_budget_analysis.txt`):

```text
  Category           Planned      Actual  Difference  Status
  Grocery            PKR 35,000  PKR 38,500  -PKR 3,500  Over budget
  Electricity        PKR 12,000  PKR 14,200  -PKR 2,200  Over budget
  Rent               PKR 40,000  PKR 40,000       PKR 0  On budget
  ...
  Total available         PKR 120,000
  Total planned            PKR 87,000
  Total actual             PKR 92,700
  Remaining balance        PKR 27,300
  Unallocated              PKR 33,000
  Savings                  PKR 27,300
  Savings percentage           22.75%
  Overspent categories: Grocery (+PKR 3,500), Electricity (+PKR 2,200)
```

## 29. Test Cases and Results

### Pytest result (final code)

| Total tests | Passed | Failed | Skipped | Final result |
|---|---|---|---|---|
| **453** | **453** | **0** | **0** | **PASSED** (`453 passed`, about 2 seconds) |

Tests per module: `test_validators.py` 127 - `test_trip_planner.py` 73 - `test_budget_manager.py` 71 - `test_data_manager.py` 55 - `test_trip_calculator.py` 42 - `test_pdf_generator.py` 38 - `test_trip_optimizer.py` 24 - `test_feasibility_checker.py` 15 - `test_time_utils.py` 8.

The tests use `pytest.mark.parametrize`, fixtures (`tests/conftest.py`), `tmp_path`-based temporary data/report/config folders (real user data is never touched) and assertions against the real application classes. The reference trip total (PKR 106,480) in the tests was calculated by hand from the JSON data, not copied from the implementation.

### Scenario test-case table (actual results)

`python scripts/generate_test_table.py` runs each scenario through the real application in a temporary folder and records what actually happened; a row is **PASS** only if the observed result equals the expected value. Latest run: **38 of 38 passed**.

| Test Case ID | Description | Input | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| TP-01 | Normal trip total (hand-calculated) | Murree, 4 travellers, 3 days/2 nights, Standard, from Lahore | Total PKR 106,480; PKR 26,620 per person | Total PKR 106,480; PKR 26,620 per person | PASS |
| TP-02 | Transportation = cost x travellers | Murree Private Car PKR 5,500 x 4 | PKR 22,000 | PKR 22,000 | PASS |
| TP-03 | Rooms = ceiling(travellers / capacity) | 5 travellers, Murree room capacity 4 | 2 rooms | 2 rooms | PASS |
| TP-04 | Zero-night trip has zero accommodation | 3 days / 0 nights | Accommodation PKR 0 | Accommodation PKR 0 | PASS |
| TP-05 | Budget exactly equal to cost | Budget PKR 106,480 | Exactly Within Budget, remaining PKR 0 | Exactly Within Budget, remaining PKR 0 | PASS |
| TP-06 | Budget PKR 1 below cost | Budget PKR 106,479 | Over Budget, shortage PKR 1 | Over Budget, shortage PKR 1 | PASS |
| TP-07 | Budget PKR 1 above cost | Budget PKR 106,481 | Within Budget, remaining PKR 1 | Within Budget, remaining PKR 1 | PASS |
| TP-08 | Emergency allowance makes plan unaffordable | Budget = subtotal PKR 96,800 (10% emergency not covered) | Over Budget, shortage PKR 9,680 | Over Budget, shortage PKR 9,680 | PASS |
| TP-09 | Invalid budgets rejected | '', 'abc', 0, -5 | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-10 | Invalid traveller counts rejected | 0, -2, 'x', 51 (max 50) | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-11 | Invalid days rejected | 0, -1, 'x', 31 (max 30) | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| TP-12 | Nights greater than days / negative nights rejected | 3 days, 4 nights; 3 days, -1 nights | ValidationError for both | ValidationError; ValidationError | PASS |
| TP-13 | Unknown destination rejected | Destination 'Atlantis' | Clear error message, no crash | NotFoundError: Unknown destination 'Atlantis'. Available destinations: Murree, Nathiagali, | PASS |
| TP-14 | Alternatives are recalculated and all fit the budget | Hunza, 5 travellers, 5d/4n, budget PKR 320,000 | Every ranked alternative total <= budget | 14 alternatives, max total PKR 312,400 | PASS |
| TP-15 | No affordable destination | Budget PKR 1,000, 4 travellers | No alternatives recommended, clear explanation | 0 alternatives; destinations fitting: 0 | PASS |
| TP-16 | Multiple parameters changed together | Travellers 4->6, days 3->4, nights 2->3, budget 300,000 | Draft total recalculated to PKR 218,460; confirmed plan untouched | Draft total PKR 218,460; confirmed still PKR 106,480 | PASS |
| TP-17 | Cancelled change keeps previous plan | Modify budget then cancel | Confirmed plan unchanged, no pending changes | travellers=4, pending=False | PASS |
| TP-18 | Confirmed change is saved to JSON | Modify travellers to 6, confirm, reload app | Saved plan has 6 travellers after restart | saved travellers: [6] | PASS |
| BM-01 | Create valid monthly budget | 2026-11, Home & Kitchen, PKR 100,000 | Budget created with default categories | Home & Kitchen, 11 categories | PASS |
| BM-02 | Invalid budget amounts rejected | 0, -500, 'abc', '' | ValidationError for every value | ValidationError; ValidationError; ValidationError; ValidationError | PASS |
| BM-03 | Duplicate category rejected | Add 'Grocery' again | DuplicateError | DuplicateError | PASS |
| BM-04 | Custom category accepted, invalid rejected | 'Pets' vs '123' | Pets added; '123' rejected | Pets in categories: True; '123' -> ValidationError | PASS |
| BM-05 | Totals, remaining balance, savings % | Planned 70,000; actual 38,500 + 40,000 | Planned 70,000, actual 78,500, remaining 21,500, savings 21.5% | planned 70,000, actual 78,500, remaining 21,500, savings 21.5% | PASS |
| BM-06 | Category overspending detected | Grocery planned 30,000, spent 38,500 | Grocery flagged, over by 8,500 | Over budget, difference -8,500 | PASS |
| BM-07 | Overall overspending | Total 10,000; spend 12,000 | Overall overspend 2,000, savings 0 or negative flagged | overall overspend PKR 2,000 | PASS |
| BM-08 | Zero savings / all money allocated | Planned = total 100,000, spent 100,000 | Savings 0, unallocated 0 | savings 0, unallocated 0 | PASS |
| BM-09 | Planned amounts exceed budget | Planned 120,000 on 100,000 | Flagged as over-allocated (no crash) | over-allocated=True | PASS |
| BM-10 | Update / delete nonexistent expense | ID 'EXP-999' | NotFoundError for both | NotFoundError; NotFoundError | PASS |
| BM-11 | Duplicate and negative/non-numeric expenses | Same ID twice; -50; 'abc' | DuplicateError; ValidationError; ValidationError | DuplicateError; ValidationError; ValidationError | PASS |
| BM-12 | No expense records | Budget with zero expenses | Actual 0, savings = total available | actual 0, savings 100,000 | PASS |
| FP-01 | Budgets saved and reloaded | Create budget + expense, restart app | Same budget and expense after restart | 1 expense(s), actual 500 | PASS |
| FP-02 | Corrupted budgets.json handled | budgets.json = '{not json' | App starts with empty budgets and a warning | 0 budgets, 1 warning(s) | PASS |
| FP-03 | Missing / empty data files | Delete trips.json, empty budgets.json | App starts normally with empty records | 0 trips, 0 budgets | PASS |
| PDF-01 | PDF refused before confirmation | Generate trip PDF for an unconfirmed draft | NotConfirmedError, no file created | NotConfirmedError | PASS |
| PDF-02 | Trip PDF contents, footer on every page | Confirmed 30-day trip (multi-page) | Every page shows GitHub, email, report ID and page number | 6 pages; footer on all: True | PASS |
| PDF-03 | PDF figures match application calculation | Murree reference trip | PDF shows PKR 106,480 and PKR 26,620 | PKR 106,480 and PKR 26,620 present: True | PASS |
| PDF-04 | Missing reports folder is created; no overwrite | Generate two PDFs in the same second | Folder created, two distinct files | True (2 distinct files) | PASS |
| PDF-05 | Monthly budget PDF after confirmation | Confirmed Home & Kitchen budget | PDF contains report title, budget type and remaining balance | all present | PASS |

## 30. Pytest Execution Instructions

```bash
pip install -r requirements.txt
python -m pytest                      # run everything (quiet by default, see pytest.ini)
python -m pytest -v                   # verbose, one line per test
python -m pytest tests/test_trip_calculator.py          # one module
python -m pytest -k "boundary or exact"                 # tests matching a keyword
python -m pytest -rA                  # summary of every test outcome
```

Raw output of the final run is saved in `docs/sample_outputs/pytest_full.txt`.

## 31. PDF Report Samples

Reports are written to `reports/` only **after** the trip plan or monthly budget is confirmed. Each has a unique ID (e.g. `TRIPRPT-20261130-072430-7C7B35`), a unique filename (existing files are never overwritten), PKR tables, page numbers and the developer footer on every page.

* Trip PDF: Smart Life Planner heading, Pakistan Trip Plan title, date, report ID, trip details, preferences, cost table, budget summary, feasibility status, day-wise itinerary.
* Monthly PDF: Monthly Financial Report title, month, type, planned/actual/difference per category, totals, remaining balance, savings and %, overspending categories, unallocated amount.

Samples: [`docs/sample_reports/sample_trip_report.pdf`](docs/sample_reports/sample_trip_report.pdf) and [`docs/sample_reports/sample_budget_report.pdf`](docs/sample_reports/sample_budget_report.pdf). In the web dashboard use *Trip PDF Reports* / *Monthly PDF Reports*; in the console use the trip menu option 6 or budget menu option 9.

## 32. JSON Data Persistence

| File | Contents |
|---|---|
| `data/destinations.json` | Destination costs, assumptions, disclaimer, departure-city factors |
| `data/trips.json` | Confirmed trip plans |
| `data/budgets.json` | Monthly budgets with categories and expenses |
| `data/reports.json` | References to generated reports (created at runtime, git-ignored) |
| `config/developer.json` | Developer information |

* Everything is loaded when the app starts; missing or empty files start as empty records.
* Writes are **atomic** (temporary file then replace), so a crash cannot leave a half-written file.
* An **invalid JSON** file is copied to `<name>.corrupt-<timestamp>.json`, a warning is shown, and the app starts with empty data instead of crashing. Individual invalid records are ignored with a warning.
* A missing `reports/` folder is created when needed.
* `data/trips.json` and `data/budgets.json` in the repository are empty samples; your own records are private, so avoid committing them.

## 33. Developer Configuration

`config/developer.json`:

```json
{
    "developer_name": "Muhammad Arslan",
    "github_username": "muhammadarslan61029",
    "email": "muhammadarslan0738@gmail.com"
}
```

The **GitHub username is still the template value** - it must be your real username, and it has not been invented. Set it with one command (validates it and updates the config, this README and the HTML preview):

```bash
python scripts/set_github_username.py your-real-username
python scripts/capture_screenshots.py     # optional: refresh sample PDFs/screenshots with your username
```

Until it is set the app shows a warning on start-up. The developer name, GitHub username and email appear in the footer of **every PDF page**, on the Developer Information screen, in this README and in the HTML preview. Never put passwords, API keys or private credentials in this file.

## 34. Author Information

* **Author:** Muhammad Arslan
* **GitHub Username:** muhammadarslan61029
* **Email:** muhammadarslan0738@gmail.com

## 35. Future Improvements

* Live price data or a user-editable price profile per season.
* Import bank statements (CSV) into the expense list.
* Charts over several months and budget templates.
* Export to Excel and share trip plans.
* User accounts and a database (for example SQLite) instead of JSON files.
* A native desktop GUI (for example CustomTkinter) on top of the same service classes.

## 36. Project Conclusion

Smart Life Planner shows how a small, well-structured Python program can calculate, validate, compare, recommend, save and report. The same tested calculation classes power the console, the web dashboard, the JSON files and the PDFs, alternatives are always re-priced rather than guessed, confirmation protects saved plans, and 453 automated tests (including exact-budget and PKR 1 boundaries) back the results.
