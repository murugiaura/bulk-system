import re


def normalize_kenyan_phone(value):
    """Convert a Kenyan phone number to +254XXXXXXXXX format.
    Returns None if the number is not valid."""
    cleaned = re.sub(r"[\s\-()]", "", str(value))

    if re.fullmatch(r"0[17]\d{8}", cleaned):      # 0712345678
        return "+254" + cleaned[1:]
    if re.fullmatch(r"254[17]\d{8}", cleaned):    # 254712345678
        return "+" + cleaned
    if re.fullmatch(r"\+254[17]\d{8}", cleaned):  # +254712345678
        return cleaned
    if re.fullmatch(r"[17]\d{8}", cleaned):       # 712345678
        return "+254" + cleaned

    return None