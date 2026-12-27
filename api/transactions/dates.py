from datetime import datetime, time

from django.utils import timezone


def start_of_day(date):
    return timezone.make_aware(datetime.combine(date, time.min))
