from collections import defaultdict
from dataclasses import dataclass
import logging

from telebot.apihelper import ApiTelegramException
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from formatting import InvalidInputError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Context:
    """Identifica a conversa: a mesma pessoa em chats diferentes tem conversas diferentes."""
    user_id: int
    chat_id: int


@dataclass(frozen=True)
class Button:
    label: str
    action: str


class Messenger:
    """Envia mensagens e menus e controla as perguntas que aguardam resposta."""

    def __init__(self, bot):
        self._bot = bot
        self._menus = defaultdict(list)
        self._questions = {}

    def send(self, ctx, text):
        self._bot.send_message(ctx.chat_id, text)

    def send_menu(self, ctx, text, buttons, buttons_per_row=1):
        markup = InlineKeyboardMarkup(row_width=buttons_per_row)
        markup.add(*(InlineKeyboardButton(b.label, callback_data=b.action) for b in buttons))
        message = self._bot.send_message(ctx.chat_id, text, reply_markup=markup)
        self._menus[ctx].append(message.message_id)

    def clear_menus(self, ctx):
        for message_id in self._menus.pop(ctx, []):
            try:
                self._bot.delete_message(ctx.chat_id, message_id)
            except ApiTelegramException as error:
                logger.warning('Menu não apagado: %s', error.description)

    def ask(self, ctx, prompt, parse, on_answer):
        """Pergunta e, quando a mesma pessoa responder, chama on_answer com o valor convertido."""
        self._questions[ctx] = (parse, on_answer)
        self.send(ctx, prompt)

    def cancel_question(self, ctx):
        self._questions.pop(ctx, None)

    def answer(self, ctx, text):
        """Entrega o texto à pergunta pendente. Retorna False se não havia pergunta."""
        question = self._questions.pop(ctx, None)
        if question is None:
            return False

        parse, on_answer = question
        try:
            value = parse(text)
        except InvalidInputError as error:
            self.ask(ctx, str(error), parse, on_answer)
        else:
            on_answer(value)
        return True
