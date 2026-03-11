import duckdb
conn = duckdb.connect("mx_personal_finance.duckdb", read_only=True)
conn.execute("COPY fct_expenses TO 'fct_expenses.parquet' (FORMAT PARQUET)")
conn.close()
print("exported")
