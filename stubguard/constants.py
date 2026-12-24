"""Tax constants and lookup tables. Update SS_WAGE_BASE every year."""

SS_RATE = 0.062  # employee share
MEDICARE_RATE = 0.0145  # no wage cap
ADDL_MEDICARE_RATE = 0.009  # above the threshold
ADDL_MEDICARE_THRESHOLD = 200_000.00

# SS taxable wage base by year
SS_WAGE_BASE = {
    2024: 168_600.00,
    2025: 176_100.00,
    2026: 184_500.00,
    2027: 192_300.00,
}

# states with no tax on wages
NO_WAGE_TAX_STATES = {"AK", "FL", "NV", "NH", "SD", "TN", "TX", "WA", "WY"}

US_STATES = {
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "DC",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
}

PERIODS_PER_YEAR = {"weekly": 52, "biweekly": 26, "semimonthly": 24, "monthly": 12}
# min/max days in one period
PERIOD_LENGTH_DAYS = {
    "weekly": (7, 7),
    "biweekly": (14, 14),
    "semimonthly": (13, 16),
    "monthly": (28, 31),
}
# average days per period
AVG_PERIOD_DAYS = {"weekly": 7.0, "biweekly": 14.0, "semimonthly": 365 / 24, "monthly": 365 / 12}

# prefixes never issued by the IRS
INVALID_EIN_PREFIXES = {
    "00",
    "07",
    "08",
    "09",
    "17",
    "18",
    "19",
    "28",
    "29",
    "49",
    "69",
    "70",
    "78",
    "79",
    "89",
    "96",
    "97",
}

# weak signals: people re-save stubs for normal reasons
EDITOR_MARKERS = [
    "acrobat pro",
    "acrobat standard",
    "ilovepdf",
    "smallpdf",
    "sejda",
    "pdfescape",
    "foxit",
    "nitro",
    "pdf-xchange",
    "pdffiller",
    "dochub",
    "canva",
    "photoshop",
    "pdfelement",
    "inkscape",
    "pypdf",
    "pdf candy",
    "sodapdf",
]
WORDPROC_MARKERS = ["microsoft word", "microsoft® word", "libreoffice", "google docs", "pages"]
BROWSER_MARKERS = ["skia", "chrome", "chromium", "mozilla", "quartz pdfcontext", "microsoft: print to pdf", "cairo"]
# fictional engines from the synthetic data
PAYROLL_MARKERS = ["payrollpro engine", "ledgerline payroll", "clearpay reports", "paystream payroll", "ledger systems"]