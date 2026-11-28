import sys
import struct

FAMILY_ID = 0xE48BFF59  # RP2350 ARM
UF2_MAGIC_START0 = 0x0A324655
UF2_MAGIC_START1 = 0x9E5D5157
UF2_MAGIC_END = 0x0AB16F30
UF2_FLAG_FAMILY_ID_PRESENT = 0x00002000
PAYLOAD_SIZE = 476  # 512-byte UF2 block: 32-byte header + 476 data + 4-byte magic


def load_segments(path):
    """Load file-backed PT_LOAD segments from a little-endian ELF64 file.

    This deliberately uses only the standard library: CI kept failing because
    pyelftools was not installed on the runner, and the ELF format we consume
    is fixed (RP2350 ARM, ELF64 little-endian).
    """
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < 64:
        raise ValueError(f'{path}: file is too small to be an ELF64')
    if data[:4] != b'\x7fELF':
        raise ValueError(f'{path}: not an ELF file')
    is64 = data[4] == 2
    if data[4] not in (1, 2):
        raise ValueError(f'{path}: unsupported ELF class {data[4]}')
    if data[5] != 1:
        raise ValueError(f'{path}: expected little-endian ELF')
    if is64:
        e_phoff = struct.unpack_from('<Q', data, 32)[0]
        e_phentsize = struct.unpack_from('<H', data, 54)[0]
        e_phnum = struct.unpack_from('<H', data, 56)[0]
        min_phentsize = 56
        off_off, off_paddr, off_filesz = 8, 16, 32
        pack = '<Q'
    else:
        e_phoff = struct.unpack_from('<I', data, 28)[0]
        e_phentsize = struct.unpack_from('<H', data, 42)[0]
        e_phnum = struct.unpack_from('<H', data, 44)[0]
        min_phentsize = 32
        off_off, off_paddr, off_filesz = 4, 12, 16
        pack = '<I'
    if e_phentsize < min_phentsize:
        raise ValueError(f'{path}: unsupported program header size {e_phentsize}')
    if e_phoff + e_phentsize * e_phnum > len(data):
        raise ValueError(f'{path}: program header table is outside the file')
    segments = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type = struct.unpack_from('<I', data, off)[0]
        p_offset = struct.unpack_from(pack, data, off + off_off)[0]
        p_paddr = struct.unpack_from(pack, data, off + off_paddr)[0]
        p_filesz = struct.unpack_from(pack, data, off + off_filesz)[0]
        if p_type != 1 or p_filesz == 0:  # PT_LOAD
            continue
        if p_offset + p_filesz > len(data):
            raise ValueError(f'{path}: PT_LOAD segment {i} is outside the file')
        segments.append((p_paddr, data[p_offset:p_offset + p_filesz]))
    return segments


def merge_segments(segments):
    if not segments:
        return []
    segments.sort(key=lambda x: x[0])
    merged = []
    for addr, data in segments:
        if merged and addr <= merged[-1][0] + len(merged[-1][1]):
            prev_addr, prev_data = merged[-1]
            new_end = max(prev_addr + len(prev_data), addr + len(data))
            buf = bytearray(new_end - prev_addr)
            buf[:len(prev_data)] = prev_data
            buf[addr - prev_addr:addr - prev_addr + len(data)] = data
            merged[-1] = (prev_addr, bytes(buf))
        else:
            merged.append((addr, data))
    return merged


def main():
    if len(sys.argv) != 3:
        print('usage: elf_to_uf2.py <input.elf> <output.uf2>')
        sys.exit(2)

    segments = merge_segments(load_segments(sys.argv[1]))
    if not segments:
        print('no file-backed PT_LOAD segments found')
        sys.exit(1)

    chunks = []
    for addr, data in segments:
        for off in range(0, len(data), PAYLOAD_SIZE):
            payload = data[off:off + PAYLOAD_SIZE]
            if len(payload) < PAYLOAD_SIZE:
                payload += b'\xff' * (PAYLOAD_SIZE - len(payload))
            chunks.append((addr + off, payload))

    num_blocks = len(chunks)
    with open(sys.argv[2], 'wb') as f:
        for i, (addr, payload) in enumerate(chunks):
            f.write(struct.pack(
                '<IIIIIIII',
                UF2_MAGIC_START0, UF2_MAGIC_START1,
                UF2_FLAG_FAMILY_ID_PRESENT,
                addr, PAYLOAD_SIZE, i, num_blocks, FAMILY_ID,
            ))
            f.write(payload)
            f.write(struct.pack('<I', UF2_MAGIC_END))

    print(f'wrote {sys.argv[2]}: {num_blocks} blocks, {num_blocks * 512} bytes')
    print('segments:', ', '.join(f'{a:#x}+{len(d):#x}' for a, d in segments))


if __name__ == '__main__':
    main()
