"""
Configuration for Michigan Courts Case Opinions scraper.
"""

# Base URL (API endpoint)
API_BASE_URL = "https://www.courts.michigan.gov/api/CaseSearch/SearchCaseOpinions"
# Case-search page to visit first (establishes session/cookies so API accepts requests)
CASESEARCH_PAGE_URL = "https://www.courts.michigan.gov/case-search/"

# Request settings
REQUEST_DELAY_MIN = 2.0
REQUEST_DELAY_MAX = 5.0
REQUEST_TIMEOUT = 60
CONNECT_TIMEOUT = 20

# Retry settings
MAX_RETRIES = 6
RETRY_DELAY = 8
MAX_RETRY_DELAY = 120
MAX_PAGE_FAILURES = 3

# Output settings
OUTPUT_DIR = "michigan_downloads"
JSON_FILENAME = "michigan_results.json"
PDF_DIR = "pdfs_michigan"
DOWNLOAD_ROOT = "download"
METADATA_FILENAME = "metadata.csv"
CHECKPOINT_FILENAME = "scraper_checkpoint.json"
LOG_DIR = "logs"
LOG_FILENAME = "scraper.log"

# Headers to mimic a browser (API expects JSON)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/144.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "en;q=1.0",
    "Referer": "https://www.courts.michigan.gov/case-search/?page=1&resultType=opinions&sortOrder=Newest&pageSize=10&aAppellateCourt=Supreme%20Court",
    "Origin": "https://www.courts.michigan.gov",
    "sec-ch-ua": '"Not(A:Brand";v="8", "Chromium";v="144", "Google Chrome";v="144"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Linux"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "priority": "u=1, i",
}

# Headers for PDF downloads (override JSON accept)
PDF_HEADERS = {
    "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
    "Referer": "https://www.courts.michigan.gov/case-search/",
}

# Default form/query values
DEFAULT_COURT = "Supreme Court"
DEFAULT_SORT_ORDER = "Newest"
DEFAULT_PAGE_SIZE = 10
DEFAULT_PAGE = 1

# Court selector values for aAppellateCourt (from Michigan API)
COURT_OPTIONS = {
    "supreme_court": {"value": "Supreme Court", "label": "Supreme Court"},
    "court_of_claims": {"value": "Court of Claims", "label": "Court of Claims"},
    "court_of_appeals": {"value": "Court of Appeals", "label": "Court of Appeals"},
    "coa_and_msc": {"value": "COA and MSC", "label": "COA and MSC"},
}

# Defaults for full/test run modes
DEFAULT_COURT_KEYS = list(COURT_OPTIONS.keys())
FULL_RUN_START_YEAR = 2000
FULL_RUN_END_YEAR = 2026
TEST_RUN_COURT_KEY = "supreme_court"
TEST_RUN_START_YEAR = 2024
TEST_RUN_END_YEAR = 2026
TEST_RUN_MAX_PAGES = 2
TEST_RUN_DRY_RUN = True

# API query parameter names
API_PARAM_COURT = "aAppellateCourt"
API_PARAM_SEARCH = "searchQuery"
API_PARAM_SORT = "sortOrder"
API_PARAM_PAGE = "page"
API_PARAM_PAGE_SIZE = "pageSize"

# Metadata CSV columns (aligned with Ohio ROD schema for reuse)
# court_key = key from COURT_OPTIONS (supreme_court, court_of_claims, court_of_appeals, coa_and_msc)
# pdf_path uses forward slashes; build as: {DOWNLOAD_ROOT}/{court_label_slug}/{year}/{month}/{filename}.pdf
METADATA_COLUMNS = [
    "court_key",
    "court_label",
    "year_from",    
    "year_to",
    "decided_year",
    "decided_month",
    "decided_day",
    "file_type",
    "download_status",
    "pdf_url",
    "pdf_path",
    "case_id",
    "table_case_caption",
    "table_case_no",
    "table_topics_and_issues",
    "table_author",
    "table_citation_county",
    "table_decided",
    "table_posted",
    "table_webcite",
]
