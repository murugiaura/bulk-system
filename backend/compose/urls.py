from django.urls import path

from .history_views import (
    MessageDetailView,
    MessageHistoryListView,
    MessageHistorySummaryView,
    MessageRecipientExportView,
    MessageRecipientListView,
)
from .views import (
    ComposePreviewView,
    ComposeSendView,
    DeliveryReportView,
    MessageReportView,
    MessageRetryView,OnfonDeliveryReportView
)

urlpatterns = [
    path("preview/", ComposePreviewView.as_view(), name="compose-preview"),
    path("send/", ComposeSendView.as_view(), name="compose-send"),
    path("messages/<int:pk>/", MessageReportView.as_view(), name="compose-message-report"),
    path("history/", MessageHistoryListView.as_view(), name="compose-history"),
    path("history/summary/", MessageHistorySummaryView.as_view(), name="compose-history-summary"),
    path("history/<int:pk>/", MessageDetailView.as_view(), name="compose-history-detail"),
    path(
        "history/<int:pk>/recipients/",
        MessageRecipientListView.as_view(),
        name="compose-history-recipients",
    ),
    path(
        "history/<int:pk>/export/",
        MessageRecipientExportView.as_view(),
        name="compose-history-export",
    ),
    path("history/<int:pk>/retry/", MessageRetryView.as_view(), name="compose-history-retry"),
    path("delivery-reports/<str:token>/", DeliveryReportView.as_view(), name="delivery-reports"),
        path(
        "delivery-reports/onfon/<str:token>/",
        OnfonDeliveryReportView.as_view(),
        name="onfon-delivery-reports",
    ),
]