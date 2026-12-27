from django import template
from django.template.defaultfilters import floatformat

register = template.Library()

MINUS = '−'


def _sign(value):
    return MINUS if value < 0 else '+'


@register.filter
def money(value):
    return f"R$ {floatformat(value, '2g')}"


@register.filter
def signed_money(value):
    return f'{_sign(value)} {money(abs(value))}'


@register.filter
def signed_number(value, digits=2):
    return f"{_sign(value)}{floatformat(abs(value), f'{digits}g')}"
