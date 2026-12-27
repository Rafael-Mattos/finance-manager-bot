from datetime import datetime

from api_requests import ApiError
from flows.base import Flow, description_label, paged_buttons
from formatting import format_amount, format_date, parse_date, parse_obs, parse_repeat
from messenger import Button
from settings import TIMEZONE

DISCARD_BUTTON = Button('❌ Descartar transação', 'entry_discard')


class EntryFlow(Flow):
    """Novo lançamento, iniciado quando o usuário envia um valor."""

    @property
    def actions(self):
        return {
            'entry_all': self.show_all_descriptions,
            'entry_description': self.choose_description,
            'entry_obs': self.ask_obs,
            'entry_date': self.ask_date,
            'entry_repeat': self.ask_repeat,
            'entry_discard': self.discard,
            'entry_save': self.save,
        }

    def start(self, ctx, amount):
        self._drafts[ctx] = {'amount': amount}
        top_descriptions = self._api.get_top_descriptions()
        if not top_descriptions:
            self.show_all_descriptions(ctx, 0)
            return

        buttons = [
            Button(
                f"{item['category__name']} - {item['description__name']}",
                f"entry_description:{item['description__id']}"
            )
            for item in top_descriptions
        ]
        self._messenger.send_menu(
            ctx,
            f'{format_amount(amount)}: selecione a descrição da transação.',
            [*buttons, Button('🔎 Outra', 'entry_all:0'), DISCARD_BUTTON]
        )

    def show_all_descriptions(self, ctx, page):
        self._draft(ctx)
        descriptions = self._api.get_all_descriptions()
        if not descriptions:
            del self._drafts[ctx]
            self._messenger.send(ctx, 'Nenhuma descrição cadastrada. Envie /menu para criar uma.')
            return

        buttons = paged_buttons(
            descriptions, int(page), 'entry_all',
            lambda item: Button(description_label(item), f"entry_description:{item['id']}")
        )
        self._messenger.send_menu(ctx, 'Selecione a descrição desejada:', [*buttons, DISCARD_BUTTON])

    def choose_description(self, ctx, description_id):
        self._draft(ctx)['description'] = int(description_id)
        self._show_options(ctx)

    def _show_options(self, ctx):
        draft = self._draft(ctx)
        summary = [f"Valor: {format_amount(draft['amount'])}"]
        if 'date' in draft:
            summary.append(f"Data: {format_date(draft['date'])}")
        if 'obs' in draft:
            summary.append(f"Observação: {draft['obs']}")
        if 'repeat' in draft:
            summary.append(f"Repetições: {draft['repeat'] or 'sem limite definido'}")

        self._messenger.send_menu(ctx, '\n'.join([*summary, '', 'Adicione informações ou grave o lançamento.']), [
            Button('➕ Adicionar observação', 'entry_obs'),
            Button('📅 Escolher data', 'entry_date'),
            Button('🔁 Repetir transação', 'entry_repeat'),
            DISCARD_BUTTON,
            Button('✅ Gravar', 'entry_save'),
        ])

    def _ask_field(self, ctx, field, prompt, parse):
        self._draft(ctx)

        def save_field(value):
            self._draft(ctx)[field] = value
            self._show_options(ctx)

        self._messenger.ask(ctx, prompt, parse, save_field)

    def ask_obs(self, ctx):
        self._ask_field(ctx, 'obs', 'Digite a observação:', parse_obs)

    def ask_date(self, ctx):
        self._ask_field(ctx, 'date', 'Digite a data (ex.: 15/05/2025):', parse_date)

    def ask_repeat(self, ctx):
        self._ask_field(
            ctx, 'repeat',
            'Digite por quantos meses o lançamento se repete ou 0 para não estabelecer limite:',
            parse_repeat
        )

    def discard(self, ctx):
        self._drafts.pop(ctx, None)
        self._messenger.send(ctx, '❌ A transação foi descartada.')

    def save(self, ctx):
        draft = self._draft(ctx)
        del self._drafts[ctx]
        try:
            message = self._insert(draft)
        except ApiError:
            self._drafts[ctx] = draft
            self._show_options(ctx)
            raise
        self._messenger.send(ctx, message)

    def _insert(self, draft):
        if 'repeat' not in draft:
            self._api.insert_transaction(draft)
            return '✅ Lançamento gravado.'

        today = datetime.now(TIMEZONE).date().isoformat()
        response = self._api.insert_recurring_transaction({'date': today, **draft})
        return f"✅ {response['count']} lançamentos gravados."
