# NovaMart Retail Sales and Inventory Data Warehouse

NovaMart is a retail data engineering project that moves store and online order data from a transactional MySQL database into a warehouse for reporting. Its first release covers sales and customer analytics. The pipeline uses reproducible synthetic data, object-oriented Python ETL, and MySQL SQL reports.

**Project status** · The operational schema has been created in MySQL Workbench. The warehouse, data generator, ETL, and reports are planned. The setup below lists their intended entry points.

## Architecture

```mermaid
flowchart LR
    A["Seeded synthetic retail data"] --> B["novamart_oltp<br/>Normalized MySQL source"]
    B --> C["Python ETL<br/>Clean, deduplicate, map keys"]
    C --> D["novamart_dw<br/>Sales star schema"]
    D --> E["MySQL Workbench<br/>Analytical reports"]
```

The source models customers, categories, products, stores, orders, and order items. The warehouse stores **one fact row per source order item**, linked to Date, Customer, Product, and Store dimensions. The fact also retains the source order ID so reports can count distinct orders and calculate average order value correctly.

The generator targets 1,000 orders over 18 months and 1,500–3,000 order items. It injects missing emails, duplicate customers, inconsistent names, and negative discounts to exercise the cleaning rules. The initial design uses customer SCD Type 1 to update tracked attributes while preserving warehouse keys.

## Reports

| Report | Business question |
| --- | --- |
| Monthly revenue growth | How did total revenue change from the previous calendar month? |
| Top products by region and category | Which products rank in the top three by units sold? |
| Customer spend tiers | Which active customers fall into the Gold, Silver, and Bronze spending tiers? |
| Weekend vs. weekday | How do order count, units sold, and average order value compare? |

## Local setup

### 1. Clone the repository

Install Git, Python 3, MySQL Server 8.0, and MySQL Workbench. Use the Python version documented once dependency verification is complete.

On the GitHub repository page, select **Code** and copy the HTTPS clone URL. In PowerShell, replace the placeholder with that URL.

```powershell
git clone "<paste the HTTPS clone URL here>" novamart-dw-pipeline
Set-Location novamart-dw-pipeline
git --version
python --version
```

### 2. Configure the database connection

In MySQL Workbench, connect to your development server and run `SELECT VERSION();` to confirm that it responds. Copy the environment template once.

```powershell
Copy-Item .env.example .env
```

| Variable | Value |
| --- | --- |
| `DB_HOST` | MySQL hostname. Use `127.0.0.1` for a local server. |
| `DB_PORT` | MySQL port. The template uses `3306`. |
| `DB_USER` | Your MySQL development user. Replace the example username if needed. |
| `DB_PASSWORD` | The password for that MySQL user. |

Use an account with permissions to read the source, seed its tables, and read and write the warehouse. Run the schema scripts with an account authorized to create databases and tables. Keep credentials in the ignored `.env` file and share the placeholder template through Git.

### 3. Install dependencies once requirements.txt is available

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The commands use the virtual environment's Python directly, so PowerShell activation is optional.

### 4. Build the schemas and run the pipeline once the implementation is available

1. Open [the OLTP schema script](sql/oltp/01_oltp_schema.sql) in MySQL Workbench and execute it once to create `novamart_oltp`. If it already exists, run [the read-only OLTP verification script](sql/oltp/verify_oltp.sql) instead.
2. Execute `sql/olap/02_dw_schema.sql` to create `novamart_dw` once the warehouse script is available.
3. From the repository root, generate the source data and run the ETL in that order.

   ```powershell
   .\.venv\Scripts\python.exe scripts/generate_data.py
   .\.venv\Scripts\python.exe -m src.main
   ```

4. Open `sql/olap/03_analytics_queries.sql` in Workbench. Execute each report against `novamart_dw`.

### 5. Verify the run

- Confirm that the source has 1,000 orders, 1,500–3,000 order items, and examples of all four anomaly types.
- Check the ETL log for rows extracted, cleaned, and loaded, plus errors and runtime.
- Reconcile warehouse fact rows with accepted source order items. On an unchanged source, rerunning only the ETL should preserve fact counts and revenue totals.
- Check that all four reports return results. For the weekend report, verify manually that a two-line order counts as one order.

| Symptom | What to check |
| --- | --- |
| Connection refused | Ensure MySQL is running and the host and port in `.env` match the Workbench connection. |
| Access denied | Check the MySQL username, password, and schema permissions. |
| Unknown database or missing table | Run both schema scripts in order against the same server configured in `.env`. |
| Python cannot import a dependency | Install the pinned requirements with the same virtual environment interpreter used to run the scripts. |

## Repository layout

The following layout includes planned files as well as the current setup files.

```text
docs/
  oltp_eer_diagram.png     Workbench operational model export
  dw_star_schema.png      Workbench dimensional model export
scripts/
  generate_data.py        Reproducible synthetic data
sql/
  oltp/
    01_oltp_schema.sql    Create the operational database
    verify_oltp.sql       Show its tables and constraints
  olap/
    02_dw_schema.sql      Create the warehouse (planned)
    03_analytics_queries.sql  Run the business reports (planned)
src/
  __init__.py
  db_manager.py           Connections and transactions
  base_etl.py             Abstract ETL interface
  dimension_etl.py        Dimension cleaning and loading
  fact_etl.py             Sales transformations and loading
  main.py                 Pipeline entry point
.env.example
.gitignore
requirements.txt
README.md
```

## Contributing

Create a descriptive feature branch from `develop`. Open a pull request back into `develop` with the requirement covered, how you verified the change, and the results. For team work, get at least one peer approval. Release through a PR from `develop` into protected `main`.

```powershell
git switch develop
git pull --ff-only
git switch -c feature/er-modeling
# Commit your reviewed changes, then push the feature branch.
git push -u origin feature/er-modeling
```

Keep runtime logs, virtual environments, and credentials out of Git. For the final submission, provide the repository link and a sanitized sample log from a successful end-to-end run.
