"""BBC Master machine/submachine identity acceptance across runtime profiles."""

import unittest

from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


class Master128MachineIdentityTests(unittest.TestCase):
    def test_bbc_master_ddb_runs_in_each_language_and_interpreter_profile(self):
        profiles = (
            ("v1 compatibility", False, False, 1),
            ("v2plus", False, False, 2),
            ("v3text", True, False, 3),
            ("v3raster", False, True, 3),
        )
        for language in ("english", "spanish"):
            for name, text_only, raster, version in profiles:
                with self.subTest(language=language, profile=name):
                    ddb = bytearray(process_ddb(
                        [[entry(51, 90, 1, 22)]], version=version
                    ))
                    ddb[1] = 0x90 | int(language == "spanish")
                    ddb[2] = 1
                    result = run_interpreter(
                        bytes(ddb), language_profile=language,
                        v3_text_only=text_only, v3_raster=raster,
                        capture_flags=True, keys=b"",
                    )
                    self.assertNotIn(b"UNSUPPORTED DDB", result[0])
                    self.assertNotIn(b"BAD DDB DATA", result[0])

    def test_master_interpreter_rejects_unimplemented_bbc_submachine(self):
        ddb = bytearray(process_ddb([[entry(22)]], version=3))
        ddb[1] = 0x90
        ddb[2] = 2  # Reserved for a future, unimplemented BBC profile.
        output, *_ = run_interpreter(
            bytes(ddb), language_profile="english",
            v3_raster=True, keys=b"",
        )
        self.assertIn(b"UNSUPPORTED DDB", output)

