"""Deterministic native CPU checks and original English Spectrum V2 evidence."""

from collections import Counter
import re
import subprocess
import unittest

from py65.devices.mpu6502 import MPU

from tests.spectrum_original import run_original
from tests.test_master128_doall import doall_ddb
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb, with_vocabulary


PROFILES = ("english", "spanish")
PERCENTAGES = (0, 1, 50, 99, 100, 101, 127, 128, 254, 255)


class RandomCpu:
    """Call actual linked routines; labels come from the assembler, not offsets."""

    def __init__(self, profile):
        stem = ROOT / "generated-artifacts" / f"random-test-{profile}"
        subprocess.run([
            "ca65", "--cpu", "6502", "-g", "-o", str(stem.with_suffix(".o")),
            str(ROOT / "src/master128" / f"master128_interpreter_{profile}.s"),
        ], check=True, capture_output=True)
        subprocess.run([
            "ld65", "-C", str(ROOT / "src/master128/master128_bootstrap.cfg"),
            "-o", str(stem.with_suffix(".bin")), "-Ln", str(stem.with_suffix(".lbl")),
            str(stem.with_suffix(".o")),
        ], check=True, capture_output=True)
        self.labels = {
            name: int(address, 16)
            for address, name in re.findall(
                r"^al ([0-9A-F]+) \.([^\s]+)$",
                stem.with_suffix(".lbl").read_text(), re.MULTILINE,
            )
        }
        memory = [0] * 65536
        image = stem.with_suffix(".bin").read_bytes()
        memory[0xE00:0xE00 + len(image)] = image
        memory[0xFFF1] = 0x60
        self.cpu = MPU(memory=memory)
        self.clock_reads = 0
        self.clock = 0

    def get(self, name):
        return self.cpu.memory[self.labels[name]]

    def set(self, name, value):
        self.cpu.memory[self.labels[name]] = value

    def call(self, name, *, condition=False):
        cpu = self.cpu
        cpu.pc = self.labels[name]
        cpu.sp = 0xFD
        cpu.memory[0x1FE:0x200] = [0xFF, 0x5F]  # RTS -> $6000
        stops = {0x6000}
        if condition:
            stops = {self.labels[n] for n in ("execute_condacts", "next_process_entry")}
        for _ in range(10000):
            if cpu.pc in stops:
                assert cpu.sp == (0xFD if condition else 0xFF), "unbalanced routine stack"
                return cpu.a if not condition else cpu.pc == self.labels["execute_condacts"]
            if cpu.pc == 0xFFF1:
                assert cpu.a == 1
                pointer = cpu.x | cpu.y << 8
                cpu.memory[pointer:pointer + 5] = self.clock.to_bytes(5, "little")
                self.clock_reads += 1
            cpu.step()
        raise AssertionError(f"{name} did not finish")

class RandomGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engines = {profile: RandomCpu(profile) for profile in PROFILES}

    def test_raw_generator_has_a_nonzero_maximal_cycle(self):
        for profile, engine in self.engines.items():
            with self.subTest(profile=profile):
                engine.set("prompt_random_state", 1)
                reads = engine.clock_reads
                values = [engine.call("random_byte") for _ in range(255)]
                self.assertEqual(set(values), set(range(1, 256)))
                self.assertEqual(engine.get("prompt_random_state"), 1)
                self.assertEqual(engine.clock_reads, reads)

    def test_percent_sampler_is_exactly_balanced_over_a_complete_cycle(self):
        for profile, engine in self.engines.items():
            with self.subTest(profile=profile):
                engine.set("prompt_random_state", 1)
                values = [engine.call("random_percent") for _ in range(200)]
                self.assertEqual(Counter(values), Counter({i: 2 for i in range(1, 101)}))
                self.assertEqual(engine.get("prompt_random_state"), 1)
                self.assertGreater(len(set(values[:10])), 1)

    def test_zero_clock_and_every_clock_byte_seed_safely_only_once(self):
        for profile, engine in self.engines.items():
            for clock in (0, 1, 12, 0xFFFFFFFFFF, *(1 << (8*i) for i in range(5))):
                with self.subTest(profile=profile, clock=clock):
                    engine.clock = clock
                    engine.set("prompt_random_state", 0)
                    reads = engine.clock_reads
                    values = [engine.call("random_percent") for _ in range(200)]
                    self.assertTrue(all(1 <= v <= 100 for v in values))
                    self.assertEqual(engine.clock_reads, reads + 1)
                    self.assertNotEqual(engine.get("prompt_random_state"), 0)

    def test_chance_exact_success_counts_and_prior_status_over_the_whole_cycle(self):
        for profile, engine in self.engines.items():
            for percent in PERCENTAGES:
                for done in (0, 1):
                    with self.subTest(profile=profile, percent=percent, done=done):
                        engine.set("prompt_random_state", 1)
                        engine.set("parameter_one", percent)
                        engine.set("process_succeeded", done)
                        flags = engine.labels["flags"]
                        before = engine.cpu.memory[flags:flags + 256]
                        successes = sum(engine.call("condact_chance", condition=True)
                                        for _ in range(200))
                        self.assertEqual(successes, 2 * min(percent, 100))
                        self.assertEqual(engine.get("process_succeeded"), done)
                        self.assertEqual(engine.get("prompt_random_state"), 1)
                        self.assertEqual(engine.cpu.memory[flags:flags + 256], before)

    def test_chance_consumes_one_sample_even_for_certain_outcomes(self):
        for profile, engine in self.engines.items():
            for percent in PERCENTAGES:
                engine.set("prompt_random_state", 100)  # exercises rejection
                draw = engine.call("random_percent")
                expected_state = engine.get("prompt_random_state")
                engine.set("prompt_random_state", 100)
                engine.set("parameter_one", percent)
                success = engine.call("condact_chance", condition=True)
                self.assertEqual(success, draw <= percent)
                self.assertEqual(engine.get("prompt_random_state"), expected_state)


