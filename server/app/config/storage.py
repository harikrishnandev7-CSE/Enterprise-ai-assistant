"""
config/storage.py
-----------------
Centralized storage path configuration for Enterprise AI Assistant.

Uses DATA_DIR from environment if set; otherwise defaults to <server>/data.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # server/
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()

CHROMA_DATA_DIR = DATA_DIR / "chroma"
UPLOADS_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"
ANALYTICS_FILE = DATA_DIR / "analytics.json"
CUSTOMER_CONFIG_FILE = DATA_DIR / "customer_config.json"
USERS_FILE = DATA_DIR / "users.json"
