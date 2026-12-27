from abc import ABC, abstractmethod

EXPENSE = 'e'
INCOME = 'r'


class SummaryMode(ABC):
    """Define como o resumo calcula o total e descreve os resultados."""
    is_balance = False
    tone = 'none'
    evolution_title = ''
    detail_title = ''
    good_label = ''
    bad_label = ''
    facts_template = 'dashboard/_facts_type.html'

    @abstractmethod
    def total(self, income, expense):
        pass

    @abstractmethod
    def heading(self, total, is_partial):
        pass

    @abstractmethod
    def series(self, income, expense):
        pass

    def improved(self, difference):
        return difference > 0

    def listed_amount(self, transaction):
        return transaction.amount


class ExpenseMode(SummaryMode):
    evolution_title = 'Evolução dos gastos'
    detail_title = 'Gastos por descrição'
    biggest_label = 'Maior gasto'
    good_label = 'Gastou menos'
    bad_label = 'Gastou mais'

    def total(self, income, expense):
        return expense

    def heading(self, total, is_partial):
        return 'Gastos'

    def series(self, income, expense):
        return [expense]

    def improved(self, difference):
        return difference < 0


class IncomeMode(SummaryMode):
    tone = 'income'
    evolution_title = 'Evolução das receitas'
    detail_title = 'Receitas por descrição'
    biggest_label = 'Maior receita'
    good_label = 'Recebeu mais'
    bad_label = 'Recebeu menos'

    def total(self, income, expense):
        return income

    def heading(self, total, is_partial):
        return 'Recebido'

    def series(self, income, expense):
        return [income]


class BalanceMode(SummaryMode):
    is_balance = True
    evolution_title = 'Receitas e despesas'
    detail_title = 'Receitas e gastos por descrição'
    good_label = 'Melhorou o saldo'
    bad_label = 'Piorou o saldo'
    facts_template = 'dashboard/_facts_balance.html'

    def total(self, income, expense):
        return income - expense

    def heading(self, total, is_partial):
        if is_partial:
            return 'Saldo dos lançamentos filtrados'
        return 'Faltou no período' if total < 0 else 'Sobrou no período'

    def series(self, income, expense):
        return [income, expense]

    def listed_amount(self, transaction):
        return transaction.amount if transaction.category.type == INCOME else -transaction.amount


BALANCE_MODE = BalanceMode()
TYPE_MODES = {EXPENSE: ExpenseMode(), INCOME: IncomeMode()}
