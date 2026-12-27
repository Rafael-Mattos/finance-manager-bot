from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_CEILING, Decimal

from dateutil.relativedelta import relativedelta
from django.utils.formats import date_format

STEPS_ON_AXIS = 4
NICE_STEPS = (Decimal(1), Decimal(2), Decimal('2.5'), Decimal(5), Decimal(10))
WIDE_LABELS = 16
NARROW_LABELS = 6


@dataclass(frozen=True)
class Grain:
    """Tamanho de cada coluna do gráfico."""
    unit: str
    max_days: int | None
    step: relativedelta
    tick_format: str
    label_format: str

    def label(self, start, end):
        if self.unit == 'semana':
            return f'{date_format(start, self.label_format)} a {date_format(end, self.label_format)}'
        return date_format(start, self.label_format).lower()

    def next_start(self, day):
        following = day + self.step
        if self.unit == 'mês':
            return following.replace(day=1)
        if self.unit == 'ano':
            return following.replace(month=1, day=1)
        return following


GRAINS = (
    Grain('dia', 31, relativedelta(days=1), 'j', r'l, j \d\e F'),
    Grain('semana', 100, relativedelta(days=7), 'd/m', 'd/m/Y'),
    Grain('mês', 1100, relativedelta(months=1), 'M', r'F \d\e Y'),
    Grain('ano', None, relativedelta(years=1), 'Y', 'Y'),
)


@dataclass(frozen=True)
class Bar:
    amount: Decimal
    height: str


@dataclass(frozen=True)
class Column:
    label: str
    tick: str
    bars: list[Bar]
    on_wide: bool
    on_narrow: bool

    @property
    def difference(self):
        return self.bars[0].amount - self.bars[-1].amount


@dataclass(frozen=True)
class AxisTick:
    amount: Decimal
    position: str


def css_percent(part, whole):
    return f'{part / whole * 100:.2f}%' if whole else '0%'


def nice_step(maximum):
    raw = max(maximum / STEPS_ON_AXIS, Decimal(1))
    power = Decimal(10) ** raw.adjusted()
    return next(step * power for step in NICE_STEPS if step * power >= raw)


class Evolution:
    """Uma ou mais séries ao longo do período, agrupadas em colunas de dia, semana, mês ou ano."""

    def __init__(self, series, period):
        self.grain = next(g for g in GRAINS if g.max_days is None or period.days <= g.max_days)
        intervals = self._intervals(period)
        amounts = [self._amounts(daily_totals, intervals) for daily_totals in series]
        maximum = max(max(values) for values in amounts)
        step = nice_step(maximum)
        steps = max(int((maximum / step).to_integral_value(ROUND_CEILING)), 1)
        self._top = step * steps
        self.ticks = [AxisTick(step * i, css_percent(i, steps)) for i in range(steps + 1)]
        self.columns = self._columns(intervals, zip(*amounts))
        self.mean = sum(amounts[0]) / len(intervals)
        self.mean_position = css_percent(self.mean, self._top)

    def _intervals(self, period):
        intervals, start = [], period.start
        while start <= period.end:
            following = self.grain.next_start(start)
            intervals.append((start, min(following - timedelta(days=1), period.end)))
            start = following
        return intervals

    @staticmethod
    def _amounts(daily_totals, intervals):
        amounts, index = [Decimal(0)] * len(intervals), 0
        for day in sorted(daily_totals):
            while day > intervals[index][1]:
                index += 1
            amounts[index] += daily_totals[day]
        return amounts

    def _columns(self, intervals, amounts):
        every_wide = -(-len(intervals) // WIDE_LABELS)
        every_narrow = -(-len(intervals) // NARROW_LABELS)
        return [
            Column(
                label=self.grain.label(start, end),
                tick=date_format(start, self.grain.tick_format).lower(),
                bars=[Bar(amount, css_percent(amount, self._top)) for amount in values],
                on_wide=index % every_wide == 0,
                on_narrow=index % every_narrow == 0,
            )
            for index, ((start, end), values) in enumerate(zip(intervals, amounts))
        ]
