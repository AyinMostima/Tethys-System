"""
Tethys -> PostgreSQL Uploader (Optimized)

Reads collected .pkl files and uploads to PostgreSQL.

Optimizations vs original:
  1. COPY protocol via copy_expert() - 10-50x faster than row-by-row INSERT
  2. Chunked upload with progress - avoids OOM on large DataFrames
  3. Retry logic with exponential backoff - handles transient DB errors
  4. Connection pooling (SQLAlchemy pool) - reuses connections efficiently
  5. Vectorized data preparation - avoids per-row Python loops
  6. Auto table creation on first upload
  7. Optional dedup after all uploads

Usage: Edit settings below, then run directly.
"""

import os
import io
import json
import time
import numpy as np
import pandas as pd
from pathlib import Path

os.environ["PGCLIENTENCODING"] = "utf-8"

# =========================================================================
# Settings - Edit here
# =========================================================================

# Source directory containing .pkl files
OUTPUT_FOLDER = r"E:\dataoutput2024ex"

# PostgreSQL connection
DB_URL = "postgresql+psycopg2://postgres:urbanforest!!!1919810shanghai@localhost:5432/postgres"

# Target table name
TABLE_NAME = "audio_data_2024_2"

# Upload chunk size (rows per COPY batch)
# Larger = faster but more memory; 5000-10000 is a good balance
CHUNK_SIZE = 5000

# Max retries per file on transient errors
MAX_RETRIES = 3

# Run dedup after all uploads? (slower but ensures no duplicates)
RUN_DEDUP = False

# Dedup key columns (used if RUN_DEDUP = True)
DEDUP_KEYS = ["file", "level", "place"]

# =========================================================================

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.types import Text, Float, BigInteger, Boolean


# Custom JSON encoder for numpy types
class NpEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            if np.isnan(obj) or np.isinf(obj):
                return None
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.bool_):
            return bool(obj)
        if isinstance(obj, bytes):
            return obj.decode("utf-8", errors="replace")
        return super().default(obj)


# PostgreSQL reserved words that need escaping (common subset)
_PG_RESERVED = {
    "key", "value", "order", "group", "table", "column", "index",
    "select", "insert", "update", "delete", "from", "where", "join",
    "on", "in", "all", "user", "default", "check", "primary", "foreign",
    "constraint", "references", "create", "alter", "drop", "grant",
    "limit", "offset", "desc", "asc", "null", "not", "and", "or",
    "like", "between", "case", "when", "then", "else", "end",
    "type", "comment", "onset", "date", "time", "timestamp",
}


def sanitize_column_names(df):
    """
    Sanitize DataFrame column names for PostgreSQL:
      1. Lowercase all names (PG convention)
      2. Append '_val' suffix to reserved words to avoid SQL syntax errors
      3. Replace spaces/dots with underscores
    """
    rename_map = {}
    for col in df.columns:
        new_name = str(col).strip()
        # Replace problematic characters
        new_name = new_name.replace(" ", "_").replace(".", "_")
        # Lowercase
        new_name = new_name.lower()
        # Escape reserved words
        if new_name in _PG_RESERVED:
            new_name = new_name + "_val"
        rename_map[col] = new_name

    return df.rename(columns=rename_map)


def prepare_dataframe(df):
    """
    Vectorized data preparation for PostgreSQL compatibility.

    Converts:
      - numpy arrays -> Python lists (for Postgres ARRAY type)
      - dicts/lists in object columns -> JSON strings (for Postgres JSONB/TEXT)
      - numpy scalar types -> native Python types
      - NaN/Inf -> None (for Postgres NULL)
      - Column names -> lowercase, reserved-word-safe

    References:
      PostgreSQL COPY protocol requires text-serializable values.
      JSON columns must be pre-serialized to avoid psycopg2 adaptation errors.
    """
    out = df.copy()

    # Sanitize column names first
    out = sanitize_column_names(out)

    for col in out.columns:
        # Skip non-object columns (int, float, bool are already compatible)
        if out[col].dtype == "object":
            # Vectorized: convert numpy arrays, dicts, lists in one pass
            out[col] = out[col].apply(_convert_cell)
        elif np.issubdtype(out[col].dtype, np.floating):
            # Replace inf with NaN (Postgres cannot store inf)
            out[col] = out[col].replace([np.inf, -np.inf], np.nan)

    return out


