from django.contrib import admin

from .models import Message, MessageRecipient,DeliveryReportLog


class MessageRecipientInline(admin.TabularInline):
    model = MessageRecipient
    extra = 0
    readonly_fields = [f.name for f in MessageRecipient._meta.fields]
    can_delete = False


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "recipient_count", "segments", "created_by", "created_at")
    list_filter = ("status",)
    inlines = [MessageRecipientInline]


@admin.register(MessageRecipient)
class MessageRecipientAdmin(admin.ModelAdmin):
    list_display = ("phone", "name", "status", "provider_status", "failure_reason", "message")
    list_filter = ("status",)
    search_fields = ("phone", "name", "provider_message_id")
    
@admin.register(DeliveryReportLog)
class DeliveryReportLogAdmin(admin.ModelAdmin):
    list_display = ("received_at", "provider", "method", "outcome", "recipient")
    list_filter = ("provider", "outcome")
    readonly_fields = [f.name for f in DeliveryReportLog._meta.fields]
    search_fields = ("payload",)

    def has_add_permission(self, request):
        return False    