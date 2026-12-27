from django.contrib import admin

from transactions.models import Category, Description, Transaction


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'type')
    list_filter = ('type',)
    search_fields = ('name',)


@admin.register(Description)
class DescriptionAdmin(admin.ModelAdmin):
    list_display = ('name', 'category')
    list_filter = ('category',)
    list_select_related = ('category',)
    search_fields = ('name',)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('date', 'description', 'category', 'amount', 'user')
    list_filter = ('category', 'user')
    list_select_related = ('description', 'category', 'user')
    search_fields = ('description__name', 'obs')
    date_hierarchy = 'date'
    exclude = ('category',)
    readonly_fields = ('recurrence_id',)

    def save_model(self, request, obj, form, change):
        obj.category = obj.description.category
        super().save_model(request, obj, form, change)
