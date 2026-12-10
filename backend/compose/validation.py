from contacts.models import Contact
from contacts.utils import normalize_kenyan_phone

from .sms import MAX_SEGMENTS, analyze_sms


def validate_send_request(data):
    """Check a compose request. Returns errors, a summary, and the valid recipients."""
    errors = {}

    # ---------- Message ----------
    message = data.get("message")
    if not isinstance(message, str):
        message = ""
    analysis = analyze_sms(message)

    if not message.strip():
        errors["message"] = "Write a message before sending."
    elif analysis["segments"] > MAX_SEGMENTS:
        errors["message"] = (
            f"Your message is {analysis['segments']} SMS parts long. "
            f"The maximum is {MAX_SEGMENTS}. Shorten it by about "
            f"{max(1, analysis['over_limit_by'])} characters."
        )

    # ---------- Recipients ----------
    all_contacts = data.get("all_contacts") is True
    contact_ids = data.get("contact_ids") or []

    if not all_contacts and (
        not isinstance(contact_ids, list)
        or not all(type(i) is int for i in contact_ids)
    ):
        errors["recipients"] = "Recipients must be a list of contact IDs."
        contact_ids = []

    if all_contacts:
        queryset = Contact.objects.all()
    else:
        queryset = Contact.objects.filter(id__in=set(contact_ids))

    found = list(queryset.values("id", "name", "phone"))
    found_ids = {c["id"] for c in found}
    missing_count = 0 if all_contacts else len(set(contact_ids) - found_ids)

    valid, invalid = [], []
    for contact in found:
        phone = normalize_kenyan_phone(contact["phone"])
        if phone:
            valid.append({**contact, "phone": phone})
        else:
            invalid.append(contact)

    if not valid and "recipients" not in errors:
        errors["recipients"] = "Select at least one recipient with a valid phone number."

    summary = {
        "recipient_count": len(valid),
        "missing_count": missing_count,      # selected, but deleted since
        "invalid_numbers": invalid[:20],     # first 20, for display
        "invalid_count": len(invalid),
        "encoding": analysis["encoding"],
        "characters": analysis["characters"],
        "segments": analysis["segments"],
        "total_units": len(valid) * analysis["segments"],
        "max_segments": MAX_SEGMENTS,
    }

    return {"is_valid": not errors, "errors": errors, "summary": summary, "recipients": valid}