import os
from pathlib import Path

TEST_DATABASE = Path(__file__).resolve().parent / "test_event_booking.db"

os.environ["DATABASE_PATH"] = str(TEST_DATABASE)