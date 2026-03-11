# Work In Progress

## Known Issues

### ❌ Save & Rebuild fails with DuckDB file lock error

**Error:**
```
IO Error: Cannot open file "mx_personal_finance.duckdb": The process cannot access
the file because it is being used by another process.
```

**Root cause:**
DuckDB on Windows does not allow multiple processes to access the same `.duckdb` file
simultaneously. When Streamlit is running, it holds a lock, and `dbt build` (which needs
write access) cannot open it.

**Manual workaround (guaranteed to work):**
1. Stop the dashboard (`Ctrl+C` in the terminal running Streamlit)
2. Run in PowerShell:
   ```powershell
   dbt build --profiles-dir .
   python export_parquet.py
   ```
3. Restart the dashboard:
   ```powershell
   python -m streamlit run dashboard.py
   ```

**Possible permanent fixes to explore:**
- Run `dbt build` + `export_parquet.py` as a single subprocess that fully exits before
  Streamlit reads the parquet file
- Use a file-watcher approach: dashboard watches parquet modification time and auto-reloads
- Move to MotherDuck (cloud DuckDB) which supports concurrent access

---

## What's Working

- Dashboard loads charts from parquet (no DuckDB lock during normal browsing)
- Sidebar filters (month, category) update all charts instantly in pandas
- Transactions edit table with 4 filters (search, CAT, month, card)
- CSV edits are saved correctly back to `seeds/mx_accounting.csv`
- Sunburst chart drills into CAT then sub-category
