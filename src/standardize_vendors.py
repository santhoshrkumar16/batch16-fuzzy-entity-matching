
# ============================================================
# Script Name : standardize_vendors.py
# Project     : Batch 16 - Python Task 6
# Objective   : Fuzzy String Matching & Entity Standardization
# Created By  : Santhosh Kumar
# Created Date: 22-12-2026
# ============================================================

# PSEUDOCODE:
#
# Step 1  : Import required Python libraries.
# Step 2  : Read database credentials and paths from settings.ini.
# Step 3  : Configure logging to terminal and log file.
# Step 4  : Establish PostgreSQL connection and initialize table.
# Step 5  : Read master vendor and raw invoice CSV files.
# Step 6  : Normalize vendor names using Regex.
# Step 7  : Perform exact matching and RapidFuzz similarity matching.
# Step 8  : Apply the 85% threshold and separate accepted records.
# Step 9  : Insert accepted records into PostgreSQL and export rejected records.
# Step 10 : Log processing statistics and completion status.
#
# ============================================================


# STEP 1: IMPORT REQUIRED LIBRARIES
# ============================================================

import re
import sys
import logging
import configparser

from pathlib import Path
from datetime import datetime

import pandas as pd

from rapidfuzz import process, fuzz

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# STEP 2: DEFINE PROJECT PATHS AND READ CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_FILE = BASE_DIR / "config" / "settings.ini"

config = configparser.ConfigParser()
config.read(CONFIG_FILE)

if not config.has_section("database"):
    raise ValueError("Database configuration section missing.")

if not config.has_section("paths"):
    raise ValueError("Paths configuration section missing.")

if not config.has_section("matching"):
    raise ValueError("Matching configuration section missing.")


# Read database configuration

DB_HOST = config.get("database", "host")
DB_PORT = config.getint("database", "port")
DB_NAME = config.get("database", "dbname")
DB_USER = config.get("database", "user")
DB_PASSWORD = config.get("database", "password")


# Read project file paths

MASTER_CSV = BASE_DIR / config.get(
    "paths", "master_vendors_csv"
)

INVOICE_CSV = BASE_DIR / config.get(
    "paths", "raw_invoices_csv"
)

SQL_FILE = BASE_DIR / config.get(
    "paths", "sql_init_file"
)

REVIEW_CSV = BASE_DIR / config.get(
    "paths", "manual_review_csv"
)

LOG_FILE = BASE_DIR / config.get(
    "paths", "log_file"
)


# Read matching threshold

MATCH_THRESHOLD = config.getfloat(
    "matching", "auto_match_threshold"
)


# STEP 3: CREATE DIRECTORIES AND CONFIGURE LOGGING
# ============================================================

LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
REVIEW_CSV.parent.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,

    format="%(asctime)s | %(levelname)s | %(message)s",

    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    ],

    force=True
)

logger = logging.getLogger(__name__)

logger.info("=" * 65)
logger.info("standardize_vendors.py started at %s",
            datetime.now().strftime("%d/%m/%Y %H:%M:%S"))


# STEP 4: CONNECT TO POSTGRESQL AND INITIALIZE TABLE
# ============================================================

logger.info("STEP 1: Reading configuration file started.")

logger.info("STEP 1 completed successfully.")

logger.info("STEP 2: Connecting to PostgreSQL started.")

database_url = URL.create(
    drivername="postgresql+psycopg2",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME
)

engine = create_engine(database_url)

with engine.connect() as connection:
    connection.execute(text("SELECT 1"))

logger.info("STEP 2 completed successfully.")


logger.info("STEP 3: Initializing database table started.")

if not SQL_FILE.exists():
    raise FileNotFoundError(f"SQL file not found: {SQL_FILE}")

sql_script = SQL_FILE.read_text(encoding="utf-8")

with engine.begin() as connection:
    connection.exec_driver_sql(sql_script)

logger.info("STEP 3 completed successfully.")


