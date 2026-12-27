from contextlib import contextmanager
import logging

import telebot
from telebot.apihelper import ApiTelegramException

from api_requests import ApiError, ApiRequests
from flows import CategoryFlow, DescriptionFlow, EntryFlow, ExpiredOperationError, TransactionFlow
from formatting import InvalidInputError, parse_amount
from messenger import Context, Messenger
from settings import ConfigurationError, load_settings

logger = logging.getLogger(__name__)


class FinanceBot:
    """Recebe as mensagens e os toques nos botões e os encaminha ao fluxo responsável."""

    def __init__(self, bot, api, allowed_users):
        self._bot = bot
        self._allowed_users = allowed_users
        self._messenger = Messenger(bot)
        self._entry = EntryFlow(self._messenger, api)
        self._menu_flows = [
            CategoryFlow(self._messenger, api),
            DescriptionFlow(self._messenger, api),
            TransactionFlow(self._messenger, api),
        ]
        self._actions = {'cancel': self._cancel}
        for flow in (self._entry, *self._menu_flows):
            self._actions.update(flow.actions)

    def register_handlers(self):
        self._bot.register_message_handler(self.on_message, content_types=['text'])
        self._bot.register_callback_query_handler(self.on_button, func=lambda call: True)

    def on_message(self, message):
        if not self._is_allowed(message.from_user):
            return

        ctx = Context(message.from_user.id, message.chat.id)
        with self._report_errors(ctx):
            self._messenger.clear_menus(ctx)
            if message.text.startswith('/'):
                self._messenger.cancel_question(ctx)
            elif self._messenger.answer(ctx, message.text):
                return
            self._start(ctx, message.text)

    def on_button(self, call):
        if not self._is_allowed(call.from_user) or call.message is None:
            return

        ctx = Context(call.from_user.id, call.message.chat.id)
        with self._report_errors(ctx):
            self._stop_button_loading(call)
            self._messenger.cancel_question(ctx)
            self._messenger.clear_menus(ctx)
            name, *args = call.data.split(':')
            if name not in self._actions:
                raise ExpiredOperationError
            self._actions[name](ctx, *args)

    def _is_allowed(self, user):
        if user is not None and user.id in self._allowed_users:
            return True
        logger.warning('Usuário não autorizado: %s', getattr(user, 'id', None))
        return False

    def _start(self, ctx, text):
        try:
            amount = parse_amount(text)
        except InvalidInputError:
            for flow in self._menu_flows:
                flow.show_menu(ctx)
        else:
            self._entry.start(ctx, amount)

    def _cancel(self, ctx):
        self._messenger.send(ctx, 'Operação cancelada. Nada foi alterado.')

    def _stop_button_loading(self, call):
        try:
            self._bot.answer_callback_query(call.id)
        except ApiTelegramException as error:
            logger.warning('Toque não confirmado: %s', error.description)

    @contextmanager
    def _report_errors(self, ctx):
        try:
            yield
        except ApiError as error:
            logger.warning('Operação recusada: %s', error)
            self._messenger.send(ctx, f'⚠️ {error}')
        except ExpiredOperationError:
            self._messenger.send(ctx, '⚠️ Esta operação expirou. Por favor, comece novamente.')
        except Exception:
            logger.exception('Erro inesperado')
            self._messenger.send(ctx, '⚠️ Ocorreu um erro inesperado. Por favor, tente novamente.')


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    try:
        settings = load_settings()
    except ConfigurationError as error:
        raise SystemExit(str(error)) from error

    bot = telebot.TeleBot(settings.telegram_token)
    api = ApiRequests(settings.api_domain, settings.refresh_token)
    FinanceBot(bot, api, settings.allowed_users).register_handlers()
    logger.info('Bot iniciado')
    bot.infinity_polling()


if __name__ == '__main__':
    main()
