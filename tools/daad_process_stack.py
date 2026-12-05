"""Host-side reference model for the DAAD process/DOALL runtime stack."""

from __future__ import annotations

from dataclasses import dataclass

MAX_PROCESS_CALLS = 10
PROCESS_FRAME_BYTES = 8
PROCESS_FRAME_CAPACITY = MAX_PROCESS_CALLS + 1  # Process 0 plus nested calls.
PROCESS_STACK_BYTES = PROCESS_FRAME_BYTES * PROCESS_FRAME_CAPACITY
NO_DOALL_OBJECT = 0xFF


class ProcessStackError(RuntimeError):
    """A DAAD process-stack runtime error."""

    def __init__(self, game_error: int, message: str) -> None:
        self.game_error = game_error
        super().__init__(f"Game Error {game_error}: {message}")


@dataclass
class ProcessFrame:
    """The exact eight-byte context saved for one active process."""

    process_number: int
    resume_offset: int = 0
    doall_next_object: int | None = None
    saved_noun1: int = 0xFF
    saved_adjective1: int = 0xFF
    process_succeeded: bool = True

    def to_bytes(self) -> bytes:
        """Encode the frame using the memory-budget document's byte layout."""
        values = (
            self.process_number,
            self.resume_offset & 0xFF,
            self.resume_offset >> 8,
            NO_DOALL_OBJECT if self.doall_next_object is None else self.doall_next_object,
            self.saved_noun1,
            self.saved_adjective1,
            int(self.doall_next_object is not None)
            | (int(self.process_succeeded) << 1),
            0,  # Reserved for future per-frame runtime state.
        )
        return bytes(values)


class ProcessStack:
    """Bounded process contexts with the manual's PROCESS and DOALL errors."""

    def __init__(self) -> None:
        self.frames = [ProcessFrame(process_number=0)]

    @property
    def process_depth(self) -> int:
        """Number of active PROCESS calls below Process 0."""
        return len(self.frames) - 1

    @property
    def current(self) -> ProcessFrame:
        return self.frames[-1]

    def call(self, process_number: int, resume_offset: int) -> None:
        """Enter a sub-process, or raise Game Error 3 before changing state."""
        if not 0 <= process_number <= 0xFF:
            raise ValueError("process number must fit in one byte")
        if not 0 <= resume_offset <= 0xFFFF:
            raise ValueError("resume offset must fit in two bytes")
        if self.process_depth >= MAX_PROCESS_CALLS:
            raise ProcessStackError(
                3, f"PROCESS nesting limit ({MAX_PROCESS_CALLS}) exceeded"
            )
        self.current.resume_offset = resume_offset
        self.frames.append(ProcessFrame(process_number=process_number))

    def return_from_process(self, succeeded: bool = True) -> tuple[int, bool]:
        """Return to the caller's saved continuation and process result."""
        if self.process_depth == 0:
            raise ValueError("Process 0 has no calling process")
        self.frames.pop()
        self.current.process_succeeded = succeeded
        return self.current.resume_offset, succeeded

    def start_doall(
        self, next_object: int, noun1: int, adjective1: int = 0xFF
    ) -> None:
        """Start the single permitted DOALL loop or raise Game Error 4."""
        if any(frame.doall_next_object is not None for frame in self.frames):
            raise ProcessStackError(4, "attempt to nest DOALL")
        if not 0 <= next_object < NO_DOALL_OBJECT:
            raise ValueError("DOALL object number must be in 0..254")
        if not 0 <= noun1 <= 0xFF or not 0 <= adjective1 <= 0xFF:
            raise ValueError("saved logical-sentence words must fit in one byte")
        self.current.doall_next_object = next_object
        self.current.saved_noun1 = noun1
        self.current.saved_adjective1 = adjective1

    def advance_doall(self, next_object: int | None) -> None:
        """Continue the active loop with its next object, or finish it."""
        if self.current.doall_next_object is None:
            raise ValueError("no DOALL loop is active in the current process")
        if next_object is not None and not 0 <= next_object < NO_DOALL_OBJECT:
            raise ValueError("DOALL object number must be in 0..254")
        self.current.doall_next_object = next_object

