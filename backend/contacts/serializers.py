from rest_framework import serializers

from .models import Contact
from .utils import normalize_kenyan_phone


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "phone", "source", "date_added", "updated_at"]
        read_only_fields = ["id", "date_added", "updated_at"]
        # We check uniqueness ourselves AFTER normalizing the number (see validate_phone)
        extra_kwargs = {"phone": {"validators": []}}

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Name must be at least 2 characters.")
        return value

    def validate_phone(self, value):
        normalized = normalize_kenyan_phone(value)
        if not normalized:
            raise serializers.ValidationError(
                "Enter a valid Kenyan phone number, e.g. 0712345678 or +254712345678."
            )

        duplicates = Contact.objects.filter(phone=normalized)
        if self.instance:  # when editing, ignore the contact being edited
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                "A contact with this phone number already exists."
            )

        return normalized