# STEP 5: READ MASTER VENDOR AND INVOICE CSV FILES
# ============================================================

logger.info("STEP 4: Reading input CSV files started.")

if not MASTER_CSV.exists():
    raise FileNotFoundError(f"Master CSV not found: {MASTER_CSV}")

if not INVOICE_CSV.exists():
    raise FileNotFoundError(f"Invoice CSV not found: {INVOICE_CSV}")

master_df = pd.read_csv(MASTER_CSV)

invoice_df = pd.read_csv(INVOICE_CSV)

required_master_columns = {
    "vendor_id", "vendor_name", "country"
}

required_invoice_columns = {
    "invoice_id", "raw_vendor_name",
    "invoice_amount_usd", "invoice_date"
}

if not required_master_columns.issubset(master_df.columns):
    raise ValueError("Master vendor CSV has missing columns.")

if not required_invoice_columns.issubset(invoice_df.columns):
    raise ValueError("Invoice CSV has missing columns.")

if master_df.empty:
    raise ValueError("Master vendor CSV is empty.")

if master_df["vendor_id"].duplicated().any():
    raise ValueError("Duplicate vendor IDs found in master data.")

if invoice_df["invoice_id"].duplicated().any():
    raise ValueError("Duplicate invoice IDs found in input data.")

if master_df["vendor_name"].isna().any():
    raise ValueError("Master vendor name cannot be missing.")

if invoice_df["raw_vendor_name"].isna().any():
    raise ValueError("Incoming vendor name cannot be missing.")

invoice_df["invoice_amount_usd"] = pd.to_numeric(
    invoice_df["invoice_amount_usd"],
    errors="raise"
)

invoice_df["invoice_date"] = pd.to_datetime(
    invoice_df["invoice_date"],
    errors="raise"
).dt.date

logger.info("STEP 4 completed successfully. Master vendors: %d | Invoices: %d",
            len(master_df), len(invoice_df))


# STEP 6: NORMALIZE VENDOR NAMES USING REGEX
# ============================================================

logger.info("STEP 5: Vendor name normalization started.")


def normalize_vendor_name(text: str) -> str:
    """
    Normalize vendor names using Regex.

    1. Convert to lowercase.
    2. Expand common abbreviations.
    3. Remove legal entity suffixes.
    4. Remove punctuation.
    5. Collapse multiple spaces.
    """

    text = str(text).lower().strip()

    # Expand common abbreviations using word boundaries

    text = re.sub(
        r"\bpharma\b",
        "pharmaceuticals",
        text
    )

    text = re.sub(
        r"\bres\b",
        "research",
        text
    )

    # Remove legal entity suffixes

    text = re.sub(
        r"\b(pvt|private|ltd|limited|inc|incorporated|llc|llp|corp|corporation|ag|gmbh)\b",
        " ",
        text
    )

    # Remove punctuation and special characters

    text = re.sub(
        r"[^a-z0-9\s]",
        " ",
        text
    )

    # Collapse multiple spaces

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# Apply identical normalization to master and invoice names

master_df["normalized_name"] = master_df["vendor_name"].apply(
    normalize_vendor_name
)

invoice_df["normalized_name"] = invoice_df["raw_vendor_name"].apply(
    normalize_vendor_name
)

if (master_df["normalized_name"] == "").any():
    raise ValueError("A master vendor normalized to an empty name.")

if (invoice_df["normalized_name"] == "").any():
    raise ValueError("An invoice vendor normalized to an empty name.")

logger.info("STEP 5 completed successfully.")


# STEP 7: CREATE MASTER LOOKUP AND PERFORM MATCHING
# ============================================================

logger.info("STEP 6: Exact and fuzzy matching started.")


master_lookup = {}

for _, row in master_df.iterrows():

    normalized_name = row["normalized_name"]

    if normalized_name in master_lookup:
        raise ValueError(
            f"Duplicate normalized master vendor: {normalized_name}"
        )

    master_lookup[normalized_name] = (
        row["vendor_id"],
        row["vendor_name"]
    )


