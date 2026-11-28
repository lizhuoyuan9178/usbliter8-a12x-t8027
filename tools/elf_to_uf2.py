import sys
import struct
from elftools.elf.elffile import ELFFile

FAMILY_ID = 0xE48BFF59  # RP2350 ARM
UF2_MAGIC_START0 = 0x0A324655
UF2_MAGIC_START1 = 0x9E5D5157
UF2_MAGIC_END = 0x0AB16F30
UF2_FLAG_FAMILY_ID_PRESENT = 0x00002000
PAYLOAD_SIZE = 476  # 512-byte UF2 block: 32-byte header + 476 data + 4-byte magic


def load_segments(path):
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        segments = []
        for seg in elf.iter_segments():
            if seg['p_type'] != 'PT_LOAD':
                continue
            if seg['p_filesz'] == 0:
                continue
            data = seg.data()[:seg['p_filesz']]
            segments.append((seg['p_paddr'], data))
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
