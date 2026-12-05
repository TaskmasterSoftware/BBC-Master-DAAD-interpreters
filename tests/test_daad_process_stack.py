from __future__ import annotations

import unittest

from tools.daad_process_stack import (
    MAX_PROCESS_CALLS,
    PROCESS_FRAME_BYTES,
    PROCESS_STACK_BYTES,
    ProcessStack,
    ProcessStackError,
)


class ProcessStackTests(unittest.TestCase):
    def test_frame_layout_and_reserved_capacity_match_the_memory_budget(self) -> None:
        stack = ProcessStack()
        self.assertEqual(PROCESS_FRAME_BYTES, 8)
        self.assertEqual(PROCESS_STACK_BYTES, 88)
        self.assertEqual(len(stack.current.to_bytes()), PROCESS_FRAME_BYTES)
        self.assertEqual(stack.current.to_bytes(), bytes((0, 0, 0, 0xFF, 0xFF, 0xFF, 2, 0)))

    def test_tenth_nested_call_succeeds_and_eleventh_fails_without_mutation(self) -> None:
        stack = ProcessStack()
        for depth in range(1, MAX_PROCESS_CALLS + 1):
            stack.call(depth, 0x1000 + depth)

        self.assertEqual(stack.process_depth, MAX_PROCESS_CALLS)
        before = [frame.to_bytes() for frame in stack.frames]
        with self.assertRaisesRegex(ProcessStackError, "Game Error 3"):
            stack.call(11, 0x2222)

        self.assertEqual([frame.to_bytes() for frame in stack.frames], before)
        self.assertEqual(stack.process_depth, MAX_PROCESS_CALLS)

    def test_process_return_restores_caller_continuation_and_doall_state(self) -> None:
        stack = ProcessStack()
        stack.start_doall(next_object=4, noun1=12, adjective1=7)
        stack.call(2, 0x3456)

        resume_offset, succeeded = stack.return_from_process(succeeded=False)
        self.assertEqual((resume_offset, succeeded), (0x3456, False))
        self.assertEqual(stack.current.doall_next_object, 4)
        self.assertEqual((stack.current.saved_noun1, stack.current.saved_adjective1), (12, 7))
        self.assertFalse(stack.current.process_succeeded)
        self.assertEqual(len(stack.current.to_bytes()), PROCESS_FRAME_BYTES)

    def test_nested_doall_reports_game_error_four_without_clobbering_parent(self) -> None:
        stack = ProcessStack()
        stack.start_doall(next_object=3, noun1=9)
        stack.call(1, 0x2000)
        before = [frame.to_bytes() for frame in stack.frames]

        with self.assertRaisesRegex(ProcessStackError, "Game Error 4"):
            stack.start_doall(next_object=8, noun1=10)

        self.assertEqual([frame.to_bytes() for frame in stack.frames], before)
        stack.return_from_process()
        stack.advance_doall(2)
        self.assertEqual(stack.current.doall_next_object, 2)
        stack.advance_doall(None)
        self.assertIsNone(stack.current.doall_next_object)


if __name__ == "__main__":
    unittest.main()
