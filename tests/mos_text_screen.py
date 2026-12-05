"""Bounded 40x32 MOS text cells, including VDU 28/31 and local scrolling."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ScreenCapture:
    rows: tuple[str, ...]
    cleared_frames: tuple[tuple[str, ...], ...]
    cursor: tuple[int, int]
    bounds: tuple[int, int, int, int]


class TextScreen:
    def __init__(self):
        self.rows = [[" "] * 40 for _ in range(32)]
        self.left, self.top, self.right, self.bottom = 0, 0, 39, 31
        self.row = self.column = 0
        self.cleared_frames = []

    def window(self, left, bottom, right, top):
        assert 0 <= left <= right < 40, (left, bottom, right, top)
        assert 0 <= top <= bottom < 32, (left, bottom, right, top)
        self.left, self.top, self.right, self.bottom = left, top, right, bottom
        self.column, self.row = left, top

    def position(self, column, row):
        assert 0 <= column <= self.right - self.left, column
        assert 0 <= row <= self.bottom - self.top, row
        self.column, self.row = self.left + column, self.top + row

    def _line_feed(self):
        if self.row < self.bottom:
            self.row += 1
        else:
            for row in range(self.top, self.bottom):
                self.rows[row][self.left:self.right + 1] = self.rows[row + 1][self.left:self.right + 1]
            self.rows[self.bottom][self.left:self.right + 1] = [" "] * (self.right - self.left + 1)

    def write(self, value):
        if value == 12:
            self.cleared_frames.append(self.snapshot())
            for row in range(self.top, self.bottom + 1):
                self.rows[row][self.left:self.right + 1] = [" "] * (self.right - self.left + 1)
            self.column, self.row = self.left, self.top
        elif value == 10:
            self._line_feed()
        elif value == 13:
            self.column = self.left
        elif value == 8:
            self.column = max(self.left, self.column - 1)
        elif value == 127:
            if self.column > self.left:
                self.column -= 1
            elif self.row > self.top:
                self.row -= 1
                self.column = self.right
            else:
                return
            self.rows[self.row][self.column] = " "
        elif 32 <= value <= 255:
            self.rows[self.row][self.column] = chr(value)
            self.column += 1
            if self.column > self.right:
                self.column = self.left
                self._line_feed()

    def snapshot(self):
        rows = ["".join(row).rstrip() for row in self.rows]
        end = max(self.row + 1, max((i + 1 for i, row in enumerate(rows) if row), default=1))
        return tuple(rows[:end])

    def newline(self):
        self.write(10)
        self.write(13)

    def capture(self):
        return ScreenCapture(self.snapshot(), tuple(self.cleared_frames),
                             (self.column - self.left, self.row - self.top),
                             (self.left, self.top, self.right, self.bottom))
