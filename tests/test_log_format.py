import re
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from run_etl import LOG_PATTERN


class WebLogFormatTest(unittest.TestCase):
    def test_generated_log_line_matches_combined_format(self):
        line = (
            '20.146.73.246 - user000948 [13/Nov/2025:07:51:41 +0000] '
            '"GET /catalog HTTP/1.1" 200 512 "-" '
            '"Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/537.36 Chrome/125.0 Safari/537.36"'
        )

        match = LOG_PATTERN.match(line)

        self.assertIsNotNone(match)
        self.assertEqual(match.group("ip"), "20.146.73.246")
        self.assertEqual(match.group("username"), "user000948")
        self.assertEqual(match.group("status"), "200")
        self.assertEqual(match.group("bytes"), "512")

    def test_pattern_represents_apache_combined_shape(self):
        apache_combined_shape = re.compile(
            r'^\S+ \S+ \S+ \[[^\]]+\] "[^"]*" \d{3} \S+ "[^"]*" "[^"]*"$'
        )
        sample = (
            'bad-ip - user999999 [bad-time] "GET /broken HTTP/1.1" 500 0 "-" "-"'
        )

        self.assertRegex(sample, apache_combined_shape)
        self.assertIsNotNone(LOG_PATTERN.match(sample))


if __name__ == "__main__":
    unittest.main()
