from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.response import Response


class ProtectedDestroyMixin:
    """Responde 409, em vez de erro 500, ao excluir um registro que está em uso."""

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'detail': 'Não é possível excluir: existem registros vinculados.'},
                status=status.HTTP_409_CONFLICT
            )
