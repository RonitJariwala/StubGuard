"""Reference data used by the rule engine.

Payroll tax figures come from SSA's annual announcements (October each year).
Update SS_WAGE_BASE every year; the rest changes rarely.
"""

# --- FICA -------------------------------------------------------------------
SS_RATE = 0.062                 # employee share, OASDI
MEDICARE_RATE = 0.0145          # employee share, no wage cap
ADDL_MEDICARE_RATE = 0.009      # on wages above the threshold (withholding rule)
ADDL_MEDICARE_THRESHOLD = 200_000.00

# Social Security taxable wage base by year (SSA "contribution and benefit base")
SS_WAGE_BASE = {
    2024: 168_600.00,
    2025: 176_100.00,
    2026: 184_500.00,
    2027: 192_300.00,
}

# States with no tax on wages. A pay stub from one of these showing state income
# tax withholding is a strong inconsistency (multi-state workers aside).
NO_WAGE_TAX_STATES = {"AK", "FL", "NV", "NH", "SD", "TN", "TX", "WA", "WY"}

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO",
    "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA",
    "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
}

# --- Pay schedules ----------------------------------------------------------
PERIODS_PER_YEAR = {"weekly": 52, "biweekly": 26, "semimonthly": 24, "monthly": 12}
# Allowed inclusive length (days) of one pay period
PERIOD_LENGTH_DAYS = {
    "weekly": (7, 7),
    "biweekly": (14, 14),
    "semimonthly": (13, 16),
    "monthly": (28, 31),
}
# Average days per period, used to estimate how many periods have elapsed
AVG_PERIOD_DAYS = {"weekly": 7.0, "biweekly": 14.0, "semimonthly": 365 / 24, "monthly": 365 / 12}

# --- Employer identification ------------------------------------------------
# EIN prefixes the IRS has never assigned. Verify against the IRS list before
# relying on this in production.
INVALID_EIN_PREFIXES = {
    "00", "07", "08", "09", "17", "18", "19", "28", "29",
    "49", "69", "70", "78", "79", "89", "96", "97",
}

# --- PDF producer fingerprints ---------------------------------------------
# These are WEAK signals: employees legitimately print, merge and re-save stubs.
EDITOR_MARKERS = [
    "acrobat pro", "acrobat standard", "ilovepdf", "smallpdf", "sejda", "pdfescape",
    "foxit", "nitro", "pdf-xchange", "pdffiller", "dochub", "canva", "photoshop",
    "pdfelement", "inkscape", "pypdf", "pdf candy", "sodapdf",
]
WORDPROC_MARKERS = ["microsoft word", "microsoft® word", "libreoffice", "google docs", "pages"]
BROWSER_MARKERS = ["skia", "chrome", "chromium", "mozilla", "quartz pdfcontext",
                   "microsoft: print to pdf", "cairo"]
# In production, build this allowlist from verified samples (ADP, Paychex, Gusto...).
# The synthetic dataset uses fictional engines.
PAYROLL_MARKERS = ["payrollpro engine", "ledgerline payroll", "clearpay reports"]
