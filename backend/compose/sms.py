GSM_BASIC = (
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_EXTENDED = "^{}\\[~]|€\f"

GSM_BASIC_SET = set(GSM_BASIC)
GSM_EXTENDED_SET = set(GSM_EXTENDED)

SMS_LIMITS = {"GSM-7": (160, 153), "Unicode": (70, 67)}  # (single, each part)
MAX_SEGMENTS = 6  # our own limit per message – change here if needed


def analyze_sms(text):
    chars = list(text)  # Python splits strings by real characters
    non_gsm = sorted(
        {c for c in chars if c not in GSM_BASIC_SET and c not in GSM_EXTENDED_SET}
    )
    encoding = "GSM-7" if not non_gsm else "Unicode"

    if encoding == "GSM-7":
        units = [2 if c in GSM_EXTENDED_SET else 1 for c in chars]
    else:
        # Characters above U+FFFF (e.g. emoji) take two 16-bit units
        units = [2 if ord(c) > 0xFFFF else 1 for c in chars]

    total_units = sum(units)
    single, multi = SMS_LIMITS[encoding]

    if total_units == 0:
        segments = 0
    elif total_units <= single:
        segments = 1
    else:
        segments, used = 1, 0
        for u in units:
            if used + u > multi:
                segments += 1
                used = 0
            used += u

    return {
        "encoding": encoding,
        "characters": len(chars),
        "units": total_units,
        "segments": segments,
        "over_limit_by": max(0, total_units - MAX_SEGMENTS * multi),
        "non_gsm_chars": non_gsm,
    }