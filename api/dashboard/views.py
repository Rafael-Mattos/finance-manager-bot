from django.contrib.auth.mixins import PermissionRequiredMixin
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from dashboard.forms import PAGE_SIZE, SummaryFilterForm
from dashboard.summary import ExpenseSummary

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


@method_decorator(never_cache, name='dispatch')
class ExpenseSummaryView(PermissionRequiredMixin, TemplateView):
    permission_required = 'transactions.view_transaction'
    template_name = 'dashboard/summary.html'

    def get_context_data(self, **kwargs):
        form = SummaryFilterForm(self.request.GET)
        summary = ExpenseSummary(form.interval, form.selected_category, form.selected_description)
        return super().get_context_data(
            form=form,
            summary=summary,
            latest=summary.latest(form.shown_count),
            next_shown=form.shown_count + PAGE_SIZE,
            **kwargs
        )

    def render_to_response(self, context, **kwargs):
        response = super().render_to_response(context, **kwargs)
        response['Content-Security-Policy'] = CONTENT_SECURITY_POLICY
        return response
