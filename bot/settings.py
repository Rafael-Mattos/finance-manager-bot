from dataclasses import dataclass
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

TIMEZONE = ZoneInfo('America/Sao_Paulo')


class ConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    api_domain: str
    refresh_token: str
    telegram_token: str
    allowed_users: frozenset


def _required(name):
    value = os.getenv(name, '').strip()
    if not value:
        raise ConfigurationError(f'Defina a variável {name} no arquivo .env.')
    return value


def load_settings():
    load_dotenv()
    try:
        allowed_users = frozenset(int(user) for user in _required('ALLOWED_USERS').split(',') if user.strip())
    except ValueError as error:
        raise ConfigurationError('ALLOWED_USERS deve ter apenas IDs numéricos separados por vírgula.') from error

    return Settings(
        api_domain=_required('DOMAIN'),
        refresh_token=_required('REFRESH'),
        telegram_token=_required('TELEGRAMTOKEN'),
        allowed_users=allowed_users,
    )
