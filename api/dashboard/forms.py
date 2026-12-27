from dataclasses import dataclass
from datetime import date

from django import forms
from django.db.models import Q
from django.utils import timezone
from transactions.models import Category, Description

from dashboard.modes import EXPENSE, INCOME
from dashboard.periods import PRESETS, PeriodChoices, custom_period
from dashboard.selection import Selection, choose_mode, search_condition
from dashboard.templatetags.money import money

ALL_TYPES = ''
TYPE_CHOICES = [(ALL_TYPES, 'Tudo'), (EXPENSE, 'Despesas'), (INCOME, 'Receitas')]
TYPE_GROUPS = [(INCOME, 'Receitas'), (EXPENSE, 'Despesas')]
AMOUNT_STOPS = (0, 25, 50, 75, 100, 150, 200, 300, 400, 500, 750, 1000, 1500, 2000, 3000, 5000)
NO_LIMIT = len(AMOUNT_STOPS)
MAX_SEARCH_LENGTH = 100
PAGE_SIZE = 8
MAX_SHOWN = 1000
MAX_CUSTOM_DAYS = 3660
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)


@dataclass(frozen=True)
class Picker:
    """Lista de seleção múltipla, com as opções agrupadas."""
    name: str
    label: str
    plural: str
    search_label: str
    groups: list
    selected: list

    @property
    def text(self):
        if len(self.selected) > 1:
            return f'{len(self.selected)} {self.plural}'
        return self.selected[0].name if self.selected else self.label


class DateFilterField(forms.DateField):
    def __init__(self, **kwargs):
        super().__init__(input_formats=['%Y-%m-%d'], required=False, **kwargs)

    def validate(self, value):
        super().validate(value)
        if value and not MIN_DATE <= value <= MAX_DATE:
            raise forms.ValidationError('Use datas entre 2000 e 2100.')


