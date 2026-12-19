"""Pure release configuration tests; no network or AWS account."""
import unittest
from build_frontend_release import validated_api_url

class ReleaseTests(unittest.TestCase):
    def test_full_api_url(self):
        self.assertEqual(validated_api_url("https://example.invalid/api/v1/"),"https://example.invalid/api/v1")
    def test_invalid_endpoints(self):
        for value in ("http://example.invalid/api/v1","https://example.invalid",
                      "https://user@example.invalid/api/v1","https://example.invalid/api/v1?key=fixture",
                      "https://example.invalid/api/v1#fragment"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validated_api_url(value)

if __name__=="__main__":
    unittest.main()
