"""
Test script for the Michigan scraper.
Run: python test_michigan_scraper.py           # unit-style tests (no network)
     python test_michigan_scraper.py --live    # one court, one page, dry-run (needs network)
"""

import argparse
import json
import os
import sys

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from michigan_scraper import (
    extract_opinions_list,
    opinion_to_metadata_row,
    parse_decided_date,
    sanitize_component,
    get_item,
)


def test_parse_decided_date():
    """Test date parsing (ISO and MM/DD/YYYY)."""
    print("  test_parse_decided_date...", end=" ")
    day, month, year = parse_decided_date("2024-03-15")
    assert (day, month, year) == (15, "March", 2024), (day, month, year)
    day, month, year = parse_decided_date("3/22/2000")
    assert (day, month, year) == (22, "March", 2000), (day, month, year)
    day, month, year = parse_decided_date(None, 2020)
    assert year == 2020
    print("OK")


def test_sanitize_component():
    """Test path component sanitization."""
    print("  test_sanitize_component...", end=" ")
    assert sanitize_component("Supreme Court") == "Supreme_Court"
    assert sanitize_component("COA and MSC") == "COA_and_MSC"
    assert sanitize_component(None) == "Unknown"
    print("OK")


def test_get_item():
    """Test get_item helper."""
    print("  test_get_item...", end=" ")
    d = {"a": 1, "b": None}
    assert get_item(d, "a") == 1
    assert get_item(d, "x", "a") == 1
    assert get_item(d, "x", "y", default="") == ""
    print("OK")


def test_extract_opinions_list():
    """Test extracting opinions from various API response shapes."""
    print("  test_extract_opinions_list...", end=" ")
    # List at top level
    assert len(extract_opinions_list([{"id": 1}])) == 1
    # Under "results"
    assert len(extract_opinions_list({"results": [{"id": 1}, {"id": 2}]})) == 2
    # Under "data"
    assert len(extract_opinions_list({"data": [{"id": 1}]})) == 1
    # Empty
    assert extract_opinions_list({}) == []
    assert extract_opinions_list({"total": 0}) == []
    # Nested opinionResults.searchItems
    assert len(extract_opinions_list({"opinionResults": {"searchItems": [{"id": 9}]}})) == 1
    print("OK")


def test_opinion_to_metadata_row():
    """Test mapping API opinion -> metadata row (Ohio-style columns)."""
    print("  test_opinion_to_metadata_row...", end=" ")
    opinion = {
        "caseCaption": "People v. Smith",
        "caseNumber": "12345",
        "opinionDate": "2024-01-15",
        "pdfUrl": "https://www.courts.michigan.gov/doc.pdf",
        "author": "Judge Jones",
        "county": "Wayne",
    }
    row = opinion_to_metadata_row(opinion, "supreme_court", "Supreme Court", 2020, 2025)
    assert row["court_key"] == "supreme_court"
    assert row["court_label"] == "Supreme Court"
    assert row["table_case_caption"] == "People v. Smith"
    assert row["table_case_no"] == "12345"
    assert row["decided_year"] == 2024
    assert row["decided_month"] == "January"
    assert row["decided_day"] == 15
    assert row["pdf_url"] == "https://www.courts.michigan.gov/doc.pdf"
    assert row["table_author"] == "Judge Jones"
    assert row["table_citation_county"] == "Wayne"
    # Relative URL made absolute
    row2 = opinion_to_metadata_row(
        {"pdfUrl": "/api/doc.pdf", "opinionDate": "2023-06-01"},
        "court_of_appeals", "Court of Appeals", 2023, 2024,
    )
    assert row2["pdf_url"].startswith("https://")
    assert "June" in row2["decided_month"]
    print("OK")


def run_unit_tests():
    """Run all unit-style tests (no network)."""
    print("Unit-style tests (no network):")
    test_parse_decided_date()
    test_sanitize_component()
    test_get_item()
    test_extract_opinions_list()
    test_opinion_to_metadata_row()
    print("All unit-style tests passed.\n")


def run_live_test():
    """Run scraper for one court, one page, dry-run."""
    print("Live test: one court, one page, dry-run (needs network)...")
    import config_michigan as config
    from michigan_scraper import run_scraper

    try:
        run_scraper(
            court_keys=["supreme_court"],
            start_year=2024,
            end_year=2025,
            output_dir=os.path.join(config.OUTPUT_DIR, "test_run"),
            download_root=os.path.join(config.DOWNLOAD_ROOT, "test_run"),
            dry_run=True,
            max_pages=1,
        )
        print("Live test finished. Check michigan_downloads/test_run/ and download/test_run/.\n")
    except Exception as e:
        if "403" in str(e) or (getattr(e, "response", None) and getattr(e.response, "status_code", None) == 403):
            print("\n" + "=" * 60)
            print("API returned 403 Forbidden. The site may block scripted requests.")
            print("Try:")
            print("  1. pip install cloudscraper   (then run again)")
            print("  2. Run from the same network where the site works in a browser")
            print("=" * 60 + "\n")
            return
        raise


def main():
    parser = argparse.ArgumentParser(description="Test Michigan scraper")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Also run a live test (1 court, 1 page, dry-run); needs network",
    )
    args = parser.parse_args()

    run_unit_tests()
    if args.live:
        run_live_test()
    else:
        print("Tip: run with --live to test against the real API (1 page, no downloads).")


if __name__ == "__main__":
    main()
