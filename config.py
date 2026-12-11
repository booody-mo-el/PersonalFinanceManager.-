"""Application-wide configuration: paths, constants and persisted user settings."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "Personal Finance & Expense Manager"
APP_SHORT_NAME = "FinanceFlow"
APP_VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
REPORTS_DIR = BASE_DIR / "reports"
DB_PATH = DATA_DIR / "finance.db"
SETTINGS_PATH = DATA_DIR / "settings.json"

CURRENCIES = ["EGP", "USD", "EUR", "GBP", "SAR", "AED", "KWD", "QAR", "MAD", "TND"]

# Display label -> strftime pattern. Dates are always *stored* as ISO (YYYY-MM-DD).
DATE_FORMATS = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "DD/MM/YYYY": "%d/%m/%Y",
    "MM/DD/YYYY": "%m/%d/%Y",
    "DD-MM-YYYY": "%d-%m-%Y",
}

PAYMENT_METHODS = ["Cash", "Bank Transfer", "Credit/Debit Card", "Other"]
TRANSACTION_TYPES = ["income", "expense"]
SPLIT_METHODS = ["equal", "custom", "percentage"]


@dataclass
class AppSettings:
    """User preferences persisted to a small JSON file next to the database."""

    theme: str = "dark"            # "dark" | "light"
    currency: str = "EGP"
    date_format: str = "YYYY-MM-DD"
    user_name: str = "Me"

    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> "AppSettings":
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        settings = cls(**{k: v for k, v in raw.items() if k in known})
        # Guard against hand-edited / corrupted values.
        if settings.theme not in ("dark", "light"):
            settings.theme = "dark"
        if settings.date_format not in DATE_FORMATS:
            settings.date_format = "YYYY-MM-DD"
        if not settings.currency:
            settings.currency = "EGP"
        return settings

    def save(self, path: Path = SETTINGS_PATH) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @property
    def strftime(self) -> str:
        return DATE_FORMATS.get(self.date_format, "%Y-%m-%d")
