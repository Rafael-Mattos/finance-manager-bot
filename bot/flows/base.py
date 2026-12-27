from abc import ABC, abstractmethod

from messenger import Button

PAGE_SIZE = 20
CANCEL_BUTTON = Button('🚫 Cancelar', 'cancel')


class ExpiredOperationError(Exception):
    """O botão pertence a uma operação que já terminou ou foi perdida ao reiniciar o bot."""


class Flow(ABC):
    """Conjunto de operações acionadas pelos botões do bot."""

    def __init__(self, messenger, api):
        self._messenger = messenger
        self._api = api
        self._drafts = {}

    @property
    @abstractmethod
    def actions(self):
        """Relaciona o nome de cada ação do botão ao método que a executa."""

    def _draft(self, ctx):
        try:
            return self._drafts[ctx]
        except KeyError:
            raise ExpiredOperationError from None


def navigation_buttons(page, total, page_action):
    buttons = []
    if page > 0:
        buttons.append(Button('⬅️ Página anterior', f'{page_action}:{page - 1}'))
    if (page + 1) * PAGE_SIZE < total:
        buttons.append(Button('➡️ Próxima página', f'{page_action}:{page + 1}'))
    return buttons


def paged_buttons(items, page, page_action, to_button):
    """Divide a lista em páginas, pois o Telegram limita a 100 os botões de uma mensagem."""
    start = page * PAGE_SIZE
    buttons = [to_button(item) for item in items[start:start + PAGE_SIZE]]
    return buttons + navigation_buttons(page, len(items), page_action)


def description_label(description):
    return f"{description['category']['name']} - {description['name']}"
