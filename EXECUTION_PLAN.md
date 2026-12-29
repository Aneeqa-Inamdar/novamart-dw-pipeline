# NovaMart execution plan

## Current checkpoint

| Item | State |
|---|---|
| Assignment brief and previous Greenfield submission reviewed | Complete |
| Local repository preparation | In progress. Initial README, ignore rules, and environment template drafted |
| Active phase | 0 — Repository and local setup |
| Next action | Confirm the GitHub owner and evaluator access, then create `novamart-dw-pipeline` with an initial README and `main` branch |
| Open PR, blocker, latest verified run | No PR yet. Git 2.55.0 and Python 3.14.7 respond locally. MySQL Server 8.0 and Workbench 8.0 CE are installed. MySQL connectivity and Python dependency installation still need verification |

Mark a phase **Complete** after its exit checks pass and its changes are merged. Use **In progress**, **In review**, or **Blocked** before then. At the end of each session, update this checkpoint with the active phase, last passing command or Workbench check, open PR, blocker if any, and the next unfinished action. Link real evidence next to completed phases.

## Milestones and dependencies

| Phase | Scope | Rubric | Status | Evidence |
|---|---|---:|---|---|
| 0 | Repository, branch protections, developer setup | 15% with phase 6 | In progress | README, ignore rules, and environment template |
| 1 | OLTP model and reproducible source data | 15% | Not started | — |
| 2 | Warehouse model and calendar | 20% | Not started | — |
| 3 | Python ETL and data quality | 30% | Not started | — |
| 4 | Analytical SQL | 20% | Not started | — |
| 5 | Rehearsal, performance and usability | Across rubric | Not started | — |
| 6 | Final PR and submission | 15% with phase 0 | Not started | — |

Build in order. Once both schema contracts are stable, ETL class implementation and SQL report fixtures can proceed in parallel. The first integration milestone is a single order with two lines. Scale to the full dataset only after that path reconciles.

## Phase 0 — GitHub and local setup

- [ ] Create the repository with a README and confirm its owner, visibility, and evaluator access. Check that the chosen GitHub plan supports branch protection at that visibility.
- [ ] Create `develop` from `main`. Require PRs to merge into `main` and enforce protection for administrators. Use PRs for all merges into `develop`, with one peer approval when working as a team.
- [ ] Verify Git, Python, MySQL Server, and MySQL Workbench locally. Record the versions used in the README. Connect to MySQL in Workbench and run `SELECT VERSION();`.
- [ ] Clone the new repo into a clean directory. From `develop`, create `feature/project-setup`. If using the current NovaMart folder for the repo, preserve this execution plan and avoid cloning over it.
- [ ] Commit `.gitignore` excluding `.env`, virtual environments, Python caches, and `*.log`. Add `.env.example` with placeholder connection settings and pin the Python dependencies in `requirements.txt` after verifying installation inside a clean virtual environment.
- [ ] Add a README with prerequisites, intended run order, and branch workflow. Record one GitHub issue per implementation phase with its exit checks. Assign an owner and link the PR when work starts.
- [ ] Merge the first PR into `develop`. Verify from GitHub that it has the intended base and review settings. Confirm `git check-ignore .env scratch.log` reports both paths.

**Git routine.** Start with `git switch develop` and `git pull --ff-only`. Create a descriptive feature branch, commit focused changes, inspect the staged diff, push the branch, and open a PR to `develop`. Include requirements covered, checks run, results, and setup changes. Keep the release PR from `develop` to `main`. The old Greenfield archive contains an `.env` and its own Git history. Use its tests and README as references, and start NovaMart with fresh files and history.

## Phase 1 — OLTP and synthetic data

**Branches** `feature/er-modeling` and `feature/synthetic-data`

