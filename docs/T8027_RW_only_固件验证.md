# T8027 RW-only 固件构建与虚拟 DFU 验证

日期：2026-11-28
构建机：云主机 Ubuntu 22.04 / `arm-none-eabi-gcc 10.3.1`
源码：`/home/user/usbliter8-main-rw-only/usbliter8-main`（由 Mac 修改版打包上传）

## 1. 结论

- `T8027_RW_ONLY=ON` 固件已成功编译，174 字节 handler 确实被链接进 ELF。
- 生成的 UF2 为 99 块 / 50,688 字节，family `0xE48BFF59`，和保守固件同尺寸。
- 虚拟 DFU 在 `EXPECTED_ACKS=961` 时到达 `pwned=true`，说明 RP2350 侧 PIO USB 主机、DFU 枚举、957/961 个 4 字节 ACK 的覆盖流程没有因为 handler 变短而回归。
- 这**只验证 RP2350 固件侧**；虚拟模型不模拟 T8027 目标 CPU，所以 `CUSTOM_TEST/CUSTOM_READ/CUSTOM_WRITE` 仍未执行过，真机 PWND 仍未验证。

## 2. 构建命令

```bash
cmake -S usbliter8-main -B usbliter8-main-rw-only-build \
  -DPICO_BOARD=pico2 \
  -DPICO_SDK_PATH=/home/user/pico-sdk \
  -DT8027_RW_ONLY=ON \
  -DCMAKE_BUILD_TYPE=MinSizeRel
cmake --build usbliter8-main-rw-only-build -j$(nproc)
python3 usbliter8-main/tools/elf_to_uf2.py \
  usbliter8-main-rw-only-build/usbliter8.elf \
  usbliter8-t8027-rw-only.uf2
```

构建结果：

- `usbliter8.elf`：692,332 字节，SHA-256 `f23db004178208e70456826a3a12ae679e1fe53b0bbeda3dd3beaed076d00c0b`
- `text=53172`，`data=0`，`bss=41572`
- `handler_t8027_rw` 的 174 字节在 ELF 中从偏移 `25889` 开始逐字节存在。
- `usbliter8` 字符串在 ELF 偏移 `24916`。
- UF2：`usbliter8-t8027-rw-only.uf2`，50,688 字节，99 块，SHA-256 `925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`

## 3. 虚拟 DFU 结果

命令：

```bash
cd /home/user/rp2350js
EXPECTED_ACKS=961 npx tsx demo/t8027_virtual_dfu.ts \
  /home/user/usbliter8-t8027-rw-only.uf2 329000000 140000000
```

结果：

- `pwned=true`
- `pwnedAt=356748181` cycles
- `crazyAcks=961`
- `packets=2846`
- `setupRequests=6`
- 最后 PID 序列 `a5,a5,a5,a5`
- 标准请求：设备描述符、字符串 3（2 字节）、字符串 3（0x40/0x36 字节）；重复枚举后稳定。

对比之前 266 字节全功能 handler 的虚拟 DFU：977 ACK、`pwned=true`。这次 174 字节 RW-only 是 961 ACK，符合 `shc_size=0x400` 的预期。

## 4. 构建产物

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `usbliter8.elf` | 692,332 | `f23db004...6d00c0b` |
| `usbliter8-t8027-rw-only.uf2` | 50,688 | `925bbc12...22db0df` |

默认 116 字节 handler 的回归构建也成功：

- `usbliter8-main-default-build/usbliter8.elf`，SHA-256 `20840239b68da41427db00e0fcb0a358e3e2ea64d4f80f2ccf5aeda90c6a01dd`

## 5. RW-only 客户端

新增 `a12x-tools/src/usbliter8-main/tools/usbliter8rw.py`，不依赖 `usbliter8ctl`：

```bash
python3 tools/usbliter8rw.py info
python3 tools/usbliter8rw.py test
python3 tools/usbliter8rw.py read 0x100000000 0x40
python3 tools/usbliter8rw.py read 0x100000000 0x1000 -o rom_head.bin
python3 tools/usbliter8rw.py write 0x19C02D600 test.bin
```

已用 fake USB device 做协议编码自测：

- `read 0x100000000 0x80` → 两个 `0xC1/0x0B` 请求，`wValue=0x0000`、`wIndex=0x0000` 和 `0x0040`
- `write 0x19C02D600` → 先发 `0xFFFF/0xFFFF` setter，再按 64 字节分块，`wValue=0x9C02`、`wIndex=0xD600/0xD640/0xD680`
- 未接真机；`pyusb` 需要单独安装（`python3 -m pip install pyusb`）

## 6. 仍未验证 / 不要当成已解决

1. 虚拟模型不模拟 T8027 CPU，handler 的 `CUSTOM_TEST/CUSTOM_READ/CUSTOM_WRITE` 没有真正执行。
2. `descriptors_t8027` 仍是 A12/T8020 的 512 字节模板衍生版；4 个堆链表指针已改为 T8027 的 `0x19c011728`，其余布局没有从 T8027 真机或 ROM 重建。
3. `JUMP_STATE=0x19C01404A`、`MAIN_TASK_STACK_LR=0x19C01DF08` 仍是推断值。
4. `DART` 在 T8027 SecureROM 里是否 bypass 未验证；如果不是，usbliter8 在 A12X 上不成立。
5. 真机 USB 电气时序、`delay=10`、SRAM 窗口、DFU 枚举全部未验证。
6. iPad 仍在修，RP2350 仍在途；没有真机可测。

## 7. 上板后的顺序

1. 先烧 `usbliter8-t8027-rw-only.uf2` 到 Pico2（BOOTSEL 拖盘）。
2. 按官方接线接 iPad 的 D+/D-、GND、VBUS；`pico2` 板配置是 `PIO_USB_DP_PIN_DEFAULT=12`，即 **GP12=D+、GP13=D-**（以实际板子丝印/`boards/pico2.cmake` 为准）。
3. iPad 进 DFU：顶部电源键 + 音量减，不要用坏掉的音量加。
4. Mac 上跑 DFU/PWND watcher，观察 serial 是否出现 `CPID:8027 PWND:[usbliter8]`。
5. 如果 PWND 成功，先只做 `CUSTOM_TEST`，确认 handler 活着；再做 `CUSTOM_READ` 读 ROM/SRAM；最后才碰 `CUSTOM_WRITE`。
6. 第一次不要用 `0x19C018440` 实验迁移版；先用这个 174B 保守窗口版本。

## 8. 备注

- 174B handler 丢掉了 `CUSTOM_DEMOTE` 和 `CUSTOM_BOOT`，所以不能用 `usbliter8ctl boot/demote`。它只适合 PWND + 读/写验证。
- 266B 全功能 handler 仍超过 188B 保守窗口；只有实验迁移版能装。
- `usbliter8ctl` 目前只有 `boot`/`demote` 子命令；RW-only 用的客户端已补在 `a12x-tools/src/usbliter8-main/tools/usbliter8rw.py`（`info/test/read/write`），但未接真机验证，且本机 Python 需要 `pyusb`。
