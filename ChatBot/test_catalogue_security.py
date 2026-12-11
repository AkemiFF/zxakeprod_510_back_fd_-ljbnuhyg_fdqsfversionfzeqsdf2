from django.test import SimpleTestCase
from ChatBot.utils import parse_search, execute_and_display_query

class CatalogueSearchTests(SimpleTestCase):
    def test_valid_search(self):
        self.assertEqual(parse_search('{"city":"Tana","sort":"price_desc","limit":2}')["limit"], 2)

    def test_reject_code_and_unapproved_fields(self):
        for raw in ('not json', '{"model":"Client"}', '{"sort":"password"}', '{"limit":100}', '{"limit":true}', '{"city":{"password":"x"}}'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    execute_and_display_query(raw)