- [ ] Model Customers, Products, Categories, Stores, Orders, and Order_Items in Workbench. Show primary keys, foreign keys, optionality, and cardinality. Orders and Products connect through Order_Items. Document the 3NF choices and use constraints for valid quantities, prices, and relationships.
- [ ] Decide how the source admits the required dirty records. Proposed approach is nullable email, duplicate customer identities under different IDs, and negative discounts permitted at ingestion. Preserve the other relational constraints and explain the exceptions.
- [ ] Forward-engineer `novamart_oltp`. Commit reproducible DDL as `sql/01_oltp_schema.sql` and export `docs/oltp_eer_diagram.png`.
- [ ] Build `scripts/generate_data.py` using Faker and fixed random seeds, a fixed date range, environment credentials, and batched parameterized inserts. Insert categories, stores, products, customers, orders, then lines. Make repeated seed behavior explicit so a rerun cannot silently double the dataset.
- [ ] Generate 6–10 categories, 10–15 stores across North, South, East and West, 50–100 products, 200–300 customer rows, 1,000 orders, and 1,500–3,000 order lines. Cover 18 months, weekdays and weekends, and Flagship, Express and Online store types. Keep 1–5 lines per order and positive quantities.
- [ ] Check approximately 8% missing emails, 10% casing or whitespace noise in names, 3% duplicate customers, and 2% negative line discounts. Ensure duplicate fixtures have matching normalized names and valid emails under different IDs. Include an order for a duplicate ID to exercise the key mapping.

**Exit check.** Run the DDL and generator against an empty development database. Save counts, earliest and latest order dates, anomaly counts, and orphan checks in the PR. Open the exported diagram at normal size and check that keys and cardinalities are readable.

## Phase 2 — Warehouse and calendar

**Branch** `feature/star-schema`

- [ ] Model `novamart_dw` in Workbench. Create Fact_Sales and Dim_Date, Dim_Customer, Dim_Product and Dim_Store. Commit `sql/02_dw_schema.sql` and `docs/dw_star_schema.png`.
- [ ] Define sales grain as one row per source order item. Use a warehouse surrogate fact key and a unique source line identifier for retry-safe loads. Carry the source order ID for distinct order counts. Index all dimension foreign keys and use fixed-precision decimal columns for money.
- [ ] Include category details in Dim_Product and location, region, manager, and type in Dim_Store. Choose SCD Type 1 for the initial release. Use stable customer identity and update tracked attributes in place while preserving the surrogate key.
- [ ] Populate Dim_Date before loading facts. Use integer YYYYMMDD keys and cover every day in the fixture range. Include full date, day, month, quarter, year, and weekend flag.
- [ ] Document the discount unit. Proposed convention is total discount per line, so line revenue is quantity × unit price minus the cleaned line discount. Confirm the source generator, ETL, and queries follow that convention.

**Exit check.** Recreate the warehouse from the committed DDL. Verify calendar coverage, weekend flags, foreign keys and indexes. Use the diagram and README to confirm the fact grain, money units, and SCD behavior.

## Phase 3 — Python ETL

**Branches** `feature/database-manager` and `feature/python-etl`

- [ ] Create `src/base_etl.py` with abstract `extract()`, `transform()`, and `load()` methods. Implement CustomerETL, ProductETL, and StoreETL in `src/dimension_etl.py`, and SalesETL in `src/fact_etl.py`.
- [ ] Implement `src/db_manager.py` with environment-backed configuration, pooled connections, safe cursor cleanup, commit and rollback handling, and parameterized statements. Raise meaningful custom database and transformation exceptions without logging credentials or customer details.
- [ ] Clean names and whitespace, detect missing email, and normalize valid identities. Merge duplicate identities deterministically and map **every** source customer ID to its canonical warehouse key. Keep unrelated customers with missing emails distinct. Update tracked attributes through the same SCD Type 1 path.
- [ ] Normalize negative discounts to zero and count the corrections. Derive revenue with decimal arithmetic. Resolve warehouse keys in batches and surface unresolved keys as failures. Load calendar and dimensions before sales.
- [ ] Orchestrate the run from `python -m src.main`. Return a failure exit code on error. Log stage durations, extracted and loaded counts, cleaning counts by rule, errors, and total runtime. Use stable keys and upserts so the same source data can be loaded twice without duplicating facts.
- [ ] Run a hand-checkable fixture first. Confirm that one order with two items yields two facts and one distinct order. Add a duplicate customer, an unrelated missing-email customer, and a negative discount to verify the transformations independently.
- [ ] Run at full size. Reconcile loaded fact count against accepted source lines, distinct orders against the source, and warehouse revenue against an independent calculation using the documented cleaning rules.
- [ ] Run again unchanged and compare fact counts and revenue. Modify one loyalty tier and verify the dimension key and fact links survive. Simulate a controlled database or transform failure in development, verify rollback for the failed load, then retry and reconcile.

