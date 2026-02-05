"""
Michigan Courts Case Opinions scraper.
Uses the JSON API (SearchCaseOpinions), downloads PDFs, and writes metadata CSV
with checkpoint/resume support — structured like the Ohio ROD scraper.
"""

import csv
import json
import logging
import os
import re                     
import time
from datetime import datetime, timezone             
from urllib.parse import urljoin, urlencode             
    
import requests           
from requests.adapters import HTTPAdapter     
from urllib3.util.retry import Retry     
       
import config_michigan as config


MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
MONTH_MAP = {str(i + 1): name for i, name in enumerate(MONTH_NAMES)}
MONTH_MAP.update({f"{i + 1:02d}": name for i, name in enumerate(MONTH_NAMES)})


def sleep_jitter(multiplier=1.0):
    import random
    delay_min = getattr(config, "REQUEST_DELAY_MIN", 0.0)
    delay_max = getattr(config, "REQUEST_DELAY_MAX", delay_min)
    mult = multiplier or 1.0
    delay = random.uniform(delay_min, delay_max) * mult
    time.sleep(delay)


def sanitize_component(value):
    if value is None:      
        return "Unknown"
    value = str(value).strip()   
    value = re.sub(r"[^\w\s-]", "", value) 
    value = re.sub(r"\s+", "_", value).strip()
    return value or "Unknown"


def parse_decided_date(date_str=None, year=None):
    """Parse API date string (e.g. YYYY-MM-DD or MM/DD/YYYY) -> (day, month_name, year)."""
    day, month_name, out_year = None, "Unknown", year
    if not date_str:
        return day, month_name, out_year

    date_str = str(date_str).strip()
    # ISO-style YYYY-MM-DD
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", date_str)
    if m:
        out_year = int(m.group(1))
        month_num = m.group(2).lstrip("0") or "1"
        month_name = MONTH_MAP.get(month_num, "Unknown")
        day = int(m.group(3))
        return day, month_name, out_year
    # MM/DD/YYYY 
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", date_str)
    if m:
        month_num = m.group(1).lstrip("0") or "1"
        month_name = MONTH_MAP.get(month_num, "Unknown")
        day = int(m.group(2))
        out_year = int(m.group(3))
        return day, month_name, out_year
    return day, month_name, out_year
 

def get_item(obj, *keys, default=""):
    """Get nested dict key or first existing key; return default if missing."""               
    for key in keys:
        if isinstance(obj, dict) and key in obj and obj[key] is not None:
            return obj[key]
    return default


def warm_up_session(session):
    """Visit the case-search page first so the site sets cookies (avoids 403 from API)."""
    url = getattr(config, "CASESEARCH_PAGE_URL", None) or "https://www.courts.michigan.gov/case-search/"
    session.get(url, timeout=(config.CONNECT_TIMEOUT, config.REQUEST_TIMEOUT))
    # Don't raise: we only need cookies; page may redirect or vary


def fetch_page(session, court_value, page, page_size):
    params = {                  
        config.API_PARAM_COURT: court_value,
        config.API_PARAM_SEARCH: "",
        config.API_PARAM_SORT: config.DEFAULT_SORT_ORDER,
        config.API_PARAM_PAGE: page,
        config.API_PARAM_PAGE_SIZE: page_size,
    }
    url = config.API_BASE_URL + "?" + urlencode(params)
    response = session.get(
        url,
        timeout=(config.CONNECT_TIMEOUT, config.REQUEST_TIMEOUT),
    ) 
    response.raise_for_status()
    return response.json()      
           

def extract_opinions_list(data):
    """Get list of opinion objects from API response. Tries common keys."""   
    if isinstance(data, list):
        return data            
    for key in (
        "results",
        "data",
        "cases",
        "items",
        "opinions",
        "caseOpinions",
        "case_opinions",
        "searchItems",
    ):
        if isinstance(data, dict) and key in data and isinstance(data[key], list):
            return data[key]
    if isinstance(data, dict) and isinstance(data.get("opinionResults"), dict):
        nested = data["opinionResults"].get("searchItems")
        if isinstance(nested, list):
            return nested
    if isinstance(data, dict):
        candidates = []
        for v in data.values():  
            if isinstance(v, list) and v and isinstance(v[0], dict):
                candidates.append(v)
        if candidates:                               
            expected_keys = {   
                "pdfUrl",
                "documentUrl",
                "opinionPdfUrl",
                "opinionDate",
                "decisionDate",
                "caseCaption",
                "caseNumber",
            }

            def score(lst):
                first = lst[0] if lst else {}
                s = 0
                if isinstance(first, dict):
                    s += sum(1 for k in expected_keys if k in first)
                # Prefer the largest list when scores tie
                return (s, len(lst))

            return max(candidates, key=score)
    return []


