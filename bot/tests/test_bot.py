import logging
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from api_requests import ApiError, ApiRequests
from finance_manager_bot import FinanceBot

USER, RELATIVE, STRANGER = 1, 2, 99
GROUP = -100
CALLBACK_DATA_LIMIT_BYTES = 64
LONG_NAME = 'Nome: com dois-pontos e acentuação ' + 'ã' * 15

CATEGORY = {'id': 3, 'name': LONG_NAME, 'type': 'e'}
DESCRIPTION = {'id': 7, 'name': LONG_NAME, 'category': CATEGORY}
TRANSACTION = {
    'id': 5, 'amount': '10.00', 'obs': None, 'date': '2025-07-10T00:00:00-03:00',
    'category': CATEGORY, 'description': DESCRIPTION,
}


class FakeTelegram:
    """Guarda o que foi enviado, sem acessar a rede."""

    def __init__(self):
        self.sent = []
        self.deleted = []

    def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append(SimpleNamespace(
            message_id=len(self.sent), chat_id=chat_id, text=text,
            buttons=[b for row in reply_markup.keyboard for b in row] if reply_markup else []
        ))
        return self.sent[-1]

    def delete_message(self, chat_id, message_id):
        self.deleted.append(message_id)

    def answer_callback_query(self, call_id):
        pass


