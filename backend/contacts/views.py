import re

from django.db import transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Contact
from .serializers import ContactSerializer
from .utils import normalize_kenyan_phone

MAX_IMPORT_ROWS = 10000


class ContactPagination(PageNumberPagination):
    page_size = 20                      # default contacts per page
    page_size_query_param = "page_size" # lets the frontend ask for a different size
    max_page_size = 100                 # but never more than 100


class ContactViewSet(viewsets.ModelViewSet):
    queryset = Contact.objects.all()
    serializer_class = ContactSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = ContactPagination

    def get_queryset(self):
        queryset = Contact.objects.all()
        params = self.request.query_params

        # ?source=manual or ?source=imported
        source = params.get("source")
        if source in (Contact.Source.MANUAL, Contact.Source.IMPORTED):
            queryset = queryset.filter(source=source)

        # ?search=... matches the name OR the phone number
        search = params.get("search", "").strip()
        if search:
            condition = Q(name__icontains=search)

            digits = re.sub(r"\D", "", search)  # keep only the digits
            # Phones are stored as +2547XXXXXXXX, so drop a leading 254 or 0
            if digits.startswith("254"):
                digits = digits[3:]
            elif digits.startswith("0"):
                digits = digits[1:]
            if digits:
                condition |= Q(phone__contains=digits)

            queryset = queryset.filter(condition)

        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
        
    @action(detail=False, methods=["get"])
    def summary(self, request):
        counts = Contact.objects.aggregate(
            total=Count("id"),
            manual=Count("id", filter=Q(source=Contact.Source.MANUAL)),
            imported=Count("id", filter=Q(source=Contact.Source.IMPORTED)),
        )
        return Response(counts)  # e.g. {"total": 135, "manual": 12, "imported": 123}   

    @action(detail=False, methods=["post"], url_path="import")
    def import_contacts(self, request):
        rows = request.data.get("contacts")

        if not isinstance(rows, list) or not rows:
            return Response(
                {"detail": "No contacts were provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(rows) > MAX_IMPORT_ROWS:
            return Response(
                {"detail": f"You can import at most {MAX_IMPORT_ROWS} contacts at a time."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        candidate_phones = {
            normalize_kenyan_phone(row.get("phone", "")) for row in rows
        } - {None}
        existing_phones = set(
            Contact.objects.filter(phone__in=candidate_phones).values_list("phone", flat=True)
        )

        seen_in_file = set()
        to_create, invalid, duplicates = [], [], []

        for index, row in enumerate(rows, start=2):
            row_number = row.get("row", index)
            name = str(row.get("name") or "").strip()
            raw_phone = str(row.get("phone") or "").strip()
            phone = normalize_kenyan_phone(raw_phone)
            problem = {"row": row_number, "name": name, "phone": raw_phone}

            if len(name) < 2:
                invalid.append({**problem, "reason": "Missing or too-short name"})
            elif not phone:
                invalid.append({**problem, "reason": "Invalid phone number"})
            elif phone in existing_phones:
                duplicates.append({**problem, "reason": "Already in your contacts"})
            elif phone in seen_in_file:
                duplicates.append({**problem, "reason": "Repeated in this file"})
            else:
                seen_in_file.add(phone)
                to_create.append(
                    Contact(
                        name=name[:150],
                        phone=phone,
                        source=Contact.Source.IMPORTED,
                        created_by=request.user,
                    )
                )

        with transaction.atomic():
            Contact.objects.bulk_create(to_create, ignore_conflicts=True)

        return Response(
            {
                "imported": len(to_create),
                "duplicates": duplicates,
                "invalid": invalid,
            },
            status=status.HTTP_201_CREATED,
        )