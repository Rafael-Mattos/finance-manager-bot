from datetime import datetime, time
import uuid

from dateutil.relativedelta import relativedelta
from dj_rql.drf import RQLFilterBackend
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from transactions.filters import (
    CategoryFilterClass,
    DescriptionFilterClass,
    TransactionFilterClass
)
from transactions.mixins import ProtectedDestroyMixin
from transactions.models import (
    Category,
    Description,
    Transaction
)
from transactions.pagination import TransactionPagination
from transactions.serializers import (
    MAX_RECURRENCES,
    CategoryModelSerializer,
    DeleteFromDateSerializer,
    DescriptionModelSerializer,
    DescriptionListModelSerializer,
    RecurringTransactionSerializer,
    TransactionModelSerializer,
    TransactionListModelSerializer
)

TOP_DESCRIPTIONS_LIMIT = 10


def start_of_day(date):
    return timezone.make_aware(datetime.combine(date, time.min))


class CategoryModelViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategoryModelSerializer
    filter_backends = [RQLFilterBackend]
    rql_filter_class = CategoryFilterClass


class DescriptionModelViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Description.objects.select_related('category')
    serializer_class = DescriptionModelSerializer
    filter_backends = [RQLFilterBackend]
    rql_filter_class = DescriptionFilterClass

    def get_serializer_class(self):
        if self.action in ('list', 'retrieve'):
            return DescriptionListModelSerializer

        return DescriptionModelSerializer


class TransactionModelViewSet(viewsets.ModelViewSet):
    queryset = Transaction.objects.select_related('category', 'description')
    serializer_class = TransactionModelSerializer
    filter_backends = [RQLFilterBackend]
    rql_filter_class = TransactionFilterClass
    pagination_class = TransactionPagination

    def perform_create(self, serializer):
        description = serializer.validated_data['description']
        serializer.save(user=self.request.user, category=description.category)

    def perform_update(self, serializer):
        description = serializer.validated_data.get('description')

        if description:
            serializer.save(category=description.category)
        else:
            serializer.save()

    def get_serializer_class(self):
        if self.action in ('list', 'retrieve'):
            return TransactionListModelSerializer

        return TransactionModelSerializer

    @action(detail=False, methods=['get'], url_path='top-descriptions')
    def top_descriptions(self, request):
        result = (
            Transaction.objects.filter(user=request.user)
            .values(
                'category__id',
                'category__name',
                'description__id',
                'description__name',
            )
            .annotate(total=Count('id'))
            .order_by('-total', 'description__name')[:TOP_DESCRIPTIONS_LIMIT]
        )

        return Response(result)

    @action(detail=False, methods=['post'], url_path='recurring')
    def create_recurring(self, request):
        serializer = RecurringTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        repeat = data['repeat'] or MAX_RECURRENCES
        recurrence_id = uuid.uuid4()

        try:
            dates = [start_of_day(data['date'] + relativedelta(months=i)) for i in range(repeat)]
        except (ValueError, OverflowError):
            raise ValidationError({'date': 'As repetições ultrapassam a data máxima permitida.'})

        Transaction.objects.bulk_create([
            Transaction(
                user=request.user,
                description=data['description'],
                category=data['description'].category,
                amount=data['amount'],
                obs=data.get('obs'),
                date=date,
                recurrence_id=recurrence_id,
            )
            for date in dates
        ])

        return Response(
            {'detail': f'{repeat} lançamentos criados.', 'count': repeat, 'recurrence_id': recurrence_id},
            status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=['delete'], url_path='delete-from-date')
    def delete_from_date(self, request):
        serializer = DeleteFromDateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        original = get_object_or_404(
            Transaction,
            id=serializer.validated_data['original_id'],
            user=request.user
        )
        if original.recurrence_id is None:
            raise ValidationError({'original_id': 'Este lançamento não é recorrente.'})

        count, _ = Transaction.objects.filter(
            user=request.user,
            recurrence_id=original.recurrence_id,
            date__gte=start_of_day(serializer.validated_data['from_date'])
        ).delete()

        return Response({'detail': f'{count} lançamentos excluídos.', 'count': count})
