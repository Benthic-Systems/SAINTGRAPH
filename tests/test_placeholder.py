"""Trivial placeholder test for the CHALDEA skeleton."""

import unittest

import chaldea


class TestPlaceholder(unittest.TestCase):
    def test_package_imports(self):
        self.assertIsNotNone(chaldea)


if __name__ == "__main__":
    unittest.main()
