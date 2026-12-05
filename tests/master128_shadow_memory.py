"""Minimal ACCCON X mapping for the native CPU harness, not a MOS emulator."""


class ShadowMemory(list):
    def __init__(self):
        super().__init__([0] * 65536)
        self.shadow = bytearray(0x5000)
        self.on_write = None

    def __getitem__(self, address):
        if (isinstance(address, int) and 0x3000 <= address < 0x8000
                and list.__getitem__(self, 0xFE34) & 4):
            return self.shadow[address - 0x3000]
        return list.__getitem__(self, address)

    def __setitem__(self, address, value):
        if (isinstance(address, int) and 0x3000 <= address < 0x8000
                and list.__getitem__(self, 0xFE34) & 4):
            self.shadow[address - 0x3000] = value
            if self.on_write:
                self.on_write(address, value)
        else:
            list.__setitem__(self, address, value)
