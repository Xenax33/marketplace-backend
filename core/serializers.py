from rest_framework import serializers


class BaseModelSerializer(serializers.ModelSerializer):
    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, 'updated_at'])
        return instance
