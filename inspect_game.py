from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).with_name("tools")))
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
import pefile


class Image:
    def __init__(self, filename):
        self.pe = pefile.PE(str(filename), fast_load=True)
        self.data = self.pe.get_memory_mapped_image()
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.code = self.pe.sections[0]
        self.code_start = self.base + self.code.VirtualAddress
        self.code_end = self.code_start + self.code.SizeOfRawData
        self.engine = Cs(CS_ARCH_X86, CS_MODE_32)

    def read(self, address, size):
        offset = address - self.base
        return self.data[offset:offset + size]

    def numb(self, address):
        return struct.unpack("<I", self.read(address, 4))[0]

    def matches(self, needle):
        return (self.base + match.start() for match in re.finditer(re.escape(needle), self.data))

    def refs(self, address):
        return self.matches(struct.pack("<I", address))

    def vtables(self, classname):
        for name in self.matches(b".?AV" + classname.encode() + b"@@\0"):
            for field in self.refs(name - 8):
                locator = field - 12
                if self.numb(locator) != 0:
                    continue
                for xref in self.refs(locator):
                    if xref % 4 == 0 and self.in_code(self.numb(xref + 4)):
                        yield xref + 4

    def in_code(self, address):
        return self.code_start <= address < self.code_end

    def dis(self, address, size=50):
        return list(self.engine.disasm(self.read(address, size), address))

    def show(self, address, size=70):
        for ins in self.dis(address, size):
            print(f"    {ins.address:08X}  {ins.mnemonic:9s} {ins.op_str}")


def main():
    original = Path(r"C:\Users\Admin\Downloads\infinity-restored-mp-main\RMPDI1GE_1.0\DisneyInfinity1.exe")
    for filename in [original, Path("DisneyInfinity2.exe")]:
        image = Image(filename)
        print(filename.name, hex(image.code_start),hex(image.code_end))
        for name, count, start in [("GameStandAloneLoop", 16, 37), ("GamePlayers", 24, 0), ("WindowsSystemInputDriver", 28, 0), ("VirtualReaderSystem", 8, 0)]:
            for table in image.vtables(name):
                print(name, f"{table:X}", [f"{i * 4:02X}={image.numb(table + i * 4):X}" for i in range(start, start + count)])
                if name == "GameStandAloneLoop":
                    for i in range(0xA8, 0xC4, 4):
                        address = image.numb(table + i)
                        if image.in_code(address):
                            print(f"  slot {i:X}")
                            image.show(address, 22)
        for name in ["d_numLocalPlayers", "Players_NumLocalPlayers", "Players_GetLocalPlayers", "SecondPlayerClose", "EnableDropIn", "DisableDropIn", "splitScreenHorizontal", "LocalPlayerIndex", "SetForceSinglePlayerMode", "d_forceSinglePlayer"]:
            for address in image.matches(name.encode() + b"\0"):
                refs = list(image.refs(address))
                if refs:
                    print(f"  {name} {address:X} {[f'{x:X}' for x in refs[:16]]}")
                    if filename.name == "DisneyInfinity2.exe" and name in ["d_numLocalPlayers", "EnableDropIn", "DisableDropIn", "splitScreenHorizontal"]:
                        for ref in refs[:3]:
                            if image.in_code(ref) and image.read(ref - 1, 1) == b"\x68":
                                image.show(ref - 1)


if __name__ == "__main__":
    main()
