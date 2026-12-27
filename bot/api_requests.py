from urllib.parse import quote

import requests

REQUEST_TIMEOUT_SECONDS = 15


class ApiError(Exception):
    """A API recusou a operação. A mensagem pode ser mostrada ao usuário."""


class ApiUnavailableError(ApiError):
    """Não houve resposta da API, então não se sabe se a operação foi concluída."""


class ApiRequests:
    def __init__(self, domain, refresh_token):
        self._base_url = f'{domain.rstrip("/")}/api/v1/'
        self._refresh_token = refresh_token
        self._access_token = None

    def _send(self, method, path, **kwargs):
        try:
            return requests.request(
                method, self._base_url + path, timeout=REQUEST_TIMEOUT_SECONDS, **kwargs
            )
        except requests.RequestException as error:
            raise ApiUnavailableError(
                'Não consegui falar com a API. Confira se a operação foi concluída antes de repetir.'
            ) from error

    def _renew_access_token(self):
        response = self._send('POST', 'token/refresh/', json={'refresh': self._refresh_token})
        if not response.ok:
            raise ApiError('O bot está sem acesso à API. Gere um novo refresh token.')
        self._access_token = response.json()['access']

    def _send_authenticated(self, method, path, **kwargs):
        headers = {'Authorization': f'Bearer {self._access_token}'}
        return self._send(method, path, headers=headers, **kwargs)

    def _request(self, method, path, data=None):
        if self._access_token is None:
            self._renew_access_token()

        response = self._send_authenticated(method, path, json=data)
        if response.status_code == requests.codes.unauthorized:
            self._renew_access_token()
            response = self._send_authenticated(method, path, json=data)

        if not response.ok:
            raise ApiError(self._describe_error(response))
        return response.json() if response.content else None

    @staticmethod
    def _describe_error(response):
        generic = f'A API não conseguiu concluir a operação (código {response.status_code}).'
        if response.status_code >= requests.codes.server_error:
            return generic
        try:
            errors = response.json()
        except ValueError:
            return generic
        if not isinstance(errors, dict):
            return generic

        messages = []
        for value in errors.values():
            messages.extend(value if isinstance(value, list) else [value])
        return ' '.join(str(message) for message in messages) or generic

    def get_all_categories(self):
        return self._request('GET', 'categories/')

    def get_category(self, category_id):
        return self._request('GET', f'categories/{category_id}/')

    def insert_category(self, name, category_type):
        return self._request('POST', 'categories/', {'name': name, 'type': category_type})

    def patch_category(self, category_id, name):
        return self._request('PATCH', f'categories/{category_id}/', {'name': name})

    def delete_category(self, category_id):
        self._request('DELETE', f'categories/{category_id}/')

    def get_top_descriptions(self):
        return self._request('GET', 'transactions/top-descriptions/')

    def get_all_descriptions(self):
        return self._request('GET', 'descriptions/')

    def get_description(self, description_id):
        return self._request('GET', f'descriptions/{description_id}/')

    def insert_description(self, category_id, name):
        return self._request('POST', 'descriptions/', {'category': category_id, 'name': name})

    def patch_description(self, description_id, name):
        return self._request('PATCH', f'descriptions/{description_id}/', {'name': name})

    def delete_description(self, description_id):
        self._request('DELETE', f'descriptions/{description_id}/')

    def get_transaction(self, transaction_id):
        return self._request('GET', f'transactions/{transaction_id}/')

    def get_transactions(self, start, end, limit, offset, only_recurring=False):
        """Lista os lançamentos com data em [start, end); espera datetimes com fuso horário."""
        conditions = [
            f'ge(date,{quote(start.isoformat())})',
            f'lt(date,{quote(end.isoformat())})',
            'ordering(-date)',
            f'limit={limit}',
            f'offset={offset}',
        ]
        if only_recurring:
            conditions.append('ne(recurrence_id,null())')
        return self._request('GET', f'transactions/?{"&".join(conditions)}')

    def insert_transaction(self, transaction):
        return self._request('POST', 'transactions/', transaction)

    def insert_recurring_transaction(self, transaction):
        return self._request('POST', 'transactions/recurring/', transaction)

    def patch_transaction(self, transaction_id, field, value):
        return self._request('PATCH', f'transactions/{transaction_id}/', {field: value})

    def delete_transaction(self, transaction_id):
        self._request('DELETE', f'transactions/{transaction_id}/')

    def delete_recurring_transactions(self, reference_id, from_date):
        return self._request(
            'DELETE',
            'transactions/delete-from-date/',
            {'original_id': reference_id, 'from_date': from_date}
        )