def extract_paging_info(data):
    """Return (current_page, total_pages, has_more, page_size) if available."""
    def pick(obj):
        current = get_item(obj, "currentPage")
        total = get_item(obj, "totalPages")
        has_more = get_item(obj, "hasMoreResults")
        page_size = get_item(obj, "pageSize")
        return current, total, has_more, page_size

    if isinstance(data, dict):
        current, total, has_more, page_size = pick(data)
        if any(x not in ("", None) for x in (current, total, has_more, page_size)):
            return current, total, has_more, page_size
        if isinstance(data.get("opinionResults"), dict):
            return pick(data["opinionResults"])
    return None, None, None, None


def opinion_to_metadata_row(opinion, court_key, court_label, year_from, year_to):
    """Map one API opinion object to metadata dict for CSV (same columns as Ohio)."""
    caption = get_item(opinion, "caseCaption", "caption", "title", "name")
    case_no = get_item(opinion, "caseNumber", "docketNo", "caseNo", "docketNumber")
    decided_raw = get_item(
        opinion,
        "opinionDate",
        "decisionDate",
        "releaseDate",
        "postedDate",
        "filedDate",
        "dateDecided",
        "decided",
    )
    if not decided_raw and caption:
        m = re.search(r"\b(\d{1,2}/\d{1,2}/\d{4})\b", str(caption))
        if m:
            decided_raw = m.group(1)
    pdf_url = get_item(opinion, "pdfUrl", "documentUrl", "pdfLink", "opinionPdfUrl", "documentLink", "url")
    if pdf_url and not pdf_url.startswith(("http://", "https://")):
        pdf_url = urljoin("https://www.courts.michigan.gov/", pdf_url)
    author = get_item(opinion, "author", "judge", "writtenBy")
    county = get_item(opinion, "county", "citationCounty")
    posted = get_item(opinion, "postedDate", "datePosted")
    webcite = get_item(opinion, "webcite", "citation", "cite")
    topics = get_item(opinion, "topicsAndIssues", "topics", "issues")

    # Don't default to year_from (often 2000) when the API doesn't provide a date.
    day, month_name, decided_year = parse_decided_date(decided_raw, None)
    effective_year = decided_year or year_to or year_from

    pdf_filename = ""
    if pdf_url:
        pdf_filename = os.path.basename(pdf_url.split("?")[0])
    case_id = os.path.splitext(pdf_filename)[0] if pdf_filename else (case_no or str(get_item(opinion, "id", "caseId")))

    return {
        "court_key": court_key,
        "court_label": court_label,
        "year_from": year_from,
        "year_to": year_to,
        "decided_year": decided_year or "",
        "decided_month": month_name,
        "decided_day": day or "",
        "file_type": "pdf",
        "download_status": "",  # set when downloading
        "pdf_url": pdf_url,
        "pdf_path": "",  # set when building path
        "case_id": case_id,
        "table_case_caption": caption,
        "table_case_no": case_no,
        "table_topics_and_issues": topics,
        "table_author": author,
        "table_citation_county": county,
        "table_decided": decided_raw,
        "table_posted": posted,
        "table_webcite": webcite,
        "_effective_year": effective_year,
        "_month_name": month_name,
        "_pdf_filename": pdf_filename or "document.pdf",
    }


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def load_checkpoint(path):
    if not os.path.exists(path):
        return {"downloaded_cases": [], "failed_cases": [], "last_saved": None}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_checkpoint(path, checkpoint):
    checkpoint["last_saved"] = datetime.now(timezone.utc).isoformat()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f, ensure_ascii=False, indent=2)


def ensure_csv_headers(path, headers):
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
        return headers

    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        existing_headers = list(reader.fieldnames or [])

    new_headers = list(existing_headers)
    for h in headers:
        if h not in new_headers:
            new_headers.append(h)

    if new_headers == existing_headers:
        return existing_headers

    rows = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=new_headers)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return new_headers


def write_metadata_row(path, headers, row):
    # drop internal keys before writing
    out = {k: v for k, v in row.items() if k in headers and not k.startswith("_")}
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writerow(out)


def _is_valid_pdf(path):
    try:
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            return False
        with open(path, "rb") as f:
            header = f.read(5)
        return header == b"%PDF-"
    except OSError:
        return False


