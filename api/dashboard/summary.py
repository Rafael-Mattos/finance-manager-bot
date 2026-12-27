from dataclasses import dataclass, replace
from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import TruncDate
from transactions.dates import start_of_day
from transactions.models import Category, Transaction

from dashboard.evolution import Evolution, css_percent
from dashboard.modes import EXPENSE, INCOME, TYPE_MODES
from dashboard.periods import ONE_DAY

COLOR_COUNT = 7
OTHER_COLOR = 0
HALF_AXIS = 2
FULL = 100


@dataclass(frozen=True)
class Group:
    """Total de uma categoria ou descrição."""
    id: int
    name: str
    type: str
    color: int | str
    amount: Decimal


@dataclass(frozen=True)
class SplitItem:
    group: Group
    share: int
    width: str


@dataclass(frozen=True)
class SplitSection:
    title: str
    share_label: str
    total: Decimal
    items: list[SplitItem]


@dataclass(frozen=True)
class ChangeItem:
    id: int
    name: str
    type: str
    before: Decimal
    now: Decimal
    width: str

    @property
    def difference(self):
        return self.now - self.before

    @property
    def is_good(self):
        return TYPE_MODES[self.type].improved(self.difference)


def category_colors():
    """Cor fixa por categoria de despesa, pela ordem de criação. As que excedem a paleta ficam neutras."""
    categories = Category.objects.order_by('id').values_list('id', 'type')
    expenses = [category_id for category_id, kind in categories if kind == EXPENSE]
    colors = {category_id: TYPE_MODES[INCOME].tone for category_id, kind in categories if kind == INCOME}
    for position, category_id in enumerate(expenses, start=1):
        colors[category_id] = position if position <= COLOR_COUNT else OTHER_COLOR
    return colors


def rounded_share(part, whole):
    return round(part / whole * FULL) if whole else 0


def percent_change(now, before):
    return (now - before) / before * FULL if before else None


class FinanceSummary:
    """Finanças da casa no período, de todos os usuários, com a comparação ao período anterior."""

    def __init__(self, period, selection):
        self.period = period
        self.mode = selection.mode
        self.group_by = selection.group_by
        self._selection = selection
        self._colors = category_colors()
        self._transactions = self._between(period.start, period.end)
        self._load_groups()
        self._load_totals()
        self._load_comparison()
        self.evolution = Evolution(self._daily_series(), period)

    def _between(self, start, end):
        return Transaction.objects.filter(
            self._selection.condition, date__gte=start_of_day(start), date__lt=start_of_day(end + ONE_DAY)
        )

    def _load_groups(self):
        self._now = self._group(self._transactions)
        self._before = self._group(self._between(self.period.previous_start, self.period.previous_end))
        self.split = self._build_split()
        self.changes = self._build_changes()

    def _group(self, transactions):
        key = self.group_by
        rows = transactions.order_by().values_list(
            f'{key}_id', f'{key}__name', 'category__type', 'category_id'
        ).annotate(Sum('amount'))
        groups = {}
        for item_id, name, kind, category_id, amount in rows:
            identity = (item_id, kind)
            if identity in groups:
                amount += groups[identity].amount
            groups[identity] = Group(item_id, name, kind, self._colors[category_id], amount)
        return groups

    @staticmethod
    def _sum(groups, kind):
        return sum((group.amount for group in groups.values() if group.type == kind), Decimal(0))

    def _load_totals(self):
        self.income, self.expense = self._sum(self._now, INCOME), self._sum(self._now, EXPENSE)
        self.balance = self.mode.total(self.income, self.expense)
        self.total = abs(self.balance)
        self.heading = self.mode.heading(self.balance, self._selection.is_partial)
        self.daily_mean = self.total / self.period.days
        self.daily_expense = self.expense / self.period.days

        recurring = self._transactions.filter(recurrence_id__isnull=False)
        self.count = self._transactions.count()
        self.recurring = recurring.aggregate(total=Sum('amount'))['total'] or Decimal(0)
        self.recurring_share = rounded_share(self.recurring, self.total)
        self.biggest = self._transactions.select_related('description').order_by('-amount', '-date').first()

        self.shows_spent = self.mode.is_balance and self.income > 0 and not self._selection.is_partial
        self.spent_share = rounded_share(self.expense, self.income)
        self.spent_width = f'{min(self.spent_share, FULL)}%'

    def _load_comparison(self):
        income, expense = self._sum(self._before, INCOME), self._sum(self._before, EXPENSE)
        previous = self.mode.total(income, expense)
        self.has_previous = bool(self._before)
        self.difference = self.balance - previous
        self.distance = abs(self.difference)
        self.improved = self.mode.improved(self.difference)
        self.distance_percent = None if self.mode.is_balance or not previous else self.distance / previous * FULL
        self.income_change = percent_change(self.income, income)
        self.expense_change = percent_change(self.expense, expense)

    def _build_split(self):
        maximum = max((group.amount for group in self._now.values()), default=None)
        sections = (
            self._build_section(INCOME, 'Receitas', 'das receitas', maximum),
            self._build_section(EXPENSE, 'Despesas', 'das despesas', maximum),
        )
        return [section for section in sections if section.items]

    def _build_section(self, kind, title, share_label, maximum):
        total = self._sum(self._now, kind)
        groups = sorted(
            (group for group in self._now.values() if group.type == kind),
            key=lambda group: (-group.amount, group.name)
        )
        return SplitSection(title, share_label, total, [
            SplitItem(group, rounded_share(group.amount, total), css_percent(group.amount, maximum))
            for group in groups
        ])

    def _build_changes(self):
        pairs = []
        for identity, group in {**self._before, **self._now}.items():
            empty = replace(group, amount=Decimal(0))
            pairs.append((group, *(groups.get(identity, empty).amount for groups in (self._before, self._now))))
        maximum = max((abs(now - before) for _, before, now in pairs), default=None)
        items = [
            ChangeItem(
                id=group.id, name=group.name, type=group.type, before=before, now=now,
                width=css_percent(abs(now - before), maximum * HALF_AXIS)
            )
            for group, before, now in pairs
        ]
        return sorted(items, key=lambda item: (-item.difference, item.name))

    def _daily_series(self):
        daily = {INCOME: {}, EXPENSE: {}}
        rows = self._transactions.order_by().annotate(day=TruncDate('date')).values_list('day', 'category__type')
        for day, kind, amount in rows.annotate(Sum('amount')):
            daily[kind][day] = amount
        return self.mode.series(daily[INCOME], daily[EXPENSE])

    @property
    def tone(self):
        category = self._selection.category
        return self._colors[category.id] if category else self.mode.tone

    def latest(self, limit):
        transactions = self._transactions.select_related('category', 'description').order_by('-date', '-id')
        return [
            (transaction, self._colors[transaction.category_id], self.mode.listed_amount(transaction))
            for transaction in transactions[:limit]
        ]
