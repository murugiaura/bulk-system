import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

import requests
from django.conf import settings as s

print("Username:", s.AFRICASTALKING_USERNAME, "| Sandbox mode:", s.AFRICASTALKING_SANDBOX)

url = "https://api.africastalking.com/version1/messaging"
response = requests.post(
    url,
    data={
        "username": s.AFRICASTALKING_USERNAME,
        "to": "+254743935059",   # your number
        "message": "Test",
    },
    headers={"apiKey": s.AFRICASTALKING_API_KEY, "Accept": "application/json"},
    timeout=30,
)
print("HTTP status:", response.status_code)
print(response.text)