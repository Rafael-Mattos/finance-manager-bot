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
from dashboard.forms import AMOUNT_STOPS, PAGE_SIZE
from dashboard.modes import BALANCE_MODE, EXPENSE, INCOME, TYPE_MODES
from dashboard.periods import PRESETS, PeriodChoices, current_month, custom_period, last_month
from dashboard.summary import COLOR_COUNT, OTHER_COLOR, category_colors
from dashboard.templatetags.money import money, signed_money, signed_number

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
        return Evolution([totals or {}], custom_period(start, end))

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
        self.assertEqual([column.bars[0].amount for column in columns], [15, 0, 0, 0, 0, 1])

    def test_axis_is_never_lower_than_the_highest_column(self):
        for value, expected in (('0', 1), ('3', 1), ('9.99', '2.5'), ('2221.32', 1000), ('99999999.99', 25000000)):
            with self.subTest(value):
                self.assertEqual(nice_step(Decimal(value)), Decimal(expected))
        evolution = self.build(date(2025, 1, 1), date(2025, 1, 2), {date(2025, 1, 1): Decimal('2221.32')})
        self.assertEqual(evolution.ticks[-1].amount, 3000)
        self.assertEqual(evolution.columns[0].bars[0].height, '74.04%')
        self.assertEqual(evolution.columns[0].label, 'quarta-feira, 1 de janeiro')

    def test_series_share_the_same_axis(self):
        day = date(2025, 1, 1)
        evolution = Evolution([{day: Decimal(4000)}, {day: Decimal(1000)}], custom_period(day, day))
        column = evolution.columns[0]
        self.assertEqual([bar.height for bar in column.bars], ['100.00%', '25.00%'])
        self.assertEqual(column.difference, 3000)


