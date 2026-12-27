from datetime import date, datetime
from decimal import Decimal
import uuid

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from transactions.models import Category, Description, Transaction

from dashboard.evolution import Evolution, nice_step
from dashboard.forms import PAGE_SIZE
from dashboard.periods import PRESETS, PeriodChoices, current_month, custom_period, last_month
from dashboard.summary import COLOR_COUNT, OTHER_COLOR, category_colors

CUSTOM_JULY = {'period': 'custom', 'start': '2025-07-01', 'end': '2025-07-31'}


class PeriodTests(SimpleTestCase):
    def test_current_month_compares_the_same_days(self):
        period = current_month(date(2025, 3, 31))
        self.assertEqual((period.start, period.end), (date(2025, 3, 1), date(2025, 3, 31)))
        self.assertEqual((period.previous_start, period.previous_end), (date(2025, 2, 1), date(2025, 2, 28)))
        self.assertEqual(period.comparison, 'nos mesmos dias de fevereiro')

    def test_last_month_crosses_the_year(self):
        period = last_month(date(2025, 1, 10))
        self.assertEqual((period.start, period.end), (date(2024, 12, 1), date(2024, 12, 31)))
        self.assertEqual((period.previous_start, period.previous_end), (date(2024, 11, 1), date(2024, 11, 30)))

    def test_last_months(self):
        period = PRESETS[PeriodChoices.QUARTER](date(2025, 2, 10))
        self.assertEqual((period.start, period.previous_start), (date(2024, 12, 1), date(2024, 9, 1)))
        self.assertEqual(period.previous_end, date(2024, 11, 10))

    def test_custom_period_compares_the_same_length(self):
        period = custom_period(date(2025, 7, 1), date(2025, 7, 10))
        self.assertEqual((period.previous_start, period.previous_end), (date(2025, 6, 21), date(2025, 6, 30)))


class EvolutionTests(SimpleTestCase):
    def build(self, start, end, totals=None):
        return Evolution(totals or {}, custom_period(start, end))

    def test_grain_follows_the_length(self):
        for end, unit, columns in (
            (date(2025, 1, 31), 'dia', 31),
            (date(2025, 3, 31), 'semana', 13),
            (date(2025, 12, 31), 'mês', 12),
            (date(2030, 6, 30), 'ano', 6),
        ):
            with self.subTest(unit):
                evolution = self.build(date(2025, 1, 1), end)
                self.assertEqual((evolution.grain.unit, len(evolution.columns)), (unit, columns))

    def test_partial_months_keep_every_expense(self):
        totals = {date(2025, 1, 15): Decimal(10), date(2025, 1, 31): Decimal(5), date(2025, 6, 10): Decimal(1)}
        columns = self.build(date(2025, 1, 15), date(2025, 6, 10), totals).columns
        self.assertEqual([column.amount for column in columns], [15, 0, 0, 0, 0, 1])

    def test_axis_is_never_lower_than_the_highest_column(self):
        for value, expected in (('0', 1), ('3', 1), ('9.99', '2.5'), ('2221.32', 1000), ('99999999.99', 25000000)):
            with self.subTest(value):
                self.assertEqual(nice_step(Decimal(value)), Decimal(expected))
        evolution = self.build(date(2025, 1, 1), date(2025, 1, 2), {date(2025, 1, 1): Decimal('2221.32')})
        self.assertEqual(evolution.ticks[-1].amount, 3000)
        self.assertEqual(evolution.columns[0].height, '74.04%')
        self.assertEqual(evolution.columns[0].label, 'quarta-feira, 1 de janeiro')


