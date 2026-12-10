from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Contact
from .utils import normalize_kenyan_phone

URL = "/api/contacts/"


# ---------------------------------------------------------------
# 1. The phone helper on its own (no database needed)
# ---------------------------------------------------------------
class NormalizePhoneTests(SimpleTestCase):
    def test_valid_formats(self):
        for raw in ["0712345678", "254712345678", "+254712345678",
                    "+254 712 345 678", "0712-345-678", "712345678"]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_kenyan_phone(raw), "+254712345678")

    def test_safaricom_01_numbers(self):
        self.assertEqual(normalize_kenyan_phone("0112345678"), "+254112345678")

    def test_invalid_formats(self):
        for raw in ["", "12345", "0812345678", "07123456789", "abc", "+255712345678"]:
            with self.subTest(raw=raw):
                self.assertIsNone(normalize_kenyan_phone(raw))


# ---------------------------------------------------------------
# Shared setup: a logged-in user for every API test
# ---------------------------------------------------------------
class ContactApiTestCase(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create(**{User.USERNAME_FIELD: "tester@example.com"})
        self.client.force_authenticate(user=self.user)

    def make(self, name, phone, source=Contact.Source.MANUAL):
        return Contact.objects.create(name=name, phone=phone, source=source)


# ---------------------------------------------------------------
# 2. Add, edit, delete, validation and duplicates
# ---------------------------------------------------------------
class ContactCrudTests(ContactApiTestCase):
    def test_requires_login(self):
        self.client.force_authenticate(user=None)  # log out
        response = self.client.get(URL)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_normalizes_phone(self):
        response = self.client.post(URL, {"name": "Jane Wanjiku", "phone": "0712345678"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["phone"], "+254712345678")
        self.assertEqual(Contact.objects.get().created_by, self.user)

    def test_create_rejects_invalid_phone(self):
        response = self.client.post(URL, {"name": "Jane Wanjiku", "phone": "12345"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone", response.data)

    def test_create_rejects_short_name(self):
        response = self.client.post(URL, {"name": "J", "phone": "0712345678"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("name", response.data)

    def test_duplicate_in_different_format_is_rejected(self):
        self.make("Jane Wanjiku", "+254712345678")
        response = self.client.post(URL, {"name": "Someone Else", "phone": "254712345678"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone", response.data)
        self.assertEqual(Contact.objects.count(), 1)

    def test_edit_keeps_own_number(self):
        contact = self.make("Jane Wanjiku", "+254712345678")
        response = self.client.patch(f"{URL}{contact.id}/", {"name": "Jane W.", "phone": "0712345678"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Jane W.")

    def test_edit_to_another_contacts_number_fails(self):
        self.make("Jane Wanjiku", "+254712345678")
        peter = self.make("Peter Otieno", "+254723456789")
        response = self.client.patch(f"{URL}{peter.id}/", {"phone": "0712345678"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete(self):
        contact = self.make("Jane Wanjiku", "+254712345678")
        response = self.client.delete(f"{URL}{contact.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Contact.objects.exists())

    def test_unknown_contact_returns_404(self):
        response = self.client.get(f"{URL}99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------
# 3. Search, filtering, pagination and summary
# ---------------------------------------------------------------
class ContactListTests(ContactApiTestCase):
    def setUp(self):
        super().setUp()
        self.make("Jane Wanjiku", "+254712345678", Contact.Source.MANUAL)
        self.make("Peter Otieno", "+254723456789", Contact.Source.IMPORTED)
        self.make("Mary Akinyi", "+254734567890", Contact.Source.IMPORTED)

    def test_search_by_name_ignores_case(self):
        response = self.client.get(URL, {"search": "jane"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Jane Wanjiku")

    def test_search_by_phone_in_any_format(self):
        for query in ["0723456789", "254723456789", "+254 723 456 789"]:
            with self.subTest(query=query):
                response = self.client.get(URL, {"search": query})
                self.assertEqual(response.data["count"], 1)
                self.assertEqual(response.data["results"][0]["name"], "Peter Otieno")

    def test_filter_by_source(self):
        self.assertEqual(self.client.get(URL, {"source": "imported"}).data["count"], 2)
        self.assertEqual(self.client.get(URL, {"source": "manual"}).data["count"], 1)
        self.assertEqual(self.client.get(URL, {"source": "nonsense"}).data["count"], 3)  # ignored

    def test_pagination(self):
        for i in range(25):
            self.make(f"Test Person {i}", f"+2547000{i:05d}")
        response = self.client.get(URL, {"page": 2, "page_size": 20})
        self.assertEqual(response.data["count"], 28)
        self.assertEqual(len(response.data["results"]), 8)

    def test_page_out_of_range_returns_404(self):
        response = self.client.get(URL, {"page": 99})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_summary_counts_everything(self):
        response = self.client.get(f"{URL}summary/", {"search": "jane"})  # search must be ignored
        self.assertEqual(response.data, {"total": 3, "manual": 1, "imported": 2})


# ---------------------------------------------------------------
# 4. Importing
# ---------------------------------------------------------------
class ContactImportTests(ContactApiTestCase):
    def test_import_report(self):
        self.make("Jane Wanjiku", "+254712345678")
        rows = [
            {"row": 2, "name": "Alice Mwangi", "phone": "0722000111"},  # valid
            {"row": 3, "name": "Brian Ochieng", "phone": "0722000111"},  # repeated in file
            {"row": 4, "name": "Carol Njoki", "phone": "123"},           # invalid phone
            {"row": 5, "name": "", "phone": "0733000222"},               # missing name
            {"row": 6, "name": "Dan Kiprop", "phone": "0712345678"},     # already in DB
        ]
        response = self.client.post(f"{URL}import/", {"contacts": rows}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["imported"], 1)
        self.assertEqual(len(response.data["duplicates"]), 2)
        self.assertEqual(len(response.data["invalid"]), 2)
        self.assertEqual(Contact.objects.get(name="Alice Mwangi").source, Contact.Source.IMPORTED)

    def test_import_rejects_empty_list(self):
        response = self.client.post(f"{URL}import/", {"contacts": []}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_import_rejects_wrong_shape(self):
        response = self.client.post(f"{URL}import/", {"contacts": "not a list"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)