# Campaign HQ – Bulk SMS & Contacts

A campaign management platform: contact management (manual add, CSV/Excel import,
search, filtering, pagination) and bulk SMS (recipient selection, GSM-7/Unicode-aware
segment counting, validation, real sending, delivery reports, background sending).

**Stack:** React · Django REST Framework · MySQL · Celery + Redis · Africa's Talking / Onfon

## Running the backend
```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then fill in the values
python manage.py migrate
python manage.py runserver
```

## Running the frontend
```bash
cd frontend
npm install
npm run dev
```

## Tests
```bash
cd backend
python manage.py test
```

## Notes
- Sandbox credentials are the default, so nothing real is sent unless configured.
- Never commit `.env` files or contact lists.