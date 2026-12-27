from datetime import datetime
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from transactions.models import Category, Description, Transaction
from transactions.serializers import MAX_RECURRENCES

PASSWORD = 'senha-ficticia-de-teste'
LOGIN_LIMIT = 5


class BaseTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser('casa', password=PASSWORD)
        cls.expense = Category.objects.create(name='Moradia', type='e')
        cls.revenue = Category.objects.create(name='Renda', type='r')
        cls.rent = Description.objects.create(category=cls.expense, name='Aluguel')
        cls.salary = Description.objects.create(category=cls.revenue, name='Salário')

    def setUp(self):
        cache.clear()
        self.client.force_authenticate(self.user)

    def create_transaction(self, **kwargs):
        data = {
            'user': self.user,
            'description': self.rent,
            'category': self.expense,
            'amount': Decimal('10.00'),
            **kwargs,
        }
        return Transaction.objects.create(**data)


class AuthenticationTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(None)
        self.credentials = {'username': self.user.username, 'password': PASSWORD}

    def test_anonymous_is_rejected(self):
        for name in ('category-list', 'description-list', 'transaction-list'):
            with self.subTest(name):
                self.assertEqual(self.client.get(reverse(name)).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_without_model_permission_cannot_write(self):
        self.client.force_authenticate(User.objects.create_user('visitante', password=PASSWORD))
        response = self.client.post(reverse('category-list'), {'name': 'X', 'type': 'e'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_access_token_from_refresh_gives_access(self):
        tokens = self.client.post(reverse('token_obtain_pair'), self.credentials).data
        access = self.client.post(reverse('token_refresh'), {'refresh': tokens['refresh']}).data['access']
        response = self.client.get(reverse('category-list'), HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_revoked_refresh_token_is_rejected(self):
        refresh = RefreshToken.for_user(self.user)
        refresh.blacklist()
        response = self.client.post(reverse('token_refresh'), {'refresh': str(refresh)})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_api_login_is_throttled_even_with_forged_forwarded_ip(self):
        url = reverse('token_obtain_pair')
        wrong = {**self.credentials, 'password': 'errada'}
        for i in range(LOGIN_LIMIT):
            response = self.client.post(url, wrong, HTTP_X_FORWARDED_FOR=f'10.0.0.{i}')
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        response = self.client.post(url, self.credentials, HTTP_X_FORWARDED_FOR='10.0.0.99')
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_admin_login_works_and_is_throttled(self):
        url = reverse('admin:login')
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        response = self.client.post(url, self.credentials, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.client.logout()
        for _ in range(LOGIN_LIMIT - 1):
            self.client.post(url, {'username': 'casa', 'password': 'errada'}, format='multipart')
        response = self.client.post(url, self.credentials, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class CategoryAndDescriptionTests(BaseTestCase):
    def test_crud(self):
        response = self.client.post(reverse('category-list'), {'name': 'Lazer', 'type': 'e'})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        url = reverse('category-detail', args=[response.data['id']])
        self.assertEqual(self.client.patch(url, {'name': 'Diversão'}).data['name'], 'Diversão')
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)

    def test_deleting_item_in_use_returns_conflict(self):
        self.create_transaction()
        for url in (
            reverse('category-detail', args=[self.expense.id]),
            reverse('description-detail', args=[self.rent.id]),
        ):
            with self.subTest(url):
                self.assertEqual(self.client.delete(url).status_code, status.HTTP_409_CONFLICT)

    def test_filter_descriptions_by_category(self):
        response = self.client.get(reverse('description-list') + '?category=Renda')
        self.assertEqual([item['name'] for item in response.data], ['Salário'])

    def test_description_list_does_not_repeat_queries(self):
        with self.assertNumQueries(1):
            self.client.get(reverse('description-list'))


class TransactionTests(BaseTestCase):
    url = '/api/v1/transactions/'

    def test_create_uses_authenticated_user_and_description_category(self):
        response = self.client.post(self.url, {
            'description': self.rent.id,
            'category': self.revenue.id,
            'amount': '1500.50',
            'date': '2025-05-15',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        transaction = Transaction.objects.get()
        self.assertEqual(transaction.user, self.user)
        self.assertEqual(transaction.category, self.expense)
        self.assertEqual(timezone.localtime(transaction.date).date().isoformat(), '2025-05-15')

    def test_changing_description_updates_category(self):
        transaction = self.create_transaction()
        self.client.patch(f'{self.url}{transaction.id}/', {'description': self.salary.id})
        transaction.refresh_from_db()
        self.assertEqual(transaction.category, self.revenue)

    def test_invalid_amounts_are_rejected(self):
        for amount in ('NaN', 'Infinity', '-1', '0', '1.234', '123456789.00', 'abc'):
            with self.subTest(amount):
                response = self.client.post(self.url, {'description': self.rent.id, 'amount': amount})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_is_paginated_without_repeating_queries(self):
        for _ in range(3):
            self.create_transaction()
        with self.assertNumQueries(2):
            response = self.client.get(self.url + '?limit=2&offset=0')
        self.assertEqual(response.data['count'], 3)
        self.assertEqual(len(response.data['results']), 2)

    def test_filter_by_period_uses_local_timezone(self):
        def at(*args):
            return timezone.make_aware(datetime(*args))
        self.create_transaction(date=at(2025, 6, 30, 23, 59))
        first = self.create_transaction(date=at(2025, 7, 1))
        last = self.create_transaction(date=at(2025, 7, 31, 23, 59))
        self.create_transaction(date=at(2025, 8, 1))
        response = self.client.get(
            self.url + '?ge(date,2025-07-01T00:00:00-03:00)&lt(date,2025-08-01T00:00:00-03:00)&ordering(-date)'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual([item['id'] for item in response.data['results']], [last.id, first.id])

    def test_top_descriptions(self):
        self.create_transaction()
        self.create_transaction()
        self.create_transaction(description=self.salary, category=self.revenue)
        response = self.client.get(self.url + 'top-descriptions/')
        self.assertEqual([(i['description__name'], i['total']) for i in response.data], [('Aluguel', 2), ('Salário', 1)])

    def test_str(self):
        self.assertEqual(str(self.create_transaction()), 'Aluguel - 10.00')

    def test_admin_pages_open(self):
        transaction = self.create_transaction()
        self.client.force_login(self.user)
        for url in (
            reverse('admin:transactions_transaction_changelist'),
            reverse('admin:transactions_transaction_change', args=[transaction.id]),
            reverse('admin:transactions_category_changelist'),
            reverse('admin:transactions_description_changelist'),
        ):
            with self.subTest(url):
                self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)


class RecurringTests(BaseTestCase):
    url = '/api/v1/transactions/recurring/'
    delete_url = '/api/v1/transactions/delete-from-date/'

    def create_recurring(self, **kwargs):
        data = {'description': self.rent.id, 'amount': '100', 'date': '2025-01-31', 'repeat': 3, **kwargs}
        return self.client.post(self.url, data)

    def local_dates(self):
        return [timezone.localtime(t.date).date().isoformat() for t in Transaction.objects.all()]

    def test_creates_one_per_month(self):
        response = self.create_recurring()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(self.local_dates(), ['2025-01-31', '2025-02-28', '2025-03-31'])
        self.assertEqual(set(Transaction.objects.values_list('recurrence_id', flat=True)), {response.data['recurrence_id']})

    def test_zero_uses_maximum(self):
        self.assertEqual(self.create_recurring(repeat=0).data['count'], MAX_RECURRENCES)
        self.assertEqual(Transaction.objects.count(), MAX_RECURRENCES)

    def test_invalid_input_is_rejected(self):
        for invalid in (
            {'repeat': MAX_RECURRENCES + 1}, {'repeat': -1}, {'repeat': 'abc'},
            {'date': '31/01/2025'}, {'date': '9999-12-01'}, {'amount': '-5'},
        ):
            with self.subTest(invalid):
                self.assertEqual(self.create_recurring(**invalid).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Transaction.objects.exists())

    def test_delete_affects_only_the_same_recurrence_from_the_date(self):
        self.create_recurring()
        reference = Transaction.objects.last()
        self.create_recurring()
        single = self.create_transaction(
            amount=Decimal('100'), date=timezone.make_aware(datetime(2025, 3, 31))
        )
        response = self.client.delete(self.delete_url, {'original_id': reference.id, 'from_date': '2025-02-28'})
        self.assertEqual(response.data['count'], 2)
        self.assertEqual(Transaction.objects.filter(recurrence_id=reference.recurrence_id).count(), 1)
        self.assertEqual(Transaction.objects.count(), 5)
        self.assertTrue(Transaction.objects.filter(id=single.id).exists())

    def test_delete_rejects_invalid_reference(self):
        single = self.create_transaction()
        for data, expected in (
            ({'original_id': single.id, 'from_date': '2025-01-01'}, status.HTTP_400_BAD_REQUEST),
            ({'original_id': 999, 'from_date': '2025-01-01'}, status.HTTP_404_NOT_FOUND),
            ({'original_id': single.id, 'from_date': 'x'}, status.HTTP_400_BAD_REQUEST),
            ({}, status.HTTP_400_BAD_REQUEST),
        ):
            with self.subTest(data):
                self.assertEqual(self.client.delete(self.delete_url, data).status_code, expected)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_filter_only_recurring(self):
        self.create_recurring()
        self.create_transaction()
        response = self.client.get('/api/v1/transactions/?ne(recurrence_id,null())')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data['count'], 3)
