from django.urls import path

from dashboard.views import FinanceSummaryView

urlpatterns = [
    path('', FinanceSummaryView.as_view(), name='finance_summary'),
]
