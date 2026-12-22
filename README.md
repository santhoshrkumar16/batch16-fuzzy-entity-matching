# Batch 16 - Fuzzy String Matching & Entity Standardization

## Project Overview

This project implements a vendor entity standardization
pipeline for pharmaceutical procurement operations.

The application identifies vendor name variations using
Regex normalization and RapidFuzz similarity matching.

## Technologies

- Python 3.10+
- Pandas
- RapidFuzz
- SQLAlchemy
- PostgreSQL
- Git and GitHub

## Project Objective

1. Normalize inconsistent vendor names.
2. Match incoming invoices against master vendors.
3. Identify exact and fuzzy matches.
4. Route low-confidence matches for manual review.
5. Store accepted records in PostgreSQL.

## Matching Threshold

85.0%

## Main Python Script

src/standardize_vendors.py

## Database Table

stg_standardized_vendor_invoices

## Git Branch

feature/fuzzy-entity-matching

## Created By

Santhosh Kumar
