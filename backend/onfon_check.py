import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

import requests
from django.conf import settings as s

payload = {
    "SenderId": s.ONFON_SENDER_ID,
    "MessageParameters": [
        {"Number": "254743935059", "Text": "Test from Campaign HQ"},  # your own number
    ],
    "ApiKey": s.ONFON_API_KEY,
    "ClientId": s.ONFON_CLIENT_ID,
}
headers = {"Content-Type": "application/json", "AccessKey": s.ONFON_ACCESS_KEY}

response = requests.post(s.ONFON_API_URL, json=payload, headers=headers, timeout=30)
print("HTTP status:", response.status_code)
print(response.text)