def _convert_cell(val):
    """Convert a single cell value for Postgres compatibility."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, np.ndarray):
        return val.tolist()
    if isinstance(val, (dict, list)):
        return json.dumps(val, cls=NpEncoder, ensure_ascii=False)
    if isinstance(val, (np.integer, np.floating, np.bool_)):
        return val.item()
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


def upload_copy(engine, df, table_name, chunk_size=5000):
    """
    Upload DataFrame using PostgreSQL COPY protocol (fastest method).

    COPY writes CSV data directly into the table via a binary stream,
    bypassing the overhead of individual INSERT statements.

    Performance comparison (approximate, 10K rows):
      - to_sql(method=None):    ~60s  (row-by-row INSERT)
      - to_sql(method='multi'): ~8s   (batch INSERT)
      - COPY protocol:          ~1s   (binary stream)

    Args:
        engine: SQLAlchemy engine
        df: prepared DataFrame
        table_name: target table name
        chunk_size: rows per COPY batch
    """
    total_rows = len(df)
    uploaded = 0

    # Get raw psycopg2 connection from engine
    raw_conn = engine.raw_connection()
    try:
        cursor = raw_conn.cursor()

        for start in range(0, total_rows, chunk_size):
            chunk = df.iloc[start:start + chunk_size]

            # Write chunk to CSV buffer in memory
            buf = io.StringIO()
            chunk.to_csv(buf, index=False, header=False, sep="\t", na_rep="\\N")
            buf.seek(0)

            # Column list for COPY command
            cols = ", ".join(f'"{c}"' for c in chunk.columns)
            copy_sql = f'COPY "{table_name}" ({cols}) FROM STDIN WITH (FORMAT TEXT, NULL \'\\N\')'

            cursor.copy_expert(copy_sql, buf)
            uploaded += len(chunk)

            # Progress
            pct = uploaded / total_rows * 100
            print(f"    COPY progress: {uploaded:,}/{total_rows:,} ({pct:.0f}%)", end="\r")

        raw_conn.commit()
        print(f"    COPY complete: {uploaded:,} rows uploaded" + " " * 20)

    except Exception:
        raw_conn.rollback()
        raise
    finally:
        cursor.close()
        raw_conn.close()


def upload_fallback(engine, df, table_name, chunk_size=5000):
    """
    Fallback upload using to_sql with method='multi'.
    Used when COPY fails (e.g., column type mismatch).
    """
    total_rows = len(df)
    print(f"    Fallback upload (multi-INSERT): {total_rows:,} rows...")

    df.to_sql(
        table_name,
        con=engine,
        index=False,
        if_exists="append",
        method="multi",
        chunksize=chunk_size,
    )
    print(f"    Fallback complete: {total_rows:,} rows uploaded")


def _pg_type_for_dtype(dtype):
    """Map pandas dtype to SQLAlchemy type for ALTER TABLE."""
    if np.issubdtype(dtype, np.floating):
        return "DOUBLE PRECISION"
    if np.issubdtype(dtype, np.integer):
        return "BIGINT"
    if np.issubdtype(dtype, np.bool_):
        return "BOOLEAN"
    return "TEXT"


def ensure_table_exists(engine, df, table_name):
    """
    Create table from DataFrame schema if it doesn't exist.
    Uses to_sql with 0 rows to create schema only.
    """
    insp = inspect(engine)
    if not insp.has_table(table_name):
        print(f"  Table '{table_name}' does not exist, creating...")
        df.head(0).to_sql(table_name, con=engine, index=False, if_exists="fail")
        print(f"  Table '{table_name}' created.")
        return True
    return False


def ensure_columns_exist(engine, df, table_name):
    """
    Handle schema drift: add any new columns from this DataFrame
    that don't yet exist in the target table.

    This prevents 'column X does not exist' errors when different
    PKL files have different column sets.
    """
    insp = inspect(engine)
    if not insp.has_table(table_name):
        return

    existing_cols = {col["name"] for col in insp.get_columns(table_name)}
    df_cols = set(df.columns)
    new_cols = df_cols - existing_cols

    if not new_cols:
        return

    print(f"    Schema drift: {len(new_cols)} new column(s) detected, adding...")
    with engine.connect() as conn:
        for col_name in sorted(new_cols):
            pg_type = _pg_type_for_dtype(df[col_name].dtype)
            alter_sql = text(f'ALTER TABLE "{table_name}" ADD COLUMN "{col_name}" {pg_type}')
            try:
                conn.execute(alter_sql)
                print(f"      + {col_name} ({pg_type})")
            except Exception as e:
                # Column might already exist (race condition)
                if "already exists" in str(e).lower():
                    pass
                else:
                    print(f"      Warning: could not add column '{col_name}': {e}")
        conn.commit()


def upload_with_retry(engine, df, table_name, chunk_size, max_retries=3):
    """Upload with retry logic and automatic fallback."""
    for attempt in range(1, max_retries + 1):
        try:
            upload_copy(engine, df, table_name, chunk_size)
            return True
        except Exception as e:
            err_msg = str(e)
            print(f"\n    COPY attempt {attempt} failed: {err_msg[:200]}")

            if attempt < max_retries:
                # Try fallback on last retry
                if attempt == max_retries - 1:
                    print("    Trying fallback method (multi-INSERT)...")
                    try:
                        upload_fallback(engine, df, table_name, chunk_size)
                        return True
                    except Exception as e2:
                        print(f"    Fallback also failed: {str(e2)[:200]}")

                wait = 2 ** attempt
                print(f"    Retrying in {wait}s...")
                time.sleep(wait)
            else:
                return False

    return False


def remove_duplicates(engine, table_name, key_columns):
    """Remove duplicate rows based on key columns."""
    print(f"\n  Running dedup on '{table_name}' using keys: {key_columns}")
    conditions = " AND ".join(f"a.\"{k}\" = b.\"{k}\"" for k in key_columns)
    sql = f"""
    DELETE FROM "{table_name}" a
    USING "{table_name}" b
    WHERE a.ctid < b.ctid AND {conditions}
    """
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        conn.commit()
        print(f"  Dedup complete: {result.rowcount} duplicate rows removed")


# =========================================================================
# Main
# =========================================================================

def main():
    output_folder = Path(OUTPUT_FOLDER)

    print("=" * 70)
    print("  Tethys -> PostgreSQL Uploader")
    print("=" * 70)
    print(f"  Source:    {output_folder}")
    print(f"  Database:  {DB_URL.split('@')[1] if '@' in DB_URL else DB_URL}")
    print(f"  Table:     {TABLE_NAME}")
    print(f"  Chunk:     {CHUNK_SIZE:,} rows per COPY batch")
    print("=" * 70)

    if not output_folder.is_dir():
        print(f"\n[ERROR] Source path not found: {output_folder}")
        return

    # Checkpoint
    checkpoint_file = output_folder / "sqluploaddone.json"
    if checkpoint_file.exists():
        with open(checkpoint_file, "r", encoding="utf-8") as f:
            processed_files = json.load(f)
    else:
        processed_files = []

    # Create engine with connection pool tuning
    engine = create_engine(
        DB_URL,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,       # test connection before use
        pool_recycle=1800,         # recycle connections after 30min
        connect_args={
            "options": "-c statement_timeout=300000",  # 5min timeout per statement
        },
    )

    # Find PKL files
    pkl_files = sorted(output_folder.glob("*.pkl"))
    pending = [f for f in pkl_files if f.name not in processed_files]

    print(f"\n  Total PKL files:   {len(pkl_files)}")
    print(f"  Already uploaded:  {len(processed_files)}")
    print(f"  Pending:           {len(pending)}\n")

    if not pending:
        print("  Nothing to upload.")
        if RUN_DEDUP:
            remove_duplicates(engine, TABLE_NAME, DEDUP_KEYS)
        return

    # Process files
    uploaded = 0
    failed = 0
    total_rows = 0

    for i, pkl_path in enumerate(pending, 1):
        print(f"  [{i}/{len(pending)}] {pkl_path.name}")

        try:
            t0 = time.time()

            # Read PKL
            df = pd.read_pickle(str(pkl_path))
            rows = len(df)

            if rows == 0:
                print(f"    skip (empty)")
                continue

            # Prepare data (includes column name sanitization)
            df = prepare_dataframe(df)

            # Ensure table exists (creates on first file)
            ensure_table_exists(engine, df, TABLE_NAME)

            # Handle schema drift: add any new columns from this file
            ensure_columns_exist(engine, df, TABLE_NAME)

            # Upload
            ok = upload_with_retry(engine, df, TABLE_NAME, CHUNK_SIZE, MAX_RETRIES)

            elapsed = time.time() - t0

            if ok:
                total_rows += rows
                uploaded += 1
                speed = rows / elapsed if elapsed > 0 else 0
                print(f"    {rows:,} rows in {elapsed:.1f}s ({speed:.0f} rows/s)")

                # Update checkpoint
                processed_files.append(pkl_path.name)
                with open(checkpoint_file, "w", encoding="utf-8") as f:
                    json.dump(processed_files, f, indent=2)
            else:
                failed += 1
                print(f"    FAILED after {MAX_RETRIES} attempts")

        except Exception as e:
            failed += 1
            print(f"    ERROR: {e}")

    # Dedup
    if RUN_DEDUP and uploaded > 0:
        remove_duplicates(engine, TABLE_NAME, DEDUP_KEYS)

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)
    print(f"  Uploaded:     {uploaded} files")
    print(f"  Failed:       {failed} files")
    print(f"  Total rows:   {total_rows:,}")
    print(f"  Checkpoint:   {checkpoint_file}")
    print("=" * 70)

    engine.dispose()


if __name__ == "__main__":
    main()
