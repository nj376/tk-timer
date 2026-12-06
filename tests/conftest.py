import os
import time

# Fuseau fixe pour des tests déterministes (heure d'hiver +01:00, été +02:00).
os.environ["TZ"] = "Europe/Paris"
time.tzset()

# Tests écrits en français ; préférence de langue isolée (jamais celle du Mac).
os.environ["TK_LANG"] = "fr"
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402
from timekeeper import i18n  # noqa: E402
i18n.PREFS = Path(tempfile.mkdtemp()) / "prefs.json"