class RandomCondactTests(unittest.TestCase):
    def native(self, data, profile, **kwargs):
        output, _, _, _, flags, *extra = run_interpreter(
            data, keys=b"", capture_flags=True, language_profile=profile, **kwargs,
        )
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertNotIn(b"BAD DDB", output)
        return output, flags, extra

    def test_random_destinations_indirection_action_status_and_matching(self):
        for version in (1, 2, 3):
            for profile in PROFILES:
                for destination in (0, 33, 34, 35, 36, 43, 44, 45, 70, 255):
                    for indirect in (False, True):
                        with self.subTest(version=version, profile=profile,
                                          destination=destination, indirect=indirect):
                            setup = (51, 70, destination) if indirect else ()
                            match = ({33: {"verb": 2}, 34: {"noun": 2}}
                                     .get(destination, {}))
                            data = process_ddb([[
                                entry(*setup, 95 | (128 if indirect else 0),
                                      70 if indirect else destination,
                                      114, 51, 80, 1),
                                entry(51, 81, 1, 22, **match),
                                entry(51, 82, 1, 22),
                            ]], version=version)
                            output, flags, extra = self.native(
                                data, profile, clock_ticks=1, decimal_flag=True,
                                capture_clock_reads=True,
                            )
                            self.assertEqual(flags[destination], 2)
                            self.assertEqual(flags[80:83], b"\1\1\0")
                            self.assertEqual(extra, [1])
                            self.assertNotIn(b"GAME ERROR", output)

    def test_here_validates_the_draw_before_assignment_or_continuation(self):
        for version in (1, 2, 3):
            for profile in PROFILES:
                for rooms in (0, 1, 2, 3, 101, 255):
                    for indirect in (False, True):
                        with self.subTest(version=version, profile=profile,
                                          rooms=rooms, indirect=indirect):
                            setup = (51, 70, 38) if indirect else ()
                            data = bytearray(process_ddb([[
                                entry(*setup, 95 | (128 if indirect else 0),
                                      70 if indirect else 38, 51, 80, 1, 22),
                            ]], version=version))
                            data[4] = rooms
                            output, flags, _ = self.native(bytes(data), profile, clock_ticks=1)
                            valid = rooms > 2
                            self.assertEqual(b"GAME ERROR 1" in output, not valid)
                            self.assertEqual(flags[38], 2 if valid else 0)
                            self.assertEqual(flags[80], int(valid))

    def test_chance_resolves_operands_and_preserves_status_on_either_branch(self):
        # With a fixed MOS clock of one the first native draw is two.
        for version in (1, 2, 3):
            for profile in PROFILES:
                for percent in PERCENTAGES:
                    for indirect in (False, True):
                        for done in (False, True):
                            with self.subTest(version=version, profile=profile,
                                              percent=percent, indirect=indirect, done=done):
                                # Setup belongs in the caller so the child's prior
                                # ISDONE really is false unless its own action sets it.
                                prefix = (51, 89, 1) if done else ()
                                data = process_ddb([
                                    [entry(51, 255, percent, 75, 1, 51, 84, 1, 22)],
                                    [entry(*prefix, 10 | (128 if indirect else 0),
                                           255 if indirect else percent,
                                           114 if done else 115, 51, 80, 1, 22),
                                     entry(114 if done else 115, 51, 81, 1, 22)],
                                ], version=version)
                                _, flags, _ = self.native(data, profile)
                                self.assertEqual(flags[80:82],
                                                 bytes((percent >= 2, percent < 2)))
                                self.assertEqual(flags[84], 1)
                                self.assertEqual(flags[255], percent)

    def test_nested_processes_and_doall_keep_both_random_continuations(self):
        for version in (1, 2, 3):
            for profile in PROFILES:
                data = doall_ddb([
                    [entry(75, 1, 51, 83, 1, 22)],
                    [entry(85, 0, 75, 2, 49, 81, 1, 22)],
                    [entry(95, 90, 114, 10, 100, 75, 3, 49, 80, 1, 22)],
                    [entry(10, 0, 51, 84, 1), entry(115, 49, 82, 1, 22)],
                ], b"\0\0\0", version=version)
                output, flags, _ = self.native(data, profile)
                self.assertEqual(flags[80:85], b"\3\3\3\1\0")
                self.assertTrue(1 <= flags[90] <= 100)
                self.assertNotIn(b"GAME ERROR", output)
                if version == 2 and profile == "english":
                    original = run_original(data)
                    self.assertEqual(original.flags[80:85], flags[80:85])
                    self.assertTrue(1 <= original.flags[90] <= 100)

    def test_prompt_and_condacts_share_one_stream_without_reseeding(self):
        from tests.test_master128_system_messages import messages
        for profile in PROFILES:
            data = messages(process_ddb([[
                entry(95, 90, 73, 0, 22),
                entry(95, 91, 51, 42, 9, 73, 0, 22),
                entry(95, 92, 22),
            ]]), {**{i: f"P{i}".encode() for i in range(2, 6)}, 9: b"EXPLICIT"})
            output, _, _, _, flags, reads = run_interpreter(
                data, keys=b"GO\rGO\r", language_profile=profile,
                capture_flags=True, capture_clock_reads=True, clock_ticks=1,
            )
            # raw stream: 2 (RANDOM), 4 (prompt), 8 (RANDOM),
            # explicit prompt consumes nothing, then 16 (RANDOM).
            self.assertEqual(flags[90:93], b"\2\10\20")
            self.assertIn(b"P2\n\r> ", output)
            self.assertIn(b"EXPLICIT\n\r> ", output)
            self.assertEqual(reads, 1)

    def test_restart_and_ramload_do_not_rewind_private_random_state(self):
        for version in (1, 2, 3):
            for profile in PROFILES:
                data = process_ddb([[
                    entry(12, 80, 95, 92, 22),
                    entry(95, 90, 62, 95, 91, 63, 255, 95, 91,
                          51, 80, 1, 117),
                ]], version=version)
                _, flags, extra = self.native(data, profile, capture_clock_reads=True)
                self.assertEqual(flags[90:93], b"\2\10\20")
                self.assertEqual(extra, [1])

    def test_full_exit_reinitializes_stream_but_warm_restart_does_not(self):
        # Fixed clock gives the same first draw after a full game restart.
        for profile in PROFILES:
            data = with_vocabulary(process_ddb([[
                entry(95, 90, 73, 0, 22),
                entry(110, 1, verb=7),
                entry(95, 91, 22),
            ]]), [(b"GO", 7, 0), (b"STOP", 8, 0)])
            _, _, _, _, flags, reads = run_interpreter(
                data, keys=b"GO\rSTOP\r", capture_flags=True,
                capture_clock_reads=True, language_profile=profile,
            )
            self.assertEqual(flags[90:92], b"\2\10")
            self.assertEqual(reads, 2)


