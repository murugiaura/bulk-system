from django.urls import path

from .views import ComposePreviewView, ComposeSendView, DeliveryReportView, MessageReportView

urlpatterns = [
    path("preview/", ComposePreviewView.as_view(), name="compose-preview"),
    path("send/", ComposeSendView.as_view(), name="compose-send"),
    path("messages/<int:pk>/", MessageReportView.as_view(), name="compose-message-report"),
    path("delivery-reports/<str:token>/", DeliveryReportView.as_view(), name="delivery-reports"),
]