class SummaryViewTests(TestCase):
    url = '/resumo/'

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('casa')
        cls.user.user_permissions.add(Permission.objects.get(codename='view_transaction'))
        cls.bot_user = User.objects.create_user('bot')
        cls.housing = Category.objects.create(name='Moradia', type='e')
        cls.food = Category.objects.create(name='Alimentação', type='e')
        cls.income = Category.objects.create(name='Renda', type='r')
        cls.rent = Description.objects.create(category=cls.housing, name='Aluguel')
        cls.market = Description.objects.create(category=cls.food, name='Mercado')
        cls.salary = Description.objects.create(category=cls.income, name='Salário')
        cls.add(cls.rent, '1000.00', 2025, 7, 5, recurrence_id=uuid.uuid4())
        cls.add(cls.market, '234.56', 2025, 7, 31, 23, 59)
        cls.add(cls.market, '100.00', 2025, 6, 30, 23, 59)
        cls.add(cls.market, '50.00', 2025, 8, 1)
        cls.add(cls.salary, '9000.00', 2025, 7, 5)

    @classmethod
    def add(cls, description, amount, *moment, **kwargs):
        return Transaction.objects.create(
            user=cls.bot_user, category=description.category, description=description,
            amount=Decimal(amount), date=timezone.make_aware(datetime(*moment)), **kwargs
        )

    def setUp(self):
        self.client.force_login(self.user)

    def get(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def test_requires_login_and_permission(self):
        self.client.logout()
        self.assertRedirects(self.client.get(self.url), f"{reverse('admin:login')}?next={self.url}")
        self.client.force_login(self.bot_user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_home_leads_to_the_summary(self):
        self.assertRedirects(self.client.get('/'), self.url)

    def test_response_is_private(self):
        response = self.get()
        self.assertIn('no-store', response['Cache-Control'])
        self.assertIn("default-src 'self'", response['Content-Security-Policy'])

    def test_totals_ignore_income_and_other_months(self):
        response = self.get(**CUSTOM_JULY)
        summary = response.context['summary']
        self.assertEqual(summary.total, Decimal('1234.56'))
        self.assertEqual(summary.previous_total, Decimal('100.00'))
        self.assertEqual((summary.recurring, summary.recurring_share), (1000, 81))
        self.assertEqual(sum(column.amount for column in summary.evolution.columns), summary.total)
        self.assertEqual([(item.name, item.amount) for item in summary.split], [
            ('Moradia', 1000), ('Alimentação', Decimal('234.56')),
        ])
        self.assertEqual([(item.name, item.difference) for item in summary.changes], [
            ('Moradia', 1000), ('Alimentação', Decimal('134.56')),
        ])
        self.assertContains(response, '1.234,56')
        self.assertNotContains(response, 'Salário')

    def test_category_filter_shows_descriptions(self):
        response = self.get(**CUSTOM_JULY, category=self.food.id)
        summary = response.context['summary']
        self.assertEqual([item.name for item in summary.split], ['Mercado'])
        self.assertEqual(summary.color, category_colors()[self.food.id])
        self.assertNotContains(response, 'Aluguel')

    def test_description_of_another_category_is_ignored(self):
        summary = self.get(**CUSTOM_JULY, category=self.food.id, description=self.rent.id).context['summary']
        self.assertEqual(summary.total, Decimal('234.56'))

    def test_date_fields_are_always_filled(self):
        response = self.get(**CUSTOM_JULY)
        self.assertContains(response, 'value="2025-07-01"')
        self.assertContains(response, 'value="2025-07-31"')
        today = timezone.localdate().isoformat()
        self.assertContains(self.get(), f'value="{today}"')

    def test_inverted_dates_are_sorted(self):
        summary = self.get(period='custom', start='2025-07-31', end='2025-07-01').context['summary']
        self.assertEqual(summary.period.start, date(2025, 7, 1))

    def test_invalid_filters_show_a_notice(self):
        for params in (
            {'period': 'x'}, {'period': 'custom'}, {'category': 'abc'}, {'category': self.income.id},
            {'description': '999'}, {'shown': '-1'}, {'period': 'custom', 'start': '0001-01-01', 'end': '9999-12-31'},
            {'period': 'custom', 'start': '2000-01-01', 'end': '2099-01-01'},
        ):
            with self.subTest(params):
                self.assertContains(self.get(**params), 'role="alert">')

    def test_names_are_escaped(self):
        self.add(Description.objects.create(category=self.food, name='<script>x</script>'), '1.00', 2025, 7, 2)
        response = self.get(**CUSTOM_JULY, category=self.food.id)
        self.assertNotContains(response, '<script>x')

    def test_latest_are_limited_and_expandable(self):
        for _ in range(PAGE_SIZE):
            self.add(self.market, '1.00', 2025, 7, 10)
        response = self.get(**CUSTOM_JULY)
        self.assertEqual(len(response.context['latest']), PAGE_SIZE)
        self.assertContains(response, 'id="more"')
        response = self.get(**CUSTOM_JULY, shown=PAGE_SIZE * 2)
        self.assertEqual(len(response.context['latest']), PAGE_SIZE + 2)
        self.assertNotContains(response, 'id="more"')

    def test_query_count_does_not_grow(self):
        with CaptureQueriesContext(connection) as before:
            self.get(**CUSTOM_JULY)
        for _ in range(PAGE_SIZE - 2):
            self.add(self.market, '1.00', 2025, 7, 10)
        with self.assertNumQueries(len(before)):
            self.get(**CUSTOM_JULY)

    def test_extra_categories_are_neutral(self):
        for index in range(COLOR_COUNT):
            Category.objects.create(name=f'Extra {index}', type='e')
        colors = list(category_colors().values())
        self.assertEqual(colors[:COLOR_COUNT], list(range(1, COLOR_COUNT + 1)))
        self.assertEqual(set(colors[COLOR_COUNT:]), {OTHER_COLOR})

    def test_empty_database(self):
        Transaction.objects.all().delete()
        self.assertContains(self.get(), 'Nenhum lançamento')

    def test_static_files_are_served_without_debug(self):
        for path in ('dashboard/summary.css', 'dashboard/summary.js', 'dashboard/theme.js', 'admin/css/base.css'):
            with self.subTest(path):
                self.assertEqual(self.client.get(f'/static/{path}').status_code, 200)
