from datetime import date

from django import forms
from django.utils import timezone
from transactions.models import Category, Description

from dashboard.periods import PRESETS, PeriodChoices, custom_period

EXPENSE = 'e'
PAGE_SIZE = 8
MAX_SHOWN = 1000
MAX_CUSTOM_DAYS = 3660
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)


class DescriptionChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, description):
        return f'{description.name} ({description.category.name})'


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
    category = forms.ModelChoiceField(
        Category.objects.filter(type=EXPENSE), required=False,
        label='Categoria', empty_label='Todas as categorias',
        widget=forms.Select(attrs={'class': 'field'})
    )
    description = DescriptionChoiceField(
        Description.objects.filter(category__type=EXPENSE).select_related('category').order_by('name'),
        required=False, label='Descrição', empty_label='Todas as descrições',
        widget=forms.Select(attrs={'class': 'field'})
    )
    shown = forms.IntegerField(min_value=PAGE_SIZE, max_value=MAX_SHOWN, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_valid()
        self.interval = self._build_period()
        if self.selected_category:
            choices = self.fields['description'].queryset.filter(category=self.selected_category)
            self.fields['description'].queryset = choices

    def clean(self):
        data = super().clean()
        category, description = data.get('category'), data.get('description')
        if category and description and description.category_id != category.id:
            data['description'] = None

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
    def selected_category(self):
        return self.cleaned_data.get('category')

    @property
    def selected_description(self):
        return self.cleaned_data.get('description')

    @property
    def shown_count(self):
        return self.cleaned_data.get('shown') or PAGE_SIZE

    @property
    def is_filtered(self):
        return bool(
            self.selected_category or self.selected_description or self.selected_period != PeriodChoices.CURRENT_MONTH
        )

    @property
    def messages(self):
        return [message for errors in self.errors.values() for message in errors]