master_names = list(master_lookup.keys())

accepted_records = []
manual_review_records = []

exact_count = 0
fuzzy_count = 0


for _, row in invoice_df.iterrows():

    invoice_id = row["invoice_id"]

    raw_name = row["raw_vendor_name"]

    normalized_name = row["normalized_name"]

    matched_vendor_id = None
    matched_vendor_name = None

    similarity_score = 0.0
    match_method = "REJECTED"


    # EXACT MATCHING

    if normalized_name in master_lookup:

        matched_vendor_id, matched_vendor_name = (
            master_lookup[normalized_name]
        )

        similarity_score = 100.00

        match_method = "EXACT"

        exact_count += 1


    # FUZZY MATCHING

    else:

        result = process.extractOne(
            normalized_name,
            master_names,
            scorer=fuzz.token_sort_ratio
        )

        if result is not None:

            candidate_name, score, index = result

            similarity_score = round(float(score), 2)

            matched_vendor_id, matched_vendor_name = (
                master_lookup[candidate_name]
            )

            match_method = "FUZZY"


    # STEP 8: APPLY MATCHING THRESHOLD

    if similarity_score >= MATCH_THRESHOLD:

        accepted_records.append({

            "invoice_id": invoice_id,

            "raw_vendor_name": raw_name,

            "matched_vendor_id": matched_vendor_id,

            "matched_vendor_name": matched_vendor_name,

            "similarity_score": similarity_score,

            "match_method": match_method,

            "invoice_amount_usd": row["invoice_amount_usd"],

            "invoice_date": row["invoice_date"]

        })

        if match_method == "FUZZY":
            fuzzy_count += 1


    else:

        manual_review_records.append({

            "invoice_id": invoice_id,

            "raw_vendor_name": raw_name,

            "invoice_amount_usd": row["invoice_amount_usd"],

            "invoice_date": row["invoice_date"],

            "candidate_vendor_id": matched_vendor_id,

            "candidate_vendor_name": matched_vendor_name,

            "similarity_score": similarity_score,

            "match_method": "REJECTED"

        })


logger.info("STEP 6 completed successfully.")


# STEP 9: DATABASE INSERTION AND MANUAL REVIEW EXPORT
# ============================================================

logger.info("STEP 7: Database insertion started.")

accepted_df = pd.DataFrame(accepted_records)

manual_review_df = pd.DataFrame(manual_review_records)


with engine.begin() as connection:

    # Clear previous staging records for repeatable test runs

    connection.execute(
        text("DELETE FROM stg_standardized_vendor_invoices")
    )

    if not accepted_df.empty:

        accepted_df.to_sql(
            name="stg_standardized_vendor_invoices",
            con=connection,
            if_exists="append",
            index=False
        )


logger.info("STEP 7 completed successfully. Records inserted: %d",
            len(accepted_df))


logger.info("STEP 8: Exporting manual review records started.")

manual_review_df.to_csv(
    REVIEW_CSV,
    index=False
)

logger.info("STEP 8 completed successfully. Records exported: %d",
            len(manual_review_df))


# STEP 10: LOG PROCESSING SUMMARY AND COMPLETION
# ============================================================

total_processed = len(invoice_df)

logger.info("=" * 65)

logger.info("PROCESSING SUMMARY")

logger.info("Total invoices processed: %d", total_processed)

logger.info("Exact matches: %d", exact_count)

logger.info("Fuzzy automated matches: %d", fuzzy_count)

logger.info("Manual review records: %d", len(manual_review_df))

logger.info("Total accepted records: %d", len(accepted_df))

logger.info("Matching threshold: %.2f", MATCH_THRESHOLD)

logger.info("Database table: stg_standardized_vendor_invoices")

logger.info("Manual review file: %s", REVIEW_CSV)

logger.info("standardize_vendors.py completed at %s",
            datetime.now().strftime("%d/%m/%Y %H:%M:%S"))

logger.info("=" * 65)

engine.dispose()
