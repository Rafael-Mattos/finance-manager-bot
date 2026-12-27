from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from transactions.dates import start_of_day
from transactions.models import Category, Transaction

from dashboard.evolution import Evolution, css_percent
from dashboard.forms import EXPENSE
from dashboard.periods import ONE_DAY

COLOR_COUNT = 7
OTHER_COLOR = 0
HALF_AXIS = 2


@dataclass(frozen=True)
class SplitItem:
    id: int
    name: str
    amount: Decimal
    share: int
    width: str
    color: int


@dataclass(frozen=True)
class ChangeItem:
    id: int
    name: str
    before: Decimal
    now: Decimal
    width: str

    @property
    def difference(self):
        return self.now - self.before

    @property
    def distance(self):
        return abs(self.difference)


def category_colors():
    """Cor fixa por categoria, pela ordem de criação. As que excedem a paleta ficam neutras."""
    ids = Category.objects.filter(type=EXPENSE).order_by('id').values_list('id', flat=True)
    return {
        category_id: position if position <= COLOR_COUNT else OTHER_COLOR
        for position, category_id in enumerate(ids, start=1)
    }


class ExpenseSummary:
    """Despesas da casa no período, de todos os usuários, com a comparação ao período anterior."""

    def __init__(self, period, category=None, description=None):
        self.period = period
        self._category = category
        self._filters = {'category__type': EXPENSE}
        if category:
            self._filters['category'] = category
        if description:
            self._filters['description'] = description

        self._colors = category_colors()
        self._expenses = self._between(period.start, period.end)
        self._load_totals()
        self._load_groups()
        self.evolution = Evolution(self._daily_totals(), period)

    def _between(self, start, end):
        return Transaction.objects.filter(
            date__gte=start_of_day(start), date__lt=start_of_day(end + ONE_DAY), **self._filters
        )

    def _load_totals(self):
        totals = self._expenses.aggregate(total=Sum('amount'), count=Count('id'))
        self.total = totals['total'] or Decimal(0)
        self.count = totals['count']
        recurring = self._expenses.filter(recurrence_id__isnull=False)
        self.recurring = recurring.aggregate(total=Sum('amount'))['total'] or Decimal(0)
        self.recurring_share = self._share(self.recurring)
        self.daily_mean = self.total / self.period.days
        self.biggest = self._expenses.select_related('description').order_by('-amount', '-date').first()

    def _load_groups(self):
        now = self._group(self._expenses)
        before = self._group(self._between(self.period.previous_start, self.period.previous_end))
        self.previous_total = sum((amount for _, amount in before.values()), Decimal(0))
        self.difference = self.total - self.previous_total
        self.distance = abs(self.difference)
        self.distance_percent = self.distance / self.previous_total * 100 if self.previous_total else None
        self.split = self._build_split(now)
        self.changes = self._build_changes(now, before)

    def _group(self, expenses):
        key = 'description' if self._category else 'category'
        rows = expenses.order_by().values_list(f'{key}_id', f'{key}__name').annotate(Sum('amount'))
        return {item_id: (name, amount) for item_id, name, amount in rows}

    def _build_split(self, now):
        rows = sorted(now.items(), key=lambda row: (-row[1][1], row[1][0]))
        maximum = rows[0][1][1] if rows else None
        return [
            SplitItem(
                id=item_id, name=name, amount=amount, share=self._share(amount),
                width=css_percent(amount, maximum),
                color=self.color if self._category else self._colors[item_id],
            )
            for item_id, (name, amount) in rows
        ]

    @staticmethod
    def _build_changes(now, before):
        names = {item_id: name for item_id, (name, _) in {**before, **now}.items()}
        amounts = {
            item_id: tuple(group.get(item_id, (None, Decimal(0)))[1] for group in (before, now))
            for item_id in names
        }
        maximum = max((abs(new - old) for old, new in amounts.values()), default=None)
        items = [
            ChangeItem(
                id=item_id, name=names[item_id], before=old, now=new,
                width=css_percent(abs(new - old), maximum * HALF_AXIS)
            )
            for item_id, (old, new) in amounts.items()
        ]
        return sorted(items, key=lambda item: (-item.difference, item.name))

    def _daily_totals(self):
        rows = self._expenses.order_by().annotate(day=TruncDate('date')).values_list('day')
        return dict(rows.annotate(Sum('amount')))

    def _share(self, amount):
        return round(amount / self.total * 100) if self.total else 0

    @property
    def color(self):
        return self._colors[self._category.id] if self._category else None

    def latest(self, limit):
        expenses = self._expenses.select_related('category', 'description').order_by('-date', '-id')
        return [(expense, self._colors[expense.category_id]) for expense in expenses[:limit]]