def download_pdf(session, pdf_url, dest_path, max_attempts=3):
    ensure_dir(os.path.dirname(dest_path))
    tmp_path = dest_path + ".part"
    pdf_headers = getattr(config, "PDF_HEADERS", None)
    for attempt in range(1, max_attempts + 1):
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        with session.get(
            pdf_url,
            stream=True,
            timeout=(config.CONNECT_TIMEOUT, config.REQUEST_TIMEOUT),
            headers=pdf_headers,
        ) as response:
            response.raise_for_status()
            with open(tmp_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

        if _is_valid_pdf(tmp_path):
            os.replace(tmp_path, dest_path)
            return

        content_type = response.headers.get("Content-Type", "")
        logging.warning(
            "Invalid PDF (attempt %s/%s). content-type=%s url=%s",
            attempt,
            max_attempts,
            content_type,
            pdf_url,
        )
        # Some responses return JSON or HTML when session/cookies are missing.
        warm_up_session(session)
        sleep_jitter(multiplier=2.0)

    if os.path.exists(tmp_path):
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    raise ValueError("Downloaded file is not a valid PDF")


def reset_court(court_key, download_root=None, output_dir=None):
    """Remove checkpoint and metadata for one court so the next run starts fresh."""
    download_root = download_root or config.DOWNLOAD_ROOT
    court_meta = config.COURT_OPTIONS.get(court_key)
    if not court_meta:
        return
    court_label = court_meta["label"]
    court_folder = os.path.join(download_root, sanitize_component(court_label))
    for name in (config.CHECKPOINT_FILENAME, config.METADATA_FILENAME):
        path = os.path.join(court_folder, name)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def build_session():
    # Prefer cloudscraper if installed (better at avoiding Cloudflare 403)
    try:
        import cloudscraper
        session = cloudscraper.create_scraper()
    except ImportError:
        session = requests.Session()
    session.headers.update(config.HEADERS)
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "POST"),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=5, pool_maxsize=5)
    session.mount("https://", adapter)
    session.mount("http://", adapter)    
    return session


