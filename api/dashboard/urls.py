from django.urls import path

from dashboard.views import ExpenseSummaryView

urlpatterns = [
    path('', ExpenseSummaryView.as_view(), name='expense_summary'),
]
