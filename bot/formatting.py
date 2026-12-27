"""Conversão entre o que o usuário digita ou lê e o formato usado pela API."""
from datetime import datetime
from decimal import Decimal
import re

DATE_FORMAT = '%d/%m/%Y'
MAX_NAME_LENGTH = 50
MAX_OBS_LENGTH = 100
MAX_RECURRENCES = 1200
MAX_AMOUNT = Decimal('99999999.99')

PLAIN_AMOUNT = re.compile(r'[0-9]+([.,][0-9]{1,2})?')
GROUPED_AMOUNT = re.compile(r'[0-9]{1,3}(\.[0-9]{3})+(,[0-9]{1,2})?')


class InvalidInputError(ValueError):
    """O texto digitado é inválido. A mensagem explica o formato esperado."""


def parse_amount(text):
    text = text.strip()
    if GROUPED_AMOUNT.fullmatch(text):
        text = text.replace('.', '')
    elif not PLAIN_AMOUNT.fullmatch(text):
        raise InvalidInputError('Valor inválido. Digite um número positivo, como 1234,56.')

    amount = Decimal(text.replace(',', '.'))
    if not 0 < amount <= MAX_AMOUNT:
        raise InvalidInputError(f'O valor deve ser maior que zero e até {format_amount(MAX_AMOUNT)}.')
    return str(amount)


def parse_date(text):
    try:
        return datetime.strptime(text.strip(), DATE_FORMAT).date().isoformat()
    except ValueError as error:
        raise InvalidInputError('Data inválida. Digite como no exemplo: 15/05/2025.') from error


def parse_repeat(text):
    text = text.strip()
    if not re.fullmatch(r'[0-9]{1,4}', text) or int(text) > MAX_RECURRENCES:
        raise InvalidInputError(f'Digite um número inteiro de 0 a {MAX_RECURRENCES}.')
    return int(text)


def _parse_text(text, max_length):
    text = text.strip()
    if not 0 < len(text) <= max_length:
        raise InvalidInputError(f'Digite um texto de até {max_length} caracteres.')
    return text


def parse_name(text):
    return _parse_text(text, MAX_NAME_LENGTH)


def parse_obs(text):
    return _parse_text(text, MAX_OBS_LENGTH)


def format_amount(amount):
    text = f'{Decimal(amount):,.2f}'
    return 'R$ ' + text.translate(str.maketrans(',.', '.,'))


def format_date(iso_date):
    return datetime.fromisoformat(iso_date).strftime(DATE_FORMAT)
