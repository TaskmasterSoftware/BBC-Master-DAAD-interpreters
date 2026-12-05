"""Execute native pen selection and palette changes with MOS VDU stubs."""
import unittest

from tools.bdg import CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from tests.test_master128_interpreter import ROOT, run_interpreter
from tests.test_master128_process_loop import entry, process_ddb


def graphics_bundle(*pictures):
    return build_bundle(pictures, (Font(0, 6, bytes(2048)),), 0)


class TextColourTests(unittest.TestCase):
    def test_startup_defaults_without_a_picture(self):
        for profile in ("english", "spanish"):
            output, _, _, _, video = run_interpreter(
                process_ddb([[entry(22)]]), language_profile=profile,
                capture_video=True,
            )
            self.assertEqual(output.count(bytes((22, 129))), 1)
            self.assertEqual(video.palette, (0, 7, 3, 4))
            self.assertEqual((video.text_ink, video.text_paper), (1, 0))

    def test_all_byte_values_wrap_for_direct_and_indirected_operands(self):
        for version in (1, 2, 3):
            for profile in ("english", "spanish"):
                for indirect in (False, True):
                    with self.subTest(version=version, profile=profile, indirect=indirect):
                        stream = [81, 2]  # Colour enumeration, not a paging test.
                        for value in range(256):
                            if indirect:
                                stream.extend((51, 180, value, 51, 181, 255-value,
                                               194, 180, 193, 181))
                            else:
                                stream.extend((66, value, 65, 255-value))
                            stream.extend((77, 0))
                        stream.append(22)
                        data = process_ddb([[entry(*stream)]], version=version)
                        output, _, _, _, video = run_interpreter(
                            data, language_profile=profile, capture_video=True,
                        )
                        self.assertNotIn(b"ERROR", output)
                        writes = [w for w in video.text_writes if w[0] == ord("M")]
                        self.assertEqual(
                            writes,
                            [(ord("M"), value % 4, (255-value) % 4)
                             for value in range(256)],
                        )
                        self.assertEqual(len(video.palette_frames), 1)
                        self.assertEqual(video.palette, (0, 7, 3, 4))

    def test_paper_changes_only_future_clears_and_keeps_ink(self):
        data = process_ddb([[entry(66, 2, 65, 5, 29, 65, 6, 22)]])
        _, _, _, _, pixels, video = run_interpreter(
            data, capture_graphics=True, capture_video=True,
        )
        self.assertEqual(set(pixels), {1})
        self.assertEqual((video.text_ink, video.text_paper), (2, 2))

    def test_picture_palettes_recolour_old_pixels_without_resetting_text_pens(self):
        pictures = graphics_bundle(
            Entry(0, 0, CommandStreamBuilder().set_ink(2).plot_abs(0, 0).finish(),
                  palette=(4, 7, 1, 2), initial_ink=3, initial_paper=1),
            Entry(1, 0, CommandStreamBuilder().finish(),
                  palette=(0, 4, 3, 7), initial_ink=0, initial_paper=3,
                  height=15),
        )
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                data = process_ddb([[entry(
                    66, 2, 65, 1, 77, 0,
                    84, 0, 28, 0, 77, 0,
                    84, 1, 28, 0, 77, 0, 22,
                )]])
                output, _, _, _, pixels, video = run_interpreter(
                    data, graphics=pictures, language_profile=profile,
                    capture_graphics=True, capture_video=True,
                )
                self.assertEqual(output.count(bytes((22, 129))), 1)
                self.assertEqual(video.palette, (0, 4, 3, 7))
                self.assertEqual((video.text_ink, video.text_paper), (2, 1))
                self.assertEqual(pixels[0], 2)
                first, second = video.palette_frames[1:]
                self.assertEqual(first[0][second[1][0]], 1)   # Red.
                self.assertEqual(second[0][second[1][0]], 3)  # Yellow, same pixel.
                self.assertEqual(first[1][0], 0)  # Installed before first drawing.
                # The second palette sees pen 2 from the first picture.
                self.assertEqual(second[1][0], 2)
                self.assertTrue(all(w[1:] == (2, 1) for w in video.text_writes))

    def test_picture_selection_alone_does_not_install_a_palette(self):
        data = process_ddb([[entry(84, 0, 22)]])
        _, _, _, _, video = run_interpreter(
            data, graphics=graphics_bundle(Entry(0, 0, b"\0", palette=(4, 7, 1, 2))),
            capture_video=True,
        )
        self.assertEqual(video.palette, (0, 7, 3, 4))
        self.assertEqual(len(video.palette_frames), 1)

    def test_full_exit_restores_defaults_but_restart_retains_selected_pens(self):
        # EXIT resets Flag 10; use the subsequent input to prevent another EXIT.
        for opcode, arguments, expected in (
            (110, (1,), (1, 0)),
            (117, (), (2, 3)),
        ):
            data = process_ddb([[
                entry(73, 0, 22),
                entry(66, 2, 65, 3, opcode, *arguments, verb=7),
                entry(22),
            ]])
            # The first GO invokes reset, Escape then returns from the next PARSE.
            _, _, _, _, video = run_interpreter(
                data, keys=b"GO\r\x1b", capture_video=True,
            )
            self.assertEqual((video.text_ink, video.text_paper), expected)

    def test_existing_explicit_picture_palette_and_drawing_pens_are_preserved(self):
        picture = Entry(0, 0, b"\0", palette=(0, 1, 2, 7),
                        initial_ink=3, initial_paper=2)
        parsed = validate_bytes(graphics_bundle(picture)).entries[0]
        self.assertEqual(parsed, picture)

    def test_maroland_startup_reaches_game_and_access_code_prompts(self):
        for name in ("maroland1_1796229359877", "maroland2_1796229359879"):
            data = (ROOT / "attached_assets" / name).read_bytes()
            output, _, _, _, video = run_interpreter(
                data, language_profile="spanish", split_at=0x3F00,
                keys=b"\0"*64+b"\x1b"*8, capture_video=True,
            )
            self.assertNotIn(b"UNSUPPORTED CONDACT 42", output)
            self.assertNotIn(b"BAD DDB", output)
            self.assertNotIn(b"UNSUPPORTED CONDACT", output)
            self.assertIn(b"> ", output)
            expected = b"calle de Goil" if "maroland1" in name else b"clave de acceso"
            self.assertIn(expected, output)
            self.assertEqual(video.palette, (0, 7, 3, 4))
