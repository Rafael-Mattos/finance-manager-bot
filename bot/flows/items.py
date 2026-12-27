from abc import abstractmethod

from flows.base import CANCEL_BUTTON, Flow, description_label, paged_buttons
from formatting import parse_name
from messenger import Button

TYPE_LABELS = {'r': 'receita', 'e': 'despesa'}


class ItemFlow(Flow):
    """Cria, edita e exclui cadastros simples, identificados por um nome."""
    key = None
    title = None

    @property
    def actions(self):
        return {
            f'{self.key}_new': self.ask_new_name,
            f'{self.key}_list': self.show_items,
            f'{self.key}_edit': self.ask_edited_name,
            f'{self.key}_delete': self.confirm_deletion,
            f'{self.key}_delete_ok': self.delete,
        }

    @abstractmethod
    def _get_all(self):
        pass

    @abstractmethod
    def _get(self, item_id):
        pass

    @abstractmethod
    def _rename(self, item_id, name):
        pass

    @abstractmethod
    def _delete(self, item_id):
        pass

    @abstractmethod
    def _label(self, item):
        pass

    @abstractmethod
    def _continue_creation(self, ctx):
        """Pede o que falta, além do nome, para criar o item."""

    def show_menu(self, ctx):
        self._messenger.send_menu(ctx, f'Opções para {self.title}:', [
            Button('➕ Criar', f'{self.key}_new'),
            Button('✏️ Editar', f'{self.key}_list:edit:0'),
            Button('🗑️ Excluir', f'{self.key}_list:delete:0'),
        ], buttons_per_row=3)

    def ask_new_name(self, ctx):
        def save_name(name):
            self._drafts[ctx] = name
            self._continue_creation(ctx)

        self._messenger.ask(ctx, f'Digite o nome da {self.title} a ser criada:', parse_name, save_name)

    def show_items(self, ctx, mode, page):
        items = self._get_all()
        if not items:
            self._messenger.send(ctx, f'Nenhuma {self.title} cadastrada.')
            return

        buttons = paged_buttons(
            items, int(page), f'{self.key}_list:{mode}',
            lambda item: Button(self._label(item), f"{self.key}_{mode}:{item['id']}")
        )
        self._messenger.send_menu(ctx, f'Selecione a {self.title}:', [*buttons, CANCEL_BUTTON])

    def ask_edited_name(self, ctx, item_id):
        old_name = self._get(item_id)['name']

        def rename(name):
            self._rename(item_id, name)
            self._messenger.send(ctx, f'✅ A {self.title} "{old_name}" agora se chama "{name}".')

        self._messenger.ask(ctx, f'Digite o novo nome da {self.title} "{old_name}":', parse_name, rename)

    def confirm_deletion(self, ctx, item_id):
        name = self._label(self._get(item_id))
        self._messenger.send_menu(ctx, f'Excluir a {self.title} "{name}"?', [
            Button('🗑️ Excluir', f'{self.key}_delete_ok:{item_id}'),
            CANCEL_BUTTON,
        ])

    def delete(self, ctx, item_id):
        self._delete(item_id)
        self._messenger.send(ctx, f'✅ A {self.title} foi excluída.')


class CategoryFlow(ItemFlow):
    key = 'category'
    title = 'categoria'

    @property
    def actions(self):
        return {**super().actions, 'category_type': self.create}

    def _get_all(self):
        return self._api.get_all_categories()

    def _get(self, item_id):
        return self._api.get_category(item_id)

    def _rename(self, item_id, name):
        self._api.patch_category(item_id, name)

    def _delete(self, item_id):
        self._api.delete_category(item_id)

    def _label(self, item):
        return f"{item['name']} ({TYPE_LABELS[item['type']]})"

    def _continue_creation(self, ctx):
        self._messenger.send_menu(ctx, 'Selecione o tipo da categoria:', [
            Button('➕ Receita', 'category_type:r'),
            Button('➖ Despesa', 'category_type:e'),
            CANCEL_BUTTON,
        ])

    def create(self, ctx, category_type):
        category = self._api.insert_category(self._draft(ctx), category_type)
        del self._drafts[ctx]
        self._messenger.send(ctx, f"✅ A categoria \"{category['name']}\" foi criada.")


class DescriptionFlow(ItemFlow):
    key = 'description'
    title = 'descrição'

    @property
    def actions(self):
        return {
            **super().actions,
            'description_categories': self.show_categories,
            'description_category': self.create,
        }

    def _get_all(self):
        return self._api.get_all_descriptions()

    def _get(self, item_id):
        return self._api.get_description(item_id)

    def _rename(self, item_id, name):
        self._api.patch_description(item_id, name)

    def _delete(self, item_id):
        self._api.delete_description(item_id)

    def _label(self, item):
        return description_label(item)

    def _continue_creation(self, ctx):
        self.show_categories(ctx, 0)

    def show_categories(self, ctx, page):
        categories = self._api.get_all_categories()
        if not categories:
            self._messenger.send(ctx, 'Crie uma categoria antes de criar a descrição.')
            return

        buttons = paged_buttons(
            categories, int(page), 'description_categories',
            lambda item: Button(
                f"{item['name']} ({TYPE_LABELS[item['type']]})", f"description_category:{item['id']}"
            )
        )
        self._messenger.send_menu(ctx, 'Selecione a categoria da descrição:', [*buttons, CANCEL_BUTTON])

    def create(self, ctx, category_id):
        description = self._api.insert_description(category_id, self._draft(ctx))
        del self._drafts[ctx]
        self._messenger.send(ctx, f"✅ A descrição \"{description['name']}\" foi criada.")
