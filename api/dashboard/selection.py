from dataclasses import dataclass
import unicodedata

from django.db.models import Q
from transactions.models import Category, Transaction

from dashboard.modes import BALANCE_MODE, TYPE_MODES, SummaryMode


@dataclass(frozen=True)
class Selection:
    """Lançamentos escolhidos nos filtros, sem considerar o período."""
    condition: Q
    mode: SummaryMode
    category: Category | None
    group_by: str
    is_partial: bool


def normalize(text):
    decomposed = unicodedata.normalize('NFD', text.casefold())
    return ''.join(character for character in decomposed if not unicodedata.combining(character))


def search_condition(text, categories, descriptions):
    """Exige todas as palavras, cada uma na categoria, na descrição ou na observação."""
    condition = Q()
    for word in text.split():
        target = normalize(word)
        in_category = Q(category__in=[item.id for item in categories if target in normalize(item.name)])
        in_description = Q(description__in=[item.id for item in descriptions if target in normalize(item.name)])
        condition &= in_category | in_description | Q(obs__icontains=word)
    return condition


def choose_mode(chosen_type, condition, categories):
    """Sem um tipo escolhido, usa o único tipo encontrado ou, se houver os dois, o saldo."""
    if chosen_type:
        return TYPE_MODES[chosen_type]
    found = Transaction.objects.filter(condition).order_by().values_list('category__type', flat=True).distinct()
    types = set(found) or {category.type for category in categories}
    return TYPE_MODES[types.pop()] if len(types) == 1 else BALANCE_MODE
