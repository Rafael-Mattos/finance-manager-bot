from unittest import TestCase

from formatting import (
    InvalidInputError, format_amount, format_date, parse_amount, parse_date, parse_name, parse_repeat
)


class FormattingTests(TestCase):
    def test_parse_amount(self):
        for text, expected in (
            ('10', '10'), ('10,5', '10.5'), ('10.50', '10.50'), (' 1.234,56 ', '1234.56'), ('1.234', '1234'),
        ):
            with self.subTest(text):
                self.assertEqual(parse_amount(text), expected)

    def test_invalid_values(self):
        for parse, texts in (
            (parse_amount, ('', '0', '-5', 'NaN', 'Infinity', '1e5', '1,234', '100000000', 'oi')),
            (parse_date, ('', '2025-05-15', '31/02/2025')),
            (parse_repeat, ('', '-1', '1,5', '1201', 'dez')),
            (parse_name, ('', '   ', 'x' * 51)),
        ):
            for text in texts:
                with self.subTest(parse=parse.__name__, text=text), self.assertRaises(InvalidInputError):
                    parse(text)

    def test_valid_date_repeat_and_output(self):
        self.assertEqual(parse_date('15/05/2025'), '2025-05-15')
        self.assertEqual(parse_repeat('0'), 0)
        self.assertEqual(format_amount('1234567.8'), 'R$ 1.234.567,80')
        self.assertEqual(format_date('2025-05-15T00:00:00-03:00'), '15/05/2025')