class BotTests(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.telegram = FakeTelegram()
        self.api = Mock(spec=ApiRequests)
        self.api.get_all_categories.return_value = [CATEGORY]
        self.api.get_category.return_value = CATEGORY
        self.api.get_all_descriptions.return_value = [DESCRIPTION]
        self.api.get_description.return_value = DESCRIPTION
        self.api.get_top_descriptions.return_value = [{
            'category__id': 3, 'category__name': 'C', 'description__id': 7, 'description__name': 'D', 'total': 1,
        }]
        self.api.get_transaction.return_value = TRANSACTION
        self.api.get_transactions.return_value = {'count': 1, 'results': [TRANSACTION]}
        self.api.insert_category.side_effect = lambda name, _: {'name': name}
        self.api.insert_description.side_effect = lambda _, name: {'name': name}
        self.api.insert_recurring_transaction.return_value = {'count': 3}
        self.api.delete_recurring_transactions.return_value = {'count': 2}
        self.bot = FinanceBot(self.telegram, self.api, frozenset({USER, RELATIVE}))

    def write(self, *texts, user=USER, chat=None):
        for text in texts:
            self.bot.on_message(SimpleNamespace(
                from_user=SimpleNamespace(id=user), chat=SimpleNamespace(id=chat or user), text=text
            ))

    def tap(self, *actions, user=USER, chat=None):
        for action in actions:
            self.bot.on_button(SimpleNamespace(
                id='1', from_user=SimpleNamespace(id=user), data=action,
                message=SimpleNamespace(chat=SimpleNamespace(id=chat or user))
            ))

    @property
    def last(self):
        return self.telegram.sent[-1]

    def assert_last(self, text):
        self.assertIn(text, self.last.text)

    def test_strangers_are_ignored(self):
        self.write('10', user=STRANGER)
        self.tap('category_delete_ok:3', user=STRANGER)
        self.assertEqual(self.telegram.sent, [])
        self.assertEqual(self.api.mock_calls, [])

    def test_text_shows_the_three_menus(self):
        self.write('/start')
        self.assertEqual(len(self.telegram.sent), 3)

    def test_simple_entry(self):
        self.write('1.234,56')
        self.tap('entry_description:7', 'entry_save')
        self.api.insert_transaction.assert_called_once_with({'amount': '1234.56', 'description': 7})
        self.assert_last('✅')

    def test_recurring_entry_with_all_fields(self):
        self.write('10')
        self.tap('entry_description:7', 'entry_obs')
        self.write('mercado')
        self.tap('entry_date')
        self.write('amanhã')
        self.assert_last('Data inválida')
        self.write('15/05/2025')
        self.tap('entry_repeat')
        self.write('3')
        self.tap('entry_save')
        self.api.insert_recurring_transaction.assert_called_once_with({
            'amount': '10', 'description': 7, 'obs': 'mercado', 'date': '2025-05-15', 'repeat': 3,
        })
        self.assert_last('✅ 3 lançamentos')

    def test_double_tap_saves_once(self):
        self.write('10')
        self.tap('entry_description:7', 'entry_save', 'entry_save')
        self.api.insert_transaction.assert_called_once()
        self.assert_last('expirou')

    def test_failed_save_is_reported_and_can_be_retried(self):
        self.api.insert_transaction.side_effect = [ApiError('Recusado.'), {}]
        self.write('10')
        self.tap('entry_description:7', 'entry_save')
        self.assert_last('Recusado.')
        self.tap('entry_save')
        self.assert_last('✅')

    def test_people_do_not_interfere_with_each_other(self):
        self.write('10', chat=GROUP)
        self.tap('entry_description:7', 'entry_obs', chat=GROUP)
        self.write('intruso', user=STRANGER, chat=GROUP)
        self.write('oi', user=RELATIVE, chat=GROUP)
        self.write('minha observação', chat=GROUP)
        self.tap('entry_save', chat=GROUP)
        self.assertEqual(self.api.insert_transaction.call_args.args[0]['obs'], 'minha observação')

    def test_command_abandons_pending_question(self):
        self.tap('category_new')
        self.write('/menu', 'texto qualquer')
        self.api.insert_category.assert_not_called()

    def test_category_flow(self):
        self.tap('category_new')
        self.write(LONG_NAME)
        self.tap('category_type:e')
        self.api.insert_category.assert_called_once_with(LONG_NAME, 'e')
        self.tap('category_list:edit:0', 'category_edit:3')
        self.write('Novo')
        self.api.patch_category.assert_called_once_with('3', 'Novo')
        self.tap('category_delete:3')
        self.api.delete_category.assert_not_called()
        self.tap('category_delete_ok:3')
        self.api.delete_category.assert_called_once_with('3')

    def test_failure_is_not_reported_as_success(self):
        self.api.patch_description.side_effect = ApiError('Falhou.')
        self.tap('description_edit:7')
        self.write('Novo')
        self.assert_last('Falhou.')
        self.assertFalse(any('✅' in message.text for message in self.telegram.sent))

    def test_description_flow(self):
        self.tap('description_new')
        self.write(LONG_NAME)
        self.tap('description_category:3')
        self.api.insert_description.assert_called_once_with('3', LONG_NAME)
        self.tap('description_delete:7', 'description_delete_ok:7')
        self.api.delete_description.assert_called_once_with('7')

    def test_edit_transaction(self):
        self.tap('tx_month:edit', 'tx_edit:5', 'tx_field:5:amount')
        self.write('20,00')
        self.api.patch_transaction.assert_called_with('5', 'amount', '20.00')
        self.tap('tx_descriptions:5:0', 'tx_description:5:7')
        self.api.patch_transaction.assert_called_with('5', 'description', 7)

    def test_delete_transaction_requires_confirmation(self):
        self.tap('tx_month:delete', 'tx_delete:5')
        self.api.delete_transaction.assert_not_called()
        self.tap('tx_delete_ok:5')
        self.api.delete_transaction.assert_called_once_with('5')

    def test_delete_recurring(self):
        self.tap('tx_month:recurring')
        self.assertTrue(self.api.get_transactions.call_args.kwargs['only_recurring'])
        self.tap('tx_recurring:5', 'tx_recurring_ok:5')
        self.api.delete_recurring_transactions.assert_called_once_with('5', '2025-07-10')

    def test_month_navigation_crosses_the_year(self):
        self.tap('tx_list:edit:2025-12:0')
        start, end = self.api.get_transactions.call_args.args[:2]
        self.assertEqual((start.isoformat(), end.isoformat()), ('2025-12-01T00:00:00-03:00', '2026-01-01T00:00:00-03:00'))
        self.assertIn('tx_list:edit:2026-01:0', [b.callback_data for b in self.last.buttons])

    def test_long_lists_are_paged(self):
        self.api.get_all_descriptions.return_value = [{**DESCRIPTION, 'id': i} for i in range(45)]
        for page, items in ((0, 20), (1, 20), (2, 5)):
            self.tap(f'description_list:edit:{page}')
            actions = [b.callback_data for b in self.last.buttons]
            self.assertEqual(sum(a.startswith('description_edit:') for a in actions), items)

    def test_every_button_is_valid(self):
        self.write('/menu', '10')
        pending, visited = {b.callback_data for m in self.telegram.sent for b in m.buttons}, set()
        while pending:
            action = pending.pop()
            visited.add(action)
            self.assertLessEqual(len(action.encode()), CALLBACK_DATA_LIMIT_BYTES)
            if action.startswith('tx_list:'):
                continue
            first = len(self.telegram.sent)
            self.write('10')
            self.tap('entry_description:7', action)
            new = self.telegram.sent[first:]
            self.assertFalse([m.text for m in new if 'inesperado' in m.text], action)
            pending |= {b.callback_data for m in new for b in m.buttons} - visited
        self.assertGreater(len(visited), 20)

    def test_unknown_button_from_old_version(self):
        self.tap('edit_transaction')
        self.assert_last('expirou')
