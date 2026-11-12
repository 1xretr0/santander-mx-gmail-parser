import os

from dotenv import load_dotenv

_ROOT = os.path.dirname(os.path.abspath(__file__))
# Real environment variables win over .env values (no override).
load_dotenv(os.environ.get("ENV_FILE", os.path.join(_ROOT, ".env")))

# ---------------------------------------------------------------------------
# Runtime configuration (env vars / .env)
# ---------------------------------------------------------------------------
# API_TOKEN: shared secret required on /transactions. Unset -> 503 (fail closed).
API_TOKEN = os.environ.get("API_TOKEN")
TOKEN_FILE = os.environ.get("TOKEN_PATH") or os.path.join(_ROOT, "token.json")
CREDENTIALS_FILE = os.environ.get("CREDENTIALS_PATH") or os.path.join(_ROOT, "credentials.json")
GMAIL_LABEL_SANTANDER = os.environ.get("GMAIL_LABEL", "santander_notifications")
SERVER_PORT = int(os.environ.get("PORT") or 5000)

# Local OAuth redirect server used by the one-time interactive Gmail flow.
OAUTH_PORT = 8765
OAUTH_BIND_ADDR = os.environ.get("OAUTH_BIND_ADDR", "localhost")

# ---------------------------------------------------------------------------
# Bank identifiers
# ---------------------------------------------------------------------------
BANK_SANTANDER = "SANTANDER"
BANK_SANTANDER_LIKEU = "SANTANDER LIKEU"
BANK_SANTANDER_GOLD = "SANTANDER GOLD"

# ---------------------------------------------------------------------------
# Transaction types (as produced by the parsers)
# ---------------------------------------------------------------------------
TX_TYPE_PURCHASE = "purchase"
TX_TYPE_TRANSFER = "transfer"
TX_TYPE_OUTGOING_TRANSFER = "outgoing_transfer"

CURRENCY_MXN = "MXN"

# ---------------------------------------------------------------------------
# Gmail API configuration
# ---------------------------------------------------------------------------
GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
GMAIL_SERVICE_NAME = "gmail"
GMAIL_SERVICE_VERSION = "v1"
GMAIL_USER_ID = "me"
GMAIL_MAX_RESULTS = 250

# ---------------------------------------------------------------------------
# Date & time formats
# ---------------------------------------------------------------------------
DATE_FORMAT_TX = "%d/%m/%Y %H:%M:%S"
DEFAULT_TIME = "00:00:00"

MONTHS_ES = {
    "ene": "01",
    "feb": "02",
    "mar": "03",
    "abr": "04",
    "may": "05",
    "jun": "06",
    "jul": "07",
    "ago": "08",
    "sep": "09",
    "oct": "10",
    "nov": "11",
    "dic": "12",
}

# ---------------------------------------------------------------------------
# Santander email parsing patterns
# ---------------------------------------------------------------------------
# Dispatch guard signatures (case-insensitive)
PATTERN_INCOMING_TRANSFER_UPPER = "spei un abono por"
PATTERN_OUTGOING_TRANSFER_NARRATIVE = "le informamos que recibimos su solicitud para realizar una transferencia"
PATTERN_OUTGOING_TRANSFER_CONFIRMATION = "confirmación de transferencia"
PATTERN_PURCHASE_NARRATIVE = "una compra en el comercio"
PATTERN_UNIQUE_POINTS_PURCHASE_AMOUNT = "por un monto"
PATTERN_UNIQUE_POINTS_PURCHASE_CURRENCIES = ("m.n.", "mxn")

# Common regex components
PATTERN_ACCOUNT_TERMINATION = r"terminaci[oó]n"
