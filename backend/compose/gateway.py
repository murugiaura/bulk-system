import requests
from django.conf import settings

# Africa's Talking status codes for each number in a send request
SUCCESS_CODES = {100, 101, 102}  # Processed, Sent, Queued
FAILURE_MESSAGES = {
    401: "Held by the provider's risk checks",
    402: "Invalid sender ID",
    403: "Invalid phone number",
    404: "Unsupported number type",
    405: "Insufficient SMS balance",
    406: "Recipient has blocked messages from this sender",
    407: "Could not route the message",
    409: "Rejected because of Do-Not-Disturb settings",
    500: "Provider internal error",
    501: "Gateway error",
    502: "Rejected by the gateway",
}
INSUFFICIENT_BALANCE = 405
REQUEST_TIMEOUT = 30  # seconds


class GatewayError(Exception):
    """The request as a whole failed (network problem, wrong API key, etc.)."""


def _endpoint():
    host = "api.sandbox.africastalking.com" if settings.AFRICASTALKING_SANDBOX else "api.africastalking.com"
    return f"https://{host}/version1/messaging"


def _send_africastalking(phones, message):
    """Send one message to a list of numbers.
    Returns (per-number results, provider's summary text)."""
    data = {
        "username": settings.AFRICASTALKING_USERNAME,
        "to": ",".join(phones),
        "message": message,
        "bulkSMSMode": 1,
        "enqueue": 1,
    }
    if settings.AFRICASTALKING_SENDER_ID:
        data["from"] = settings.AFRICASTALKING_SENDER_ID

    headers = {"apiKey": settings.AFRICASTALKING_API_KEY, "Accept": "application/json"}

    try:
        response = requests.post(_endpoint(), data=data, headers=headers, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise GatewayError(f"Could not reach Africa's Talking: {exc}") from exc

    if response.status_code not in (200, 201):
        raise GatewayError(
            f"Africa's Talking returned HTTP {response.status_code}: {response.text[:300]}"
        )

    try:
        data = response.json()["SMSMessageData"]
        return data.get("Recipients", []), data.get("Message", "")
    except (ValueError, KeyError) as exc:
        raise GatewayError(f"Unexpected response from Africa's Talking: {response.text[:300]}") from exc
def _send_onfon(phones, message):
    """Send through Onfon Media. Returns the same shape as the Africa's Talking sender,
    so services.py doesn't need to know which provider is in use."""
    payload = {
        "SenderId": settings.ONFON_SENDER_ID,
        "MessageParameters": [{"Number": p.lstrip("+"), "Text": message} for p in phones],
        "ApiKey": settings.ONFON_API_KEY,
        "ClientId": settings.ONFON_CLIENT_ID,
    }
    headers = {"Content-Type": "application/json", "AccessKey": settings.ONFON_ACCESS_KEY}

    try:
        response = requests.post(
            settings.ONFON_API_URL, json=payload, headers=headers, timeout=REQUEST_TIMEOUT
        )
    except requests.RequestException as exc:
        raise GatewayError(f"Could not reach Onfon Media: {exc}") from exc

    if response.status_code not in (200, 201):
        raise GatewayError(f"Onfon returned HTTP {response.status_code}: {response.text[:300]}")

    try:
        body = response.json()
    except ValueError as exc:
        raise GatewayError(f"Unexpected response from Onfon: {response.text[:300]}") from exc

    # The whole request was refused (wrong key, no credit, and so on)
    if str(body.get("ErrorCode")) != "0":
        reason = body.get("ErrorDescription") or str(body)[:300]
        raise GatewayError(f"Onfon rejected the request: {reason}")

    results = []
    for item in body.get("Data") or []:
        number = "+" + str(item.get("MobileNumber", "")).lstrip("+")
        description = item.get("MessageErrorDescription") or ""

        if str(item.get("MessageErrorCode")) == "0":
            results.append(
                {
                    "number": number,
                    "statusCode": 101,  # our code for "accepted"
                    "status": "Success",
                    "messageId": item.get("MessageId"),
                    "cost": "",
                }
            )
        else:
            lowered = description.lower()
            insufficient = "balance" in lowered or "credit" in lowered
            results.append(
                {
                    "number": number,
                    "statusCode": INSUFFICIENT_BALANCE if insufficient else 1000,
                    "status": description or "Rejected by Onfon",
                    "messageId": None,
                    "cost": "",
                }
            )

    summary = body.get("ErrorDescription")
    return results, "" if summary in (None, "null") else summary


def send_sms(phones, message):
    """The one function the rest of the app calls. Picks the provider from settings."""
    if settings.SMS_PROVIDER == "onfon":
        return _send_onfon(phones, message)
    return _send_africastalking(phones, message)   