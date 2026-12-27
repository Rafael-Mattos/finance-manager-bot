from rest_framework import serializers
from transactions.models import (
    Category,
    Description,
    Transaction
)

MAX_RECURRENCES = 1200


class CategoryModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'


class DescriptionListModelSerializer(serializers.ModelSerializer):
    category = CategoryModelSerializer(read_only=True)

    class Meta:
        model = Description
        fields = '__all__'


class DescriptionModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Description
        fields = '__all__'


class TransactionListModelSerializer(serializers.ModelSerializer):
    category = CategoryModelSerializer(read_only=True)
    description = DescriptionModelSerializer(read_only=True)

    class Meta:
        model = Transaction
        fields = '__all__'


class TransactionModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = '__all__'
        read_only_fields = ('user', 'category', 'recurrence_id')


class RecurringTransactionSerializer(serializers.ModelSerializer):
    date = serializers.DateField()
    repeat = serializers.IntegerField(min_value=0, max_value=MAX_RECURRENCES, default=0)

    class Meta:
        model = Transaction
        fields = ('description', 'amount', 'obs', 'date', 'repeat')


class DeleteFromDateSerializer(serializers.Serializer):
    original_id = serializers.IntegerField()
    from_date = serializers.DateField()
