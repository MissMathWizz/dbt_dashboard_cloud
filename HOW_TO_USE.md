# mx-personal-finance — How to Use

## What is this?

A personal finance tracker built on **dbt + DuckDB** with a **Streamlit** dashboard.

- Your raw transactions live in `seeds/mx_accounting.csv`
- **dbt** cleans, categorises, and enriches them into a `fct_expenses` model
- The **dashboard** shows charts, lets you edit data, and includes an **AI chatbot** you can ask questions in plain English

---

## First-time setup (clone / fresh machine)

### 1 — Install Python packages

```powershell
pip install dbt-core dbt-duckdb streamlit plotly pandas pyarrow
```

### 2 — Install dbt packages (inside the project folder)

```powershell
cd mx-personal-finance
dbt deps --profiles-dir .
```

### 3 — Build the project & export data

```powershell
dbt build --profiles-dir .
python export_parquet.py
```

This seeds your CSV into DuckDB, runs all models and tests, and exports `fct_expenses.parquet` which the dashboard reads.

---

## One-time PATH setup (every new PowerShell session)

dbt is installed but not on the system PATH, so you need to add it manually each session:

```powershell
$env:PATH += ";C:\Users\a948417\AppData\Local\Packages\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\LocalCache\local-packages\Python313\Scripts"
cd "C:\Users\a948417\OneDrive - ATOS\agent_learning\mx-personal-finance"
```

> **Tip:** To avoid doing this every time, add that Scripts path to your system PATH permanently via:
> Settings → System → About → Advanced system settings → Environment Variables → Path → New

---

## Launching the dashboard

Open a PowerShell terminal, run the PATH setup above, then:

```powershell
python -m streamlit run dashboard.py
```

Open **http://localhost:8501** in your browser.

---

## What the dashboard shows

- **KPI cards** — total spend, number of transactions, average per transaction
- **Monthly Spend bar chart** — spend over time
- **CAT → Sub-category sunburst** — click any segment to zoom in; switch to a specific CAT in the sidebar to see a breakdown bar chart
- **Top 10 Stores** — horizontal bar chart
- **Payment Methods** — spend by card/cash
- **Sidebar filters** — filter by month and/or category; all charts update instantly

---

## 🤖 AI Chatbot

Scroll to the bottom of the dashboard. There is a **Chat with your finances** panel.

### Built-in analyser (no setup needed)

Just type and press Enter. Example questions:

| Question | What it does |
|---|---|
| *How much did I spend in January?* | Filters by month, sums total |
| *What's my biggest spending category?* | Ranks categories by spend |
| *Show me my top 5 most expensive transactions* | Lists biggest tickets |
| *How many times did I go to Walmart?* | Counts matching transactions |
| *Compare my monthly spending* | Shows month-by-month table |
| *Average spend on food?* | Calculates avg per transaction |
| *How did I pay in February?* | Breaks down by payment method |

You can combine filters: *How much did I spend on groceries in February?*

### OpenAI (optional — richer, conversational answers)

1. Get an API key from [platform.openai.com](https://platform.openai.com)
2. Paste it in the **🤖 AI Chat** box in the sidebar (`sk-…`)
3. The chatbot will use `gpt-4o-mini` and remember conversation context

Leave the key blank to use the built-in analyser. To clear the chat history, click **🗑️ Clear chat history** in the sidebar.

---

## Editing your data

Scroll to the bottom of the dashboard. There is an **✏️ Transactions** section with 4 filters:

| Filter | What it does |
|---|---|
| Search | Free text across item, store, note |
| CAT | Filter by raw category (Eatout, Protein, etc.) |
| Month | Filter by month |
| Card | Filter by payment card |

1. Use the filters to narrow down to the rows you want
2. Click any cell to edit it directly
3. Click **💾 Save & Rebuild**
4. Wait for the success message, then **refresh the browser**

> **Known issue:** If Save & Rebuild fails with a DuckDB file lock error, see `WIP.md` for the manual workaround.

---

## Adding new transactions

**Option A — directly in the dashboard:**
Scroll to the Transactions section, click the `+` row at the bottom of the table, fill in the cells, then Save & Rebuild.

**Option B — edit the CSV directly:**
1. Open `seeds/mx_accounting.csv` and add rows
2. Run in PowerShell:
```powershell
dbt build --profiles-dir .
python export_parquet.py
```
3. Refresh the browser

---

## Manual dbt commands

```powershell
# Rebuild everything from CSV
dbt build --profiles-dir .

# Re-export parquet so dashboard reflects changes
python export_parquet.py

# Ad-hoc SQL query
dbt show --profiles-dir . --inline "select super_category, round(sum(total_amount),2) as spend from main.fct_expenses group by 1 order by 2 desc"

# Open interactive docs site
dbt docs generate --profiles-dir .
dbt docs serve --profiles-dir .
```

---

## Useful ad-hoc queries

**Monthly spend:**
```powershell
dbt show --profiles-dir . --inline "select month_start, round(sum(total_amount),2) as spend, count(*) as transactions from main.fct_expenses group by 1 order by 1"
```

**By category:**
```powershell
dbt show --profiles-dir . --inline "select super_category, round(sum(total_amount),2) as spend from main.fct_expenses group by 1 order by 2 desc"
```

**Top stores:**
```powershell
dbt show --profiles-dir . --inline "select store, round(sum(total_amount),2) as spend from main.fct_expenses group by 1 order by 2 desc limit 10"
```

**Specific month (e.g. February):**
```powershell
dbt show --profiles-dir . --inline "select super_category, round(sum(total_amount),2) as spend from main.fct_expenses where month_start = '2026-02-01' group by 1 order by 2 desc"
```
