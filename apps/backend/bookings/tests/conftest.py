import os

# Settings are read at import time; tests never touch a real database or key.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("PASSPORT_ENCRYPTION_KEY", "OoN9uzh7iUiU-xpWVjmbyZB2ZEurxqYED9LaOK6W_jg=")