**Exit check.** PR contains the fixture results, full-run reconciliation, repeat-run results, SCD evidence, and sanitized log excerpts. GitHub Actions with a fresh MySQL service is an optional way to repeat the same checks on future PRs.

## Phase 4 — Analytical SQL

**Branch** `feature/sql-analytics`. Put all four reports in `sql/03_analytics_queries.sql` and execute them in Workbench.

| Report | Implementation and acceptance check |
|---|---|
| Monthly revenue growth | Aggregate across all stores by calendar month and use `LAG()`. Use calendar months for the comparison, including months without sales. Return an undefined growth rate when no prior month exists or prior revenue is zero. Verify a known month pair manually. |
| Top regional performers | Aggregate units by region, category and product, then apply `DENSE_RANK()` in a CTE and return ranks 1–3. Explain how ties can return more than three products. Verify a tie and two separate regions. |
| Lifetime customer segmentation | Define an active customer as one with loaded sales for the assignment dataset. Use conditional aggregation and `CASE` for Gold, Silver and Bronze. Document the thresholds and check values exactly at the boundaries. Keep this spend classification distinct from the source loyalty tier. |
| Weekend vs. weekday | Join to Dim_Date and report distinct orders, total units, and revenue divided by distinct orders. Verify the result with a multi-line Saturday order and a weekday order. |

**Exit check.** Save representative outputs and the manual expected results in the PR. Inspect `EXPLAIN` for the report joins and document any verified performance changes.

## Phase 5 — Rehearsal and polish

- [ ] Ask a teammate to start from a clean clone with an empty database and follow only the README. For a solo submission, do this in a new folder and empty local database.
- [ ] Cover the complete sequence in the README. Verify prerequisites, virtual environment, pinned dependency installation, environment setup, DDL execution in Workbench, generator, ETL, validation, and analytics. Include expected output and the location of the log.
- [ ] Document useful fixes for an unavailable MySQL server, incorrect credentials, a missing schema, and missing date keys. Verify that normal failures give an actionable message and a nonzero exit code.
- [ ] Record the Python and MySQL versions, dataset size, ETL duration by stage, and report timings. Check that DB reads and writes are batched and investigate measured bottlenecks. Keep the core workflow easy to demo before considering any dashboard.
- [ ] Recheck tracked files and staged changes for secrets, raw logs, and local artifacts. Run the full validation sequence after fixing any rehearsal issue.

**Exit check.** A fresh clone completes generation, ETL, repeat-run reconciliation, and all four reports without undocumented setup. Capture a new, sanitized execution log from this run.

## Phase 6 — Submission

- [ ] Review the release PR from `develop` to `main`. Link evidence for the five rubric categories and verify the required files below are present and readable.
- [ ] Merge through the protected branch workflow, then confirm the final commit on `main` is the commit used for the final checks. Re-run from `main` before submission if it differs.
- [ ] Verify the evaluator can access the repository. Submit the GitHub URL and the sample successful ETL log separately, consistent with ignoring ordinary runtime logs in Git.

## Required repository files

```text
docs/oltp_eer_diagram.png
docs/dw_star_schema.png
scripts/generate_data.py
sql/01_oltp_schema.sql
sql/02_dw_schema.sql
sql/03_analytics_queries.sql
src/__init__.py
src/db_manager.py
src/base_etl.py
src/dimension_etl.py
src/fact_etl.py
src/main.py
.env.example
.gitignore
requirements.txt
README.md
```

Keep this plan in the repo as the handoff record. When resuming, read the checkpoint, open the active phase, and start with its first unchecked dependency. A phase with unchecked exit criteria stays open even if its code has merged.