class OriginalRandomEvidenceTests(unittest.TestCase):
    def test_original_range_covers_every_percent_for_all_seed_low_bytes(self):
        data = process_ddb([[entry(95, 90, 114, 51, 80, 1, 22)]], version=2)
        values = []
        for seed in range(256):
            result = run_original(data, random_seed=seed)
            values.append(result.flags[90])
            self.assertEqual(result.flags[80], 1)
        self.assertEqual(set(values), set(range(1, 101)))

    def test_original_chance_includes_equal_boundary_and_preserves_status(self):
        for seed, draw in ((2, 1), (250, 99), (253, 100)):
            for percent in (*PERCENTAGES, draw - 1, draw, draw + 1):
                for indirect in (False, True):
                    for done in (False, True):
                        with self.subTest(seed=seed, percent=percent,
                                          indirect=indirect, done=done):
                            prefix = (51, 89, 1) if done else ()
                            data = process_ddb([
                                [entry(51, 255, percent, 75, 1, 51, 84, 1, 22)],
                                [entry(*prefix, 10 | (128 if indirect else 0),
                                       255 if indirect else percent,
                                       114 if done else 115, 51, 80, 1, 22),
                                 entry(114 if done else 115, 51, 81, 1, 22)],
                            ], version=2)
                            original = run_original(data, random_seed=seed)
                            self.assertEqual(original.flags[80:82],
                                             bytes((draw <= percent, draw > percent)))
                            self.assertEqual(original.flags[84], 1)

    def test_original_random_indirection_boundaries_and_sentence_matching(self):
        for destination in (0, 33, 34, 255, 70):
            for indirect in (False, True):
                setup = (51, 70, destination) if indirect else ()
                match = {33: {"verb": 1}, 34: {"noun": 1}}.get(destination, {})
                data = process_ddb([[
                    entry(*setup, 95 | (128 if indirect else 0),
                          70 if indirect else destination, 114, 51, 80, 1),
                    entry(51, 81, 1, 22, **match),
                    entry(51, 82, 1, 22),
                ]], version=2)
                original = run_original(data, random_seed=2)
                self.assertEqual(original.flags[destination], 1)
                self.assertEqual(original.flags[80:83], b"\1\1\0")

    def test_original_here_accepts_only_valid_room_values(self):
        for seed, draw in ((2, 1), (250, 99), (253, 100)):
            for rooms in (0, 1, draw, draw + 1, 255):
                for indirect in (False, True):
                    setup = (51, 70, 38) if indirect else ()
                    data = bytearray(process_ddb([[
                        entry(*setup, 95 | (128 if indirect else 0),
                              70 if indirect else 38, 51, 80, 1, 22),
                    ]], version=2))
                    data[4] = rooms
                    original = run_original(bytes(data), random_seed=seed, capture_error=True)
                    valid = draw < rooms
                    self.assertEqual(original.game_error, None if valid else 1)
                    self.assertEqual(original.flags[38], draw if valid else 0)
                    self.assertEqual(original.flags[80], int(valid))


if __name__ == "__main__":
    unittest.main()
