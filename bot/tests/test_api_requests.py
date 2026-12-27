from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from api_requests import ApiError, ApiRequests, ApiUnavailableError


def response(status_code, data=None):
    return Mock(
        status_code=status_code, ok=status_code < 400, content=b'' if data is None else b'x',
        json=Mock(return_value=data)
    )


@patch('api_requests.requests.request')
class ApiRequestsTests(TestCase):
    def setUp(self):
        self.api = ApiRequests('http://api/', 'refresh-ficticio')

    def test_reuses_access_token_and_sets_timeout(self, request):
        request.side_effect = [response(200, {'access': 'a'}), response(200, []), response(200, [])]
        self.api.get_all_categories()
        self.api.get_all_categories()
        self.assertEqual(request.call_count, 3)
        self.assertEqual(request.call_args.kwargs['headers'], {'Authorization': 'Bearer a'})
        self.assertTrue(all(call.kwargs['timeout'] for call in request.call_args_list))

    def test_renews_expired_access_token(self, request):
        request.side_effect = [
            response(200, {'access': 'a'}), response(401, {}), response(200, {'access': 'b'}), response(200, ['ok']),
        ]
        self.assertEqual(self.api.get_all_categories(), ['ok'])
        self.assertEqual(request.call_args.kwargs['headers'], {'Authorization': 'Bearer b'})

    def test_invalid_refresh_token(self, request):
        request.return_value = response(401, {})
        with self.assertRaisesRegex(ApiError, 'refresh token'):
            self.api.get_all_categories()

    def test_error_messages(self, request):
        for failure, expected in (
            (response(400, {'amount': ['Valor inválido.']}), 'Valor inválido.'),
            (response(409, {'detail': 'Em uso.'}), 'Em uso.'),
            (response(500, {'detail': 'interno'}), 'código 500'),
        ):
            with self.subTest(expected):
                request.side_effect = [response(200, {'access': 'a'}), failure]
                with self.assertRaisesRegex(ApiError, expected):
                    ApiRequests('http://api', 'r').delete_category(1)

    def test_connection_failure(self, request):
        request.side_effect = requests.Timeout
        with self.assertRaises(ApiUnavailableError):
            self.api.get_all_categories()
