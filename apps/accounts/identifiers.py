import re
import unicodedata


STUDENT_NUMBER = r"^[0-9]{10}$"
PROFESSOR_CODE = r"^[A-Z0-9][A-Z0-9_-]{0,31}$"
STAFF_LOGIN = r"^[a-z0-9][a-z0-9_.-]{0,63}$"
DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_identifier(value):
    return unicodedata.normalize("NFKC", value).translate(DIGIT_TRANSLATION).strip()


def login_name_for(role, identifier):
    value = normalize_identifier(identifier)
    if role == "STUDENT" and re.fullmatch(STUDENT_NUMBER, value):
        return f"student:{value}"
    if role == "PROFESSOR":
        value = value.upper()
        if re.fullmatch(PROFESSOR_CODE, value):
            return f"professor:{value}"
    if role in {"ADMIN", "SUPPORTER"}:
        value = value.lower()
        if re.fullmatch(STAFF_LOGIN, value):
            return value
    return None
