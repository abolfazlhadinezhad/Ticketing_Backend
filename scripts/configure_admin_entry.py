import argparse
import os
import re
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
ENTRY_LINE = re.compile(r"(?m)^[ \t]*(?:export[ \t]+)?ADMIN_ENTRY_PATH[ \t]*=([^\r\n]*)")


def main():
    parser = argparse.ArgumentParser(description="Configure the local admin entry without displaying the value.")
    parser.add_argument("--rotate", action="store_true", help="Replace the existing local admin entry.")
    options = parser.parse_args()
    existing = ENV_FILE.read_text(encoding="utf-8-sig") if ENV_FILE.exists() else ""
    matches = list(ENTRY_LINE.finditer(existing))
    if len(matches) > 1:
        parser.error("Keep only one ADMIN_ENTRY_PATH setting in the local environment.")
    if matches and matches[0].group(1).strip() and not options.rotate:
        print("Existing admin entry retained.")
        return

    entry = "ADMIN_ENTRY_PATH=/" + secrets.token_urlsafe(32)
    if matches:
        updated = ENTRY_LINE.sub(lambda _: entry, existing)
    else:
        updated = existing.rstrip("\n") + ("\n" if existing else "") + entry
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ENV_FILE.parent, prefix=".env.", delete=False) as file:
        file.write(updated.rstrip("\n") + "\n")
        temp = Path(file.name)
    try:
        os.chmod(temp, 0o600)
        temp.replace(ENV_FILE)
    finally:
        temp.unlink(missing_ok=True)
    print("Admin entry saved to the local environment.")


if __name__ == "__main__":
    main()
