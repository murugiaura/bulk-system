from datetime import date, datetime, time, timedelta
import csv

from django.http import StreamingHttpResponse
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from contacts.utils import phone_search_digits

from .models import Message, MessageRecipient
from .serializers import (
    MessageDetailSerializer,
    MessageHistorySerializer,
    MessageRecipientSerializer,
)

RecipientStatus = MessageRecipient.Status


class HistoryPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50


def _parse_date(params, name):
    value = params.get(name)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({name: "Use the format YYYY-MM-DD."})


def _start_of_day(day):
    """Midnight at the start of this date, in Kenyan time."""
    return timezone.make_aware(datetime.combine(day, time.min))


def filter_messages(params):
    """Messages matching ?search=, ?status=, ?date_from= and ?date_to=."""
    queryset = Message.objects.all()

    search = params.get("search", "").strip()
    if search:
        queryset = queryset.filter(body__icontains=search)

    status = params.get("status")
    if status in Message.Status.values:
        queryset = queryset.filter(status=status)

    date_from = _parse_date(params, "date_from")
    date_to = _parse_date(params, "date_to")
    if date_from and date_to and date_from > date_to:
        raise ValidationError({"date_from": "The start date must not be after the end date."})
    if date_from:
        queryset = queryset.filter(created_at__gte=_start_of_day(date_from))
    if date_to:  # include the whole of the "to" day
        queryset = queryset.filter(created_at__lt=_start_of_day(date_to + timedelta(days=1)))

    return queryset

def annotated_messages(queryset):
    """Attach delivered / submitted / failed / queued counts to each message."""

    def count(status):
        return Count("recipients", filter=Q(recipients__status=status))

    return queryset.select_related("created_by").annotate(
        delivered_count=count(RecipientStatus.DELIVERED),
        submitted_count=count(RecipientStatus.SUBMITTED),
        failed_count=count(RecipientStatus.FAILED),
        queued_count=count(RecipientStatus.QUEUED),
    )


class MessageHistoryListView(generics.ListAPIView):
    serializer_class = MessageHistorySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = HistoryPagination

    def get_queryset(self):
        return annotated_messages(filter_messages(self.request.query_params)).order_by("-created_at")

        return (
            filter_messages(self.request.query_params)
            .select_related("created_by")
            .annotate(
                delivered_count=count(RecipientStatus.DELIVERED),
                submitted_count=count(RecipientStatus.SUBMITTED),
                failed_count=count(RecipientStatus.FAILED),
                queued_count=count(RecipientStatus.QUEUED),
            )
            .order_by("-created_at")
        )


class MessageHistorySummaryView(APIView):
    """Totals for the same filters as the list, across ALL pages."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        messages = filter_messages(request.query_params)

        totals = MessageRecipient.objects.filter(message__in=messages).aggregate(
            recipients=Count("id"),
            delivered=Count("id", filter=Q(status=RecipientStatus.DELIVERED)),
            submitted=Count("id", filter=Q(status=RecipientStatus.SUBMITTED)),
            failed=Count("id", filter=Q(status=RecipientStatus.FAILED)),
            queued=Count("id", filter=Q(status=RecipientStatus.QUEUED)),
        )
        return Response({"messages": messages.count(), **totals})
    
class MessageDetailView(generics.RetrieveAPIView):
    serializer_class = MessageDetailSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return annotated_messages(Message.objects.all())


class RecipientPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
    
def filter_recipients(message, params):
    """A message's recipients matching ?status= and ?search=."""
    queryset = message.recipients.all()

    status = params.get("status")
    if status in RecipientStatus.values:
        queryset = queryset.filter(status=status)

    search = params.get("search", "").strip()
    if search:
        condition = Q(name__icontains=search)
        digits = phone_search_digits(search)
        if digits:
            condition |= Q(phone__contains=digits)
        queryset = queryset.filter(condition)

    return queryset.order_by("name", "id")    


class MessageRecipientListView(generics.ListAPIView):
    """Every recipient of one message, with search and a status filter."""

    serializer_class = MessageRecipientSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = RecipientPagination

    def get_queryset(self):
        message = get_object_or_404(Message, pk=self.kwargs["pk"])
        return filter_recipients(message, self.request.query_params)
    
class _Echo:
    """Lets csv.writer hand each row straight back to us instead of storing it."""

    def write(self, value):
        return value


def safe_cell(value):
    """Stop spreadsheet programs from running text such as =CMD(...) as a formula."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _local(moment):
    return timezone.localtime(moment).strftime("%Y-%m-%d %H:%M") if moment else ""


class MessageRecipientExportView(APIView):
    """A CSV report of a message's recipients (same filters as the recipient list)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        message = get_object_or_404(Message, pk=pk)
        recipients = filter_recipients(message, request.query_params)
        writer = csv.writer(_Echo())

        def rows():
            yield "\ufeff"  # lets Excel read the file as UTF-8
            yield writer.writerow(
                ["Name", "Phone", "Status", "Details", "Cost", "Accepted at", "Delivered at"]
            )
            for r in recipients.iterator(chunk_size=500):
                yield writer.writerow(
                    [
                        safe_cell(r.name),
                        r.phone,
                        r.status,
                        safe_cell(r.failure_reason or r.provider_status),
                        safe_cell(r.cost),
                        _local(r.submitted_at),
                        _local(r.delivered_at),
                    ]
                )

        response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="message-{message.id}-recipients.csv"'
        return response   