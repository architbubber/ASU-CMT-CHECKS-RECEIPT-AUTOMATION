import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from receipt_codex_vision import configured_user_model, print_model_status


class ModelStatusTest(unittest.TestCase):
    def test_configured_model_and_override_printed_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CODEX_HOME": tmp}):
            config = Path(tmp) / "config.toml"
            config.write_text('model = "gpt-6.3-astra"\nother = "not printed"\n', encoding="utf-8")
            original = config.read_bytes()
            output = io.StringIO()
            with redirect_stdout(output):
                print_model_status()
            self.assertEqual(
                output.getvalue(),
                "Codex user config model: gpt-6.3-astra | "
                "Receipt app model: gpt-6.2-sol (reasoning: low)\n",
            )
            self.assertEqual(config.read_bytes(), original)

    def test_missing_or_malformed_config(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CODEX_HOME": tmp}):
            config = Path(tmp) / "config.toml"
            self.assertEqual(configured_user_model(), "not set (Codex default)")
            config.write_text("[projects]\n", encoding="utf-8")
            self.assertEqual(configured_user_model(), "not set (Codex default)")
            config.write_text('model = "unterminated', encoding="utf-8")
            self.assertIn("could not read", configured_user_model())


if __name__ == "__main__":
    unittest.main()
