from rest_framework import serializers

from core.validators import validate_image


class BaseModelSerializer(serializers.ModelSerializer):
    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, 'updated_at'])
        return instance


class CloudinaryImageField(serializers.ImageField):
    def __init__(self, **kwargs):
        kwargs.setdefault('validators', [validate_image])
        super().__init__(**kwargs)

    def to_representation(self, value):
        if not value:
            return None
        return value.url
