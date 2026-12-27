from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

MIN_AMOUNT = Decimal('0.01')


class Category(models.Model):
    name = models.CharField(max_length=50, verbose_name='Grupo')

    TYPE_CHOICES = [
        ("r", "Receita"),
        ("e", "Despesa"),
    ]
    type = models.CharField(max_length=1, choices=TYPE_CHOICES, verbose_name='Tipo da Transação')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        ordering = ['name']
        verbose_name = 'Categoria'

    def __str__(self):
        return self.name


class Description(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, verbose_name='Grupo')
    name = models.CharField(max_length=50, verbose_name='Descrição')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        ordering = ['category', 'name']
        verbose_name = 'Descrição'
        verbose_name_plural = 'Descrições'

    def __str__(self):
        return self.name


class Transaction(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, verbose_name='Grupo')
    description = models.ForeignKey(Description, on_delete=models.PROTECT, verbose_name='Descrição')
    user = models.ForeignKey(User, on_delete=models.PROTECT, verbose_name='Usuário')
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(MIN_AMOUNT)],
        verbose_name='Valor'
    )
    obs = models.CharField(max_length=100, null=True, blank=True, verbose_name='Observação')
    date = models.DateTimeField(default=timezone.now, verbose_name='Data')
    recurrence_id = models.UUIDField(
        null=True,
        blank=True,
        editable=False,
        db_index=True,
        verbose_name='Recorrência',
        help_text='Identifica as parcelas criadas juntas em um lançamento recorrente.'
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        ordering = ['date']
        verbose_name = 'Lançamento'

    def __str__(self):
        return f'{self.description} - {self.amount}'
