"""
Runner for the Michigan Courts Case Opinions scraper.
"""

import argparse
import os

import config_michigan as config
from michigan_scraper import run_scraper, reset_court


def main():
    parser = argparse.ArgumentParser(
        description="Michigan Courts Case Opinions Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Court types (keys):
  supreme_court
  court_of_claims
  court_of_appeals
  coa_and_msc

Folder structure (same as Ohio): download/{Court_Name}/{Year}/{Month}/file.pdf

Examples:
  python run_michigan_scraper.py --court supreme_court
  python run_michigan_scraper.py --court all --start-year 2020 --end-year 2025
  python run_michigan_scraper.py --mode full
  python run_michigan_scraper.py --mode test
  python run_michigan_scraper.py --court supreme_court --reset   # clear checkpoint/metadata, next run starts fresh
        """,
    )

    parser.add_argument(
        "--mode",
        choices=["full", "test"],
        default=None,
        help="Run mode: full (all courts, all pages) or test (one court, few pages)",
    )
    parser.add_argument(
        "--court",
        choices=list(config.COURT_OPTIONS.keys()) + ["all"],
        default="supreme_court",
        help="Court to scrape (default: supreme_court)",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=2000,
        help="Year range start (default: 2000)",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=2026,
        help="Year range end (default: 2026)",
    )
    parser.add_argument(
        "--output",
        default=config.OUTPUT_DIR,
        help=f"Base output directory for JSON summary (default: {config.OUTPUT_DIR})",
    )
    parser.add_argument(
        "--download-root",
        default=config.DOWNLOAD_ROOT,
        help=f"Base folder for PDF downloads (default: {config.DOWNLOAD_ROOT})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and parse only; do not download PDFs (writes metadata with status dry_run)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        metavar="N",
        help="Stop after N pages per court (useful for testing)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset selected court(s): delete checkpoint and metadata so next run starts fresh (PDFs in download/ are left as-is)",
    )

    args = parser.parse_args()

    if args.mode == "full":
        court_keys = list(config.DEFAULT_COURT_KEYS)
        args.start_year = config.FULL_RUN_START_YEAR
        args.end_year = config.FULL_RUN_END_YEAR
        args.dry_run = False
        args.max_pages = None
    elif args.mode == "test":
        court_keys = [config.TEST_RUN_COURT_KEY]
        args.start_year = config.TEST_RUN_START_YEAR
        args.end_year = config.TEST_RUN_END_YEAR
        args.dry_run = config.TEST_RUN_DRY_RUN
        args.max_pages = config.TEST_RUN_MAX_PAGES
        args.output = os.path.join(args.output, "test_run")
        args.download_root = os.path.join(args.download_root, "test_run")
    else:
        court_keys = list(config.COURT_OPTIONS.keys()) if args.court == "all" else [args.court]

    if args.reset:
        for ck in court_keys:
            reset_court(ck, download_root=args.download_root)
        print("Reset complete for: " + ", ".join(court_keys))
        if not args.download_root:
            args.download_root = config.DOWNLOAD_ROOT
        print("Checkpoint and metadata removed. PDFs under %s are unchanged." % args.download_root)
        return

    run_scraper(
        court_keys=court_keys,
        start_year=args.start_year,
        end_year=args.end_year,
        output_dir=args.output,
        download_root=args.download_root,
        dry_run=args.dry_run,
        max_pages=args.max_pages,
    )

    print("\n" + "=" * 60)
    print("Michigan scraping complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()


