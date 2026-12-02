import unittest

from bot.services.checkout_documents import checkout_document_links


class CheckoutDocumentLinksTests(unittest.TestCase):
    def test_explicit_origin_has_only_the_two_public_document_paths(self):
        self.assertEqual(checkout_document_links("https://Portal.Example.invalid:443/"), (
            ("Пользовательское соглашение", "https://portal.example.invalid/legal/user-agreement"),
            ("Политика конфиденциальности", "https://portal.example.invalid/legal/privacy-policy")))

    def test_configured_https_port_is_retained(self):
        self.assertEqual(checkout_document_links("https://portal.example.invalid:8443")[0][1],
                         "https://portal.example.invalid:8443/legal/user-agreement")

    def test_unicode_domain_is_canonicalized_without_changing_document_paths(self):
        self.assertEqual(checkout_document_links("https://пример.рф")[0][1],
                         "https://xn--e1afmkfd.xn--p1ai/legal/user-agreement")

    def test_unset_nonpublic_or_ambiguous_values_produce_no_links(self):
        for value in (None, "", 42, b"https://portal.example.invalid", "http://portal.example.invalid",
                      "https://localhost", "https://host.local", "https://host.internal", "https://host.localhost",
                      "https://127.0.0.1", "https://[::1]", "https://portal.example.invalid/path",
                      "https://portal.example.invalid?query=fixture", "https://portal.example.invalid#fragment",
                      "https://portal.example.invalid:invalid", "https://portal.example.invalid:65536",
                      " https://portal.example.invalid", "https://portal.example.invalid\n",
                      "https://bad_.example.invalid", "https://portal..invalid", "https://portal.example.invalid//",
                      "https://portal.example.invalid\\@other.example.invalid"):
            with self.subTest(value=value):
                self.assertEqual(checkout_document_links(value), ())

    def test_userinfo_is_never_copied_into_public_urls(self):
        for value in ("https://fixture-user:fixture-password@portal.example.invalid",
                      "https://fixture-token@portal.example.invalid", "https://@portal.example.invalid"):
            with self.subTest(value=value):
                self.assertEqual(checkout_document_links(value), ())


if __name__ == "__main__":
    unittest.main()
