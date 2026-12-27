from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from flows.base import CANCEL_BUTTON, PAGE_SIZE, Flow, description_label, navigation_buttons, paged_buttons
from formatting import format_amount, format_date, parse_amount, parse_date, parse_obs
from messenger import Button
from settings import TIMEZONE

MONTHS_IN_YEAR = 12
RECURRING_MODE = 'recurring'


@dataclass(frozen=True)
class EditableField:
    label: str
    prompt: str
    parse: Callable


EDITABLE_FIELDS = {
    'amount': EditableField('💰 Valor', 'Digite o novo valor:', parse_amount),
    'date': EditableField('📅 Data', 'Digite a nova data (ex.: 15/05/2025):', parse_date),
    'obs': EditableField('📝 Observação', 'Digite a nova observação:', parse_obs),
}


def month_start(month, offset=0):
    """Primeiro instante do mês 'AAAA-MM', deslocado em offset meses."""
    year, number = map(int, month.split('-'))
    years, month_index = divmod(year * MONTHS_IN_YEAR + number - 1 + offset, MONTHS_IN_YEAR)
    return datetime(years, month_index + 1, 1, tzinfo=TIMEZONE)


def month_key(date):
    return f'{date.year:04d}-{date.month:02d}'


def describe(transaction):
    lines = [
        f"{transaction['category']['name']} - {transaction['description']['name']}",
        f"Valor: {format_amount(transaction['amount'])}",
        f"Data: {format_date(transaction['date'])}",
    ]
    if transaction['obs']:
        lines.append(f"Observação: {transaction['obs']}")
    return '\n'.join(lines)


class TransactionFlow(Flow):
    """Consulta por mês, edição e exclusão dos lançamentos gravados."""

    @property
    def actions(self):
        return {
            'tx_month': self.show_current_month,
            'tx_list': self.show_month,
            'tx_edit': self.show_fields,
            'tx_field': self.ask_field,
            'tx_descriptions': self.show_descriptions,
            'tx_description': self.change_description,
            'tx_delete': self.confirm_deletion,
            'tx_delete_ok': self.delete,
            f'tx_{RECURRING_MODE}': self.confirm_recurring_deletion,
            f'tx_{RECURRING_MODE}_ok': self.delete_recurring,
        }

    def show_menu(self, ctx):
        self._messenger.send_menu(ctx, 'Opções para transações:', [
            Button('✏️ Editar', 'tx_month:edit'),
            Button('🗑️ Excluir', 'tx_month:delete'),
            Button('🚫 Excluir parcelas', f'tx_month:{RECURRING_MODE}'),
        ])

    def show_current_month(self, ctx, mode):
        self.show_month(ctx, mode, month_key(datetime.now(TIMEZONE)), 0)

    def show_month(self, ctx, mode, month, page):
        page = int(page)
        start = month_start(month)
        response = self._api.get_transactions(
            start, month_start(month, 1), PAGE_SIZE, page * PAGE_SIZE,
            only_recurring=mode == RECURRING_MODE
        )
        buttons = [
            Button(
                f"{format_date(item['date'])} {item['description']['name']} {format_amount(item['amount'])}",
                f"tx_{mode}:{item['id']}"
            )
            for item in response['results']
        ]
        buttons += navigation_buttons(page, response['count'], f'tx_list:{mode}:{month}')
        buttons += [
            Button('⏪ Mês anterior', f'tx_list:{mode}:{month_key(month_start(month, -1))}:0'),
            Button('⏩ Próximo mês', f'tx_list:{mode}:{month_key(month_start(month, 1))}:0'),
            CANCEL_BUTTON,
        ]
        title = 'Selecione o lançamento' if response['count'] else 'Nenhum lançamento encontrado'
        self._messenger.send_menu(ctx, f'{title} ({start:%m/%Y}):', buttons)

    def show_fields(self, ctx, transaction_id):
        transaction = self._api.get_transaction(transaction_id)
        self._messenger.send_menu(ctx, f'{describe(transaction)}\n\nO que deseja alterar?', [
            Button('🏷️ Descrição', f'tx_descriptions:{transaction_id}:0'),
            *(Button(field.label, f'tx_field:{transaction_id}:{name}') for name, field in EDITABLE_FIELDS.items()),
            CANCEL_BUTTON,
        ])

    def ask_field(self, ctx, transaction_id, name):
        field = EDITABLE_FIELDS[name]
        self._messenger.ask(
            ctx, field.prompt, field.parse,
            lambda value: self._update(ctx, transaction_id, name, value)
        )

    def show_descriptions(self, ctx, transaction_id, page):
        buttons = paged_buttons(
            self._api.get_all_descriptions(), int(page), f'tx_descriptions:{transaction_id}',
            lambda item: Button(description_label(item), f"tx_description:{transaction_id}:{item['id']}")
        )
        self._messenger.send_menu(ctx, 'Selecione a nova descrição:', [*buttons, CANCEL_BUTTON])

    def change_description(self, ctx, transaction_id, description_id):
        self._update(ctx, transaction_id, 'description', int(description_id))

    def _update(self, ctx, transaction_id, field, value):
        self._api.patch_transaction(transaction_id, field, value)
        transaction = self._api.get_transaction(transaction_id)
        self._messenger.send(ctx, f'✅ Lançamento atualizado.\n\n{describe(transaction)}')

    def _confirm(self, ctx, transaction, question, action):
        self._messenger.send_menu(ctx, f'{describe(transaction)}\n\n{question}', [
            Button('🗑️ Excluir', f"{action}:{transaction['id']}"),
            CANCEL_BUTTON,
        ])

    def confirm_deletion(self, ctx, transaction_id):
        transaction = self._api.get_transaction(transaction_id)
        self._confirm(ctx, transaction, 'Excluir somente este lançamento?', 'tx_delete_ok')

    def delete(self, ctx, transaction_id):
        self._api.delete_transaction(transaction_id)
        self._messenger.send(ctx, '✅ O lançamento foi excluído.')

    def confirm_recurring_deletion(self, ctx, transaction_id):
        transaction = self._api.get_transaction(transaction_id)
        self._confirm(ctx, transaction, 'Excluir esta parcela e todas as seguintes?', f'tx_{RECURRING_MODE}_ok')

    def delete_recurring(self, ctx, transaction_id):
        transaction = self._api.get_transaction(transaction_id)
        from_date = datetime.fromisoformat(transaction['date']).date().isoformat()
        response = self._api.delete_recurring_transactions(transaction_id, from_date)
        self._messenger.send(ctx, f"✅ Parcelas excluídas: {response['count']}.")
