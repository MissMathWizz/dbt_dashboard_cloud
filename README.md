# 💸 mx-personal-finance

A personal finance analytics project built with dbt + DuckDB.  
Transforms your raw `mx_accounting.csv` into clean models and queryable metrics.

---

## Project structure

```
mx-personal-finance/
├── seeds/
│   ├── mx_accounting.csv       ← your raw personal expense CSV
│   └── properties.yml          ← column type definitions
├── models/
│   ├── staging/
│   │   ├── stg_transactions.sql  ← clean, typed, deduplicated transactions
│   │   └── stg_transactions.yml  ← tests + column docs
│   └── marts/
│       ├── fct_expenses.sql      ← adds super_category bucket
│       └── fct_expenses.yml      ← semantic models + metrics + saved queries
├── dbt_project.yml
├── packages.yml
└── profiles.yml
```

---

## Setup

```powershell
# 1. Create + activate virtualenv
python -m venv .env
.\.env\Scripts\Activate.ps1

# 2. Install dbt with DuckDB adapter
pip install dbt-duckdb

# 3. Install dbt packages
Set-Location "c:\Users\a948417\OneDrive - ATOS\agent_learning\mx-personal-finance"
dbt deps --profiles-dir .

# 4. Verify everything is wired up
dbt debug --profiles-dir .
```

---

## Run the full pipeline

```powershell
# Load CSV into DuckDB
dbt seed --profiles-dir .

# Build staging + mart models + run tests
dbt build --profiles-dir .
```

---

## Build individual models

```powershell
# Staging only
dbt build --select stg_transactions --profiles-dir .

# Mart only (and its ancestor stg_transactions)
dbt build --select +fct_expenses --profiles-dir .
```

---

## Run tests only

```powershell
dbt test --profiles-dir .
```

---

## Metrics available

| Metric                 | What it answers                              |
|------------------------|----------------------------------------------|
| `total_spend`          | How much did I spend in total?               |
| `base_spend`           | Spend before tips                            |
| `total_tips`           | How much did I tip in total?                 |
| `transaction_count`    | How many transactions?                       |
| `eatout_spend`         | How much on restaurants/eating out?          |
| `grocery_spend`        | How much on groceries and food?              |
| `transport_spend`      | How much on Didi/metro/bus?                  |
| `housing_spend`        | Rent + cleaning costs                        |
| `health_spend`         | Vaccines, medicine, supplements              |
| `avg_transaction`      | Average spend per purchase                   |

---

## Saved queries (pre-built analytics)

| Query                      | What it gives you                              |
|----------------------------|------------------------------------------------|
| `monthly_spend_by_category`| Month × super_category spend breakdown         |
| `spend_by_store`           | Top stores by total spend                      |
| `payment_method_breakdown` | How you're using each card                     |
| `weekly_spend_trend`       | Weekly spend over time                         |

---

## Super categories

Your raw `Cat` values are mapped into these buckets:

| Super Category              | Raw Cat examples                              |
|-----------------------------|-----------------------------------------------|
| Dining Out                  | Eatout, Helado                                |
| Groceries & Food            | Protein, F&V, Starch, Craving, Food, Spicies  |
| Personal Care & Clothing    | Clothing, 洗漱, Beauty, Relax, Supplement     |
| Transportation              | transportation, Didi                          |
| Services & Subscriptions    | Service, subscription, Top up                 |
| Housing                     | Rent, cleaning                                |
| Health                      | Health                                        |
| Entertainment & Other       | Entertainment, Activity                       |
| Education                   | education                                     |
| Other                       | everything else                               |
