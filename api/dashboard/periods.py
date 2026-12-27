from dataclasses import dataclass
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from django.db import models
from django.utils.formats import date_format

ONE_DAY = timedelta(days=1)


class PeriodChoices(models.TextChoices):
    CURRENT_MONTH = 'month', 'Este mês'
    LAST_MONTH = 'last', 'Mês passado'
    QUARTER = '3', '3 meses'
    YEAR = '12', '12 meses'
    CUSTOM = 'custom', 'Outro'


@dataclass(frozen=True)
class Period:
    """Intervalo analisado e o anterior equivalente, ambos com as datas finais incluídas."""
    start: date
    end: date
    previous_start: date
    previous_end: date
    comparison: str

    @property
    def days(self):
        return (self.end - self.start).days + 1


def _month_name(day):
    return date_format(day, 'F').lower()


def current_month(today):
    start = today.replace(day=1)
    previous_start = start - relativedelta(months=1)
    return Period(
        start, today, previous_start, today - relativedelta(months=1),
        f'nos mesmos dias de {_month_name(previous_start)}'
    )


def last_month(today):
    end = today.replace(day=1) - ONE_DAY
    start = end.replace(day=1)
    previous_end = start - ONE_DAY
    return Period(start, end, previous_end.replace(day=1), previous_end, f'em {_month_name(previous_end)}')


def last_months(today, months):
    start = today.replace(day=1) - relativedelta(months=months - 1)
    return Period(
        start, today, start - relativedelta(months=months), today - relativedelta(months=months),
        f'nos {months} meses anteriores'
    )


def custom_period(start, end):
    days = (end - start).days + 1
    comparison = 'no dia anterior' if days == 1 else f'nos {days} dias anteriores'
    return Period(start, end, start - timedelta(days=days), start - ONE_DAY, comparison)


PRESETS = {
    PeriodChoices.CURRENT_MONTH: current_month,
    PeriodChoices.LAST_MONTH: last_month,
    PeriodChoices.QUARTER: lambda today: last_months(today, 3),
    PeriodChoices.YEAR: lambda today: last_months(today, 12),
}