class SummaryFilterForm(forms.Form):
    """Filtros da página. Valores inválidos geram um aviso e são trocados pelo padrão."""
    period = forms.ChoiceField(choices=PeriodChoices, required=False)
    start = DateFilterField(label='Data inicial')
    end = DateFilterField(label='Data final')
    type = forms.ChoiceField(choices=TYPE_CHOICES, required=False)
    search = forms.CharField(max_length=MAX_SEARCH_LENGTH, required=False)
    category = forms.TypedMultipleChoiceField(coerce=int, required=False)
    description = forms.TypedMultipleChoiceField(coerce=int, required=False)
    origin = forms.TypedMultipleChoiceField(coerce=int, required=False)
    low = forms.IntegerField(min_value=0, max_value=NO_LIMIT - 1, required=False)
    high = forms.IntegerField(min_value=1, max_value=NO_LIMIT, required=False)
    shown = forms.IntegerField(min_value=PAGE_SIZE, max_value=MAX_SHOWN, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._categories = list(Category.objects.order_by('name', 'id'))
        self._descriptions = list(Description.objects.select_related('category').order_by('name', 'id'))
        self.fields['category'].choices = self.fields['origin'].choices = self._choices(self._categories)
        self.fields['description'].choices = self._choices(self._descriptions)
        self.is_valid()
        self.interval = self._build_period()
        self.selected_categories = self._selected('category', self._available_categories())
        self.selected_descriptions = self._selected('description', self._available_descriptions())
        self.selection = self._build_selection()

    @staticmethod
    def _choices(items):
        return [(item.id, item.name) for item in items]

    def _selected(self, field, available):
        ids = self.cleaned_data.get(field, [])
        return [item for item in available if item.id in ids]

    def _available_categories(self):
        return [item for item in self._categories if self.selected_type in (ALL_TYPES, item.type)]

    def _available_descriptions(self):
        allowed = {item.id for item in self.selected_categories or self._available_categories()}
        return [item for item in self._descriptions if item.category_id in allowed]

    def _build_selection(self):
        condition = search_condition(self.search_text, self._categories, self._descriptions)
        if self.selected_type:
            condition &= Q(category__type=self.selected_type)
        if self.selected_categories:
            condition &= Q(category__in=self.selected_categories)
        if self.selected_descriptions:
            condition &= Q(description__in=self.selected_descriptions)

        mode = choose_mode(self.selected_type, condition, self.selected_categories)
        if self.low_stop > 0:
            condition &= Q(amount__gte=AMOUNT_STOPS[self.low_stop])
        if self.high_stop < NO_LIMIT:
            condition &= Q(amount__lte=AMOUNT_STOPS[self.high_stop])

        category = self.selected_categories[0] if len(self.selected_categories) == 1 else None
        return Selection(
            condition=condition,
            mode=mode,
            category=category,
            group_by='description' if category or self.selected_descriptions else 'category',
            is_partial=self.is_partial,
        )

    def clean(self):
        data = super().clean()
        if (data.get('low') or 0) >= (data.get('high') or NO_LIMIT):
            self.add_error('high', 'O valor mínimo deve ser menor que o máximo.')
            data.pop('low')

        if data.get('period') == PeriodChoices.CUSTOM and not self.errors:
            self._clean_custom_period(data)
        return data

    @staticmethod
    def _clean_custom_period(data):
        if not data.get('start') or not data.get('end'):
            raise forms.ValidationError('Informe a data inicial e a final.')

        data['start'], data['end'] = sorted((data['start'], data['end']))
        if (data['end'] - data['start']).days >= MAX_CUSTOM_DAYS:
            raise forms.ValidationError('Escolha um intervalo de até 10 anos.')

    def _build_period(self):
        if self.selected_period == PeriodChoices.CUSTOM:
            return custom_period(self.cleaned_data['start'], self.cleaned_data['end'])
        return PRESETS[self.selected_period](timezone.localdate())

    @property
    def selected_period(self):
        period = self.cleaned_data.get('period') or PeriodChoices.CURRENT_MONTH
        if period == PeriodChoices.CUSTOM and self.errors:
            return PeriodChoices.CURRENT_MONTH
        return period

    @property
    def date_limits(self):
        return MIN_DATE.isoformat(), MAX_DATE.isoformat()

    @property
    def selected_type(self):
        return self.cleaned_data.get('type', ALL_TYPES)

    @property
    def search_text(self):
        return self.cleaned_data.get('search', '')

    @property
    def low_stop(self):
        return self.cleaned_data.get('low') or 0

    @property
    def high_stop(self):
        return self.cleaned_data.get('high') or NO_LIMIT

    @property
    def last_stop(self):
        return NO_LIMIT

    @property
    def stop_labels(self):
        return [money(stop).removesuffix(',00') for stop in AMOUNT_STOPS] + ['Sem limite']

    @property
    def category_ids(self):
        return [category.id for category in self.selected_categories]

    @property
    def origin_ids(self):
        return self.cleaned_data.get('origin', [])

    @property
    def pickers(self):
        categories, descriptions = self._available_categories(), self._available_descriptions()
        by_type = [(label, [item for item in categories if item.type == kind]) for kind, label in TYPE_GROUPS]
        by_category = [
            (category.name, [item for item in descriptions if item.category_id == category.id])
            for category in categories
        ]
        return [
            Picker(
                'category', 'Categorias', 'categorias', 'Buscar categoria',
                self._filled(by_type), self.selected_categories
            ),
            Picker(
                'description', 'Descrições', 'descrições', 'Buscar descrição',
                self._filled(by_category), self.selected_descriptions
            ),
        ]

    @staticmethod
    def _filled(groups):
        return [group for group in groups if group[1]]

    @property
    def shown_count(self):
        return self.cleaned_data.get('shown') or PAGE_SIZE

    @property
    def is_partial(self):
        has_amount_limit = self.low_stop > 0 or self.high_stop < NO_LIMIT
        return bool(self.selected_categories or self.selected_descriptions or self.search_text or has_amount_limit)

    @property
    def is_filtered(self):
        return bool(self.is_partial or self.selected_type or self.selected_period != PeriodChoices.CURRENT_MONTH)

    @property
    def messages(self):
        return [message for errors in self.errors.values() for message in errors]
