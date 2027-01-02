# import duckdb

# # file_path = r"C:/Users/adars/Downloads/45-21dte-staddle/market_data/options/underlying=NIFTY/year=2019/month=11/part.parquet"
# file_path = r"C:/Users/adars/Downloads/45-21dte-staddle/strangle/ex_NIFTY/2026_09.parquet"

# # 1. Print column names and data types (DESCRIBE)
# print("--- SCHEMA ---")
# schema_df = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{file_path}')").df()
# print(schema_df.to_string(index=False))

# # 2. Print the first 5 rows to verify data formatting
# print("\n--- SAMPLE ROWS ---")
# sample_df = duckdb.sql(f"SELECT * FROM read_parquet('{file_path}') LIMIT 5").df()
# print(sample_df.to_string(index=False))

import duckdb

file_path = r"C:/Users/adars/Downloads/45-21dte-staddle/strangle/byexp_NIFTY/expiry=2026-09-29/data_0.parquet"

# CSV output path
csv_path = r"C:/Users/adars/Downloads/45-21dte-staddle/strangle/byexp_NIFTY/expiry=2026-09-29/data_0.csv"

# 1. Print column names and data types
print("--- SCHEMA ---")

schema_df = duckdb.sql(
    f"DESCRIBE SELECT * FROM read_parquet('{file_path}')"
).df()

print(schema_df.to_string(index=False))


# 2. Print the first 5 rows
print("\n--- SAMPLE ROWS ---")

sample_df = duckdb.sql(
    f"SELECT * FROM read_parquet('{file_path}') LIMIT 5"
).df()

print(sample_df.to_string(index=False))


# 3. Export the entire Parquet file into CSV
print("\n--- EXPORTING CSV ---")

duckdb.sql(f"""
    COPY (
        SELECT *
        FROM read_parquet('{file_path}')
    )
    TO '{csv_path}'
    (HEADER, DELIMITER ',');
""")

print(f"CSV successfully exported to: {csv_path}")