def run_scraper(
    court_keys=None,
    start_year=2000,
    end_year=2026,
    output_dir=None,
    download_root=None,
    dry_run=False,
    max_pages=None,
):
    output_dir = output_dir or config.OUTPUT_DIR
    download_root = download_root or config.DOWNLOAD_ROOT

    ensure_dir(output_dir)
    ensure_dir(download_root)

    log_dir = os.path.join(output_dir, getattr(config, "LOG_DIR", "logs"))
    ensure_dir(log_dir)
    log_filename = getattr(config, "LOG_FILENAME", "scraper.log")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(log_dir, f"{os.path.splitext(log_filename)[0]}_{timestamp}.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    logging.info("Starting Michigan scraper")
    logging.info("Output directory: %s", output_dir)
    logging.info("Download root: %s", download_root)
    if dry_run:
        logging.info("DRY RUN: no PDFs will be downloaded")
    if max_pages is not None:
        logging.info("Max pages per court: %s", max_pages)

    years = list(range(start_year, end_year + 1))
    summary = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source_url": config.API_BASE_URL,
        "years": years,
        "courts": {},
        "files": [],
    }

    session_factory = build_session
    csv_headers = getattr(config, "METADATA_COLUMNS", None) or [
        "court_key", "court_label", "year_from", "year_to",
        "decided_year", "decided_month", "decided_day", "file_type",
        "download_status", "pdf_url", "pdf_path", "case_id",
        "table_case_caption", "table_case_no", "table_topics_and_issues",
        "table_author", "table_citation_county", "table_decided",
        "table_posted", "table_webcite",
    ]

    court_items = list(config.COURT_OPTIONS.items())
    if court_keys:
        court_items = [(k, config.COURT_OPTIONS[k]) for k in court_keys if k in config.COURT_OPTIONS]

    for court_key, court_meta in court_items:
        court_value = court_meta["value"]
        court_label = court_meta["label"]
        logging.info("Court start: %s (%s)", court_label, court_key)

        court_folder = os.path.join(download_root, sanitize_component(court_label))
        ensure_dir(court_folder)
        metadata_path = os.path.join(court_folder, config.METADATA_FILENAME)
        checkpoint_path = os.path.join(court_folder, config.CHECKPOINT_FILENAME)

        checkpoint = load_checkpoint(checkpoint_path)
        downloaded_set = set(checkpoint.get("downloaded_cases", []))
        failed_set = set(checkpoint.get("failed_cases", []))

        summary["courts"][court_key] = {"label": court_label, "value": court_value, "pages": 0, "total_opinions": 0}

        page = 1
        page_size = getattr(config, "DEFAULT_PAGE_SIZE", 10)
        total_processed = 0

        # Use one session per court; visit case-search page first so API accepts requests (avoids 403)
        session = session_factory()
        warm_up_session(session)
        sleep_jitter()

        while True:
            try:
                data = fetch_page(session, court_value, page, page_size)
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 403:
                    logging.warning("403 Forbidden; re-warming session and retrying once...")
                    warm_up_session(session)
                    sleep_jitter(multiplier=2.0)
                    try:
                        data = fetch_page(session, court_value, page, page_size)
                    except Exception as retry_exc:
                        logging.error(
                            "API returned 403 Forbidden (site may block scripted requests). "
                            "Try: pip install cloudscraper, or run from a network where the site works in a browser."
                        )
                        if page == 1:
                            raise
                        break
                else:
                    logging.exception("Fetch failed court=%s page=%s: %s", court_key, page, e)
                    if page == 1:
                        raise
                    break
            except Exception as e:
                logging.exception("Fetch failed court=%s page=%s: %s", court_key, page, e)
                if page == 1:                   
                    raise
                break

            opinions = extract_opinions_list(data)
            current_page, total_pages, has_more, page_size_info = extract_paging_info(data)
            if page_size_info:
                page_size = page_size_info
            if not opinions:
                logging.info("No more results for court=%s page=%s", court_key, page)
                break

            logging.info("Court=%s page=%s opinions=%s", court_key, page, len(opinions))
            summary["courts"][court_key]["pages"] = page

            ensure_csv_headers(metadata_path, csv_headers)

            for opinion in opinions:
                row = opinion_to_metadata_row(opinion, court_key, court_label, start_year, end_year)
                effective_year = row.pop("_effective_year", start_year)
                month_name = row.pop("_month_name", "Unknown")
                pdf_filename = row.pop("_pdf_filename", "document.pdf")

                # Filter by year: only process if decided year in range
                if effective_year and (effective_year < start_year or effective_year > end_year):
                    continue

                year_folder = str(effective_year)
                month_folder = month_name or "Unknown"
                rel_pdf_path = os.path.join(
                    sanitize_component(court_label),
                    year_folder,
                    month_folder,
                    pdf_filename,
                )
                dest_path = os.path.join(download_root, rel_pdf_path)
                row["pdf_path"] = os.path.join(download_root, rel_pdf_path).replace(os.sep, "/")

                case_id = row["case_id"]
                dedupe_key = f"{court_key}|{year_folder}|{month_name}|{case_id}"

                if dedupe_key in downloaded_set:
                    row["download_status"] = "skipped"
                else:
                    pdf_url = row["pdf_url"]
                    if dry_run:
                        row["download_status"] = "dry_run"
                        if pdf_url:
                            logging.info("[DRY RUN] Would download: %s", pdf_url)
                    else:
                        try:
                            if pdf_url:
                                logging.info("Downloading: %s", pdf_url)
                                download_pdf(session, pdf_url, dest_path)
                                row["download_status"] = "downloaded"
                                downloaded_set.add(dedupe_key)
                                failed_set.discard(dedupe_key)
                            else:
                                row["download_status"] = "failed"
                                failed_set.add(dedupe_key)
                        except Exception:
                            row["download_status"] = "failed"
                            failed_set.add(dedupe_key)
                            logging.exception("Download failed: %s", pdf_url)

                write_metadata_row(metadata_path, csv_headers, row)
                total_processed += 1
                checkpoint["downloaded_cases"] = sorted(downloaded_set)
                checkpoint["failed_cases"] = sorted(failed_set)
                save_checkpoint(checkpoint_path, checkpoint)

            summary["courts"][court_key]["total_opinions"] = total_processed
            summary["files"] = list(set(summary["files"] + [metadata_path, checkpoint_path]))

            if total_pages and current_page and current_page >= total_pages:
                break
            if total_pages is None and has_more is False:
                break
            if len(opinions) < page_size:
                break
            page += 1
            if max_pages is not None and page > max_pages:
                logging.info("Reached max_pages=%s for court=%s", max_pages, court_key)
                break
            sleep_jitter()

        logging.info("Court end: %s (%s)", court_label, court_key)

    summary_path = os.path.join(output_dir, config.JSON_FILENAME)
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    logging.info("Saved summary to %s", summary_path)
    logging.info("Log file saved to %s", log_path)


if __name__ == "__main__":
    run_scraper()