class MoneyFilterTests(SimpleTestCase):
    def test_formats(self):
        self.assertEqual(money(Decimal('1234.5')), 'R$ 1.234,50')
        self.assertEqual(signed_money(Decimal('-1234.5')), '− R$ 1.234,50')
        self.assertEqual(signed_money(Decimal(10)), '+ R$ 10,00')
        self.assertEqual(signed_number(Decimal('-3.14'), 1), '−3,1')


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

    @staticmethod
    def split_of(summary):
        return [(item.group.name, item.group.amount) for section in summary.split for item in section.items]

    def total_of(self, **params):
        return self.get(**CUSTOM_JULY, **params).context['summary'].balance

    def test_balance_shows_income_and_expenses(self):
        response = self.get(**CUSTOM_JULY)
        summary = response.context['summary']
        self.assertIs(summary.mode, BALANCE_MODE)
        self.assertEqual((summary.income, summary.expense), (9000, Decimal('1234.56')))
        self.assertEqual(summary.balance, Decimal('7765.44'))
        self.assertEqual(sum(column.difference for column in summary.evolution.columns), summary.balance)
        self.assertEqual(summary.spent_share, 14)
        self.assertEqual(self.split_of(summary), [
            ('Renda', 9000), ('Moradia', 1000), ('Alimentação', Decimal('234.56')),
        ])
        self.assertEqual([(item.name, item.is_good) for item in summary.changes], [
            ('Renda', True), ('Moradia', False), ('Alimentação', False),
        ])
        self.assertContains(response, 'Sobrou no período de 01/07/2025 a 31/07/2025')
        self.assertContains(response, 'As despesas consumiram 14% das receitas.')
        self.assertContains(response, '+ R$ 9.000,00')
        self.assertContains(response, '− R$ 1.000,00')

    def test_negative_balance(self):
        response = self.get(period='custom', start='2025-06-01', end='2025-06-30')
        self.assertEqual(response.context['summary'].balance, -100)
        self.assertContains(response, 'Faltou no período')
        self.assertContains(response, '<small>− R$</small>')

    def test_expenses_ignore_income_and_other_months(self):
        response = self.get(**CUSTOM_JULY, type=EXPENSE)
        summary = response.context['summary']
        self.assertEqual(summary.total, Decimal('1234.56'))
        self.assertEqual(summary.difference, Decimal('1134.56'))
        self.assertFalse(summary.improved)
        self.assertEqual((summary.recurring, summary.recurring_share), (1000, 81))
        self.assertEqual(sum(column.bars[0].amount for column in summary.evolution.columns), summary.total)
        self.assertEqual(self.split_of(summary), [('Moradia', 1000), ('Alimentação', Decimal('234.56'))])
        self.assertEqual([(item.name, item.difference) for item in summary.changes], [
            ('Moradia', 1000), ('Alimentação', Decimal('134.56')),
        ])
        self.assertContains(response, '1.234,56')
        self.assertNotContains(response, 'Salário')

    def test_income_only(self):
        response = self.get(**CUSTOM_JULY, type=INCOME)
        self.assertEqual(response.context['summary'].total, 9000)
        self.assertContains(response, 'Recebido de')
        self.assertContains(response, 'Maior receita')
        self.assertNotContains(response, 'Aluguel')

    def test_without_income_shows_expenses(self):
        Transaction.objects.filter(category=self.income).delete()
        self.assertIs(self.get().context['summary'].mode, TYPE_MODES[EXPENSE])

    def test_category_filter_shows_descriptions(self):
        response = self.get(**CUSTOM_JULY, category=self.food.id)
        summary = response.context['summary']
        self.assertEqual([name for name, _ in self.split_of(summary)], ['Mercado'])
        self.assertEqual(summary.tone, category_colors()[self.food.id])
        self.assertIs(summary.mode, TYPE_MODES[EXPENSE])
        self.assertNotContains(response, 'Aluguel')

    def test_many_categories_and_descriptions(self):
        response = self.get(**CUSTOM_JULY, category=[self.income.id, self.food.id])
        summary = response.context['summary']
        self.assertEqual([name for name, _ in self.split_of(summary)], ['Renda', 'Alimentação'])
        self.assertContains(response, '2 categorias')
        self.assertContains(response, 'Saldo dos lançamentos filtrados')
        summary = self.get(**CUSTOM_JULY, description=[self.rent.id, self.market.id]).context['summary']
        self.assertEqual([name for name, _ in self.split_of(summary)], ['Aluguel', 'Mercado'])

    def test_choices_outside_the_other_filters_are_ignored(self):
        self.assertEqual(self.total_of(category=self.food.id, description=self.rent.id), Decimal('234.56'))
        self.assertEqual(self.total_of(type=INCOME, category=self.food.id), 9000)

    def test_back_link_restores_the_previous_categories(self):
        chosen = [self.income.id, self.food.id]
        response = self.get(**CUSTOM_JULY, category=chosen)
        self.assertContains(response, f'origin={self.food.id}&amp;origin={self.income.id}')
        response = self.get(**CUSTOM_JULY, category=self.food.id, origin=chosen)
        self.assertContains(response, f'category={self.income.id}&amp;category={self.food.id}')

    def test_search_ignores_case_and_accents(self):
        self.add(self.rent, '10.00', 2025, 7, 6, obs='Multa de atraso')
        for text, expected in (
            ('alimentacao', '234.56'), ('SALÁRIO', '9000'), ('renda salario', '9000'), ('aluguel multa', '10'),
            ('salario mercado', '0'), ('100%', '0'), ("' OR 1=1 --", '0'),
        ):
            with self.subTest(text):
                self.assertEqual(self.total_of(search=text), Decimal(expected))

    def test_search_text_is_escaped(self):
        self.assertNotContains(self.get(search='"><script>x</script>'), '<script>x')

    def test_amount_limits_are_inclusive(self):
        low, high = AMOUNT_STOPS.index(1000), AMOUNT_STOPS.index(5000)
        self.assertEqual(self.total_of(low=low, high=high), -1000)
        self.assertEqual(self.total_of(low=high), 9000)
        self.assertEqual(self.total_of(high=low), Decimal('-1234.56'))

    def test_reset_is_available_only_with_filters(self):
        self.assertContains(self.get(), 'aria-disabled="true"')
        for params in ({'type': EXPENSE}, {'search': 'x'}, {'low': 1}, {'category': self.food.id}, {'period': '3'}):
            with self.subTest(params):
                self.assertNotContains(self.get(**params), 'aria-disabled')

    def test_dark_theme_is_the_default(self):
        self.assertContains(self.get(), 'data-theme="dark"')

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
            {'period': 'x'}, {'period': 'custom'}, {'category': 'abc'}, {'category': '999'},
            {'type': 'x'}, {'low': '99'}, {'low': '5', 'high': '5'}, {'search': 'x' * 101},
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
        self.assertEqual(len(response.context['latest']), PAGE_SIZE + 3)
        self.assertNotContains(response, 'id="more"')

    def test_query_count_does_not_grow(self):
        with CaptureQueriesContext(connection) as before:
            self.get(**CUSTOM_JULY)
        for _ in range(PAGE_SIZE - 3):
            self.add(self.market, '1.00', 2025, 7, 10)
        with self.assertNumQueries(len(before)):
            self.get(**CUSTOM_JULY)

    def test_extra_categories_are_neutral(self):
        for index in range(COLOR_COUNT):
            Category.objects.create(name=f'Extra {index}', type='e')
        expenses = Category.objects.filter(type='e').order_by('id')
        by_category = category_colors()
        colors = [by_category[category.id] for category in expenses]
        self.assertEqual(colors[:COLOR_COUNT], list(range(1, COLOR_COUNT + 1)))
        self.assertEqual(set(colors[COLOR_COUNT:]), {OTHER_COLOR})
        self.assertEqual(by_category[self.income.id], 'income')

    def test_empty_database(self):
        Transaction.objects.all().delete()
        self.assertContains(self.get(), 'Nenhum lançamento')

    def test_static_files_are_served_without_debug(self):
        for path in ('dashboard/summary.css', 'dashboard/summary.js', 'dashboard/filters.js', 'admin/css/base.css'):
            with self.subTest(path):
                self.assertEqual(self.client.get(f'/static/{path}').status_code, 200)
