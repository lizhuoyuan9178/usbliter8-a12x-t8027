# T8027 handler：CUSTOM_TEST / CUSTOM_READ / CUSTOM_WRITE

## 1. 改动

文件：`usb_req_handler/handler.c`

新增枚举：

```c
CUSTOM_TEST  = 10,
CUSTOM_READ  = 11,
CUSTOM_WRITE = 12
```

新增地址宏：

```c
#define T8027_ADDR_HIGH 0x100000000ULL
```

T8027 的 SecureROM 和 SRAM 高 16 位都是 `1`（`0x1_00000000`、`0x1_9C000000`），所以读写原语不用保存 64 位高位状态：

- `CUSTOM_TEST`（IN，bRequest=10）：返回 `__TEXT,__text` 里的 9 字节 `"usbliter8"`。
- `CUSTOM_READ`（IN，bRequest=11）：`addr = 0x100000000 | (wValue << 16) | wIndex`，直接把 `*io_buffer` 指向该地址，返回 `wLength`。不经过 handler 自己的 bounce buffer。
- `CUSTOM_WRITE`（OUT，bRequest=12）：同样编码地址；`wValue=0xFFFF && wIndex=0xFFFF` 是 usbliter8ctl 先发的高位 setter，直接忽略；其他情况逐字节拷贝。
- `CUSTOM_DEMOTE=7`、`CUSTOM_BOOT=8` 保持原逻辑；未知请求回退 `orig_handle_usb_req`。

## 2. 编译

Mac（只编 handler）：

```bash
cd a12x-tools/src/usbliter8-main/usb_req_handler
TARGET=t8027 ./make_macos.sh
```

产物：`build/handler_t8027.bin`，**266 字节（0x10A）**，SHA-256：

```
e01a858f75d9d1a6ad25e5cd02dda267cee05e47d4a1fb59a627cacb79e971d0
```

另外新增了一个 **RW-only 变体**，只保留 `CUSTOM_TEST / CUSTOM_READ / CUSTOM_WRITE`，去掉 `CUSTOM_DEMOTE / CUSTOM_BOOT`：

```bash
cd a12x-tools/src/usbliter8-main/usb_req_handler
./make_t8027_rw.sh
```

产物：`build/handler_t8027_rw.bin`，**174 字节**，SHA-256：

```
a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9
```

对应资源头：`resources/handler_t8027_rw.h`。174 字节可以装进保守的 188 字节窗口，所以**做 PWND 后的读/写不需要再动 `shc_start`**。默认固件仍使用旧的 116 字节 `handler_t8027.h`；要启用 RW-only 变体，CMake 加 `-DT8027_RW_ONLY=ON`。

### 2026-11-28 构建验证

Mac 源码已打包到云主机，用 `arm-none-eabi-gcc 10.3.1` 编出 `T8027_RW_ONLY=ON` 固件：

- ELF：692,332 字节，SHA-256 `f23db004178208e70456826a3a12ae679e1fe53b0bbeda3dd3beaed076d00c0b`
- UF2：`a12x-firmware/usbliter8-t8027-rw-only.uf2`，50,688 字节，99 块，SHA-256 `925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`
- 174 字节 handler 在 ELF 偏移 `25889` 起逐字节存在
- 虚拟 DFU：`EXPECTED_ACKS=961`，`pwned=true`，`pwnedAt=356748181`，6 个 SETUP

注意：虚拟模型只模拟 RP2350 主机侧，不模拟 T8027 目标 CPU；`CUSTOM_TEST/CUSTOM_READ/CUSTOM_WRITE` 仍未实际执行。

## 3. 尺寸问题（关键）

T8027 原窗口：

- `shc_base = 0x19C018000`
- `shc_start = 0x19C0183EC`
- `shellcode_t8027 = 0x330`（816 字节）
- handler 必须放在 `shc_base + 0x330` 之后、且目标地址要低于 `shc_start`（否则 `SET32` 的 `start - addr` 映射会下溢）

所以原窗口最大 handler：

```
0x19C0183EC - (0x19C018000 + 0x330) = 0xBC = 188 字节
```

266 字节直接装会越过 `0x3EC`，**不能写进保守 UF2**。但 174 字节的 RW-only 变体可以装进 188 字节窗口；如果以后要让同一个 handler 同时带 `CUSTOM_DEMOTE/CUSTOM_BOOT`，再考虑下面的实验迁移。当前 `resources/handler_t8027.h` 仍是旧 116 字节 handler，`usbliter8-t8027-pico2.uf2` 仍是旧版。`resources/handler_t8027_rw.h` 是 174 字节 RW-only 版；对应已编好的保守 UF2 是 `a12x-firmware/usbliter8-t8027-rw-only.uf2`。

## 4. 实验性迁移（已编译、已模拟）

为了验证 266 字节 handler 的完整发送路径，实验固件把窗口后移：

| 参数 | 原值 | 实验值 |
|---|---|---|
| `shc_start` | `0x19C0183EC` | `0x19C018440` |
| `shc_size` | `0x400` | `0x440` |
| shellcode buffer | `0x400/4` | `0x440/4` |

handler 位于 `0x330..0x43A`，落在 `0x440` 前；`SET32` 的 `target < start` 仍成立。实验 UF2：

- `usbliter8-t8027-rw-exp.uf2`
- 51,200 字节，100 个 UF2 块
- SHA-256：`d49a25a28977f73870c7680755610d806ac03b532786d9051df960c1608213a2`
- 模拟器：977 ACK（705 overwrite + 272 shellcode），6 个 SETUP，PWND 重识别成功

**风险：** `0x19C018440..0x19C018880` 是 DMA 目标范围，真实 SRAM 中是否安全未验证；不要拿它做第一次 PWND。第一次先用旧 116 字节固件确认能 PWND，再换实验固件做小范围 `CUSTOM_TEST`/`CUSTOM_READ`。

> 这节只针对 266 字节的**全功能 handler**。174 字节的 RW-only 变体不需要后移窗口，直接用保守 `shc_start=0x19C0183EC` 即可。

## 5. 建议的实机顺序

1. 旧 `usbliter8-t8027-pico2.uf2` → 正常 DFU → PWND，确认串口 `PWND:[usbliter8]`。
2. 用 `build_t8027_rw.sh` 编 RW-only 固件（`-DT8027_RW_ONLY=ON`），烧进 RP2350；iPad 重新进 DFU，再跑一次 PWND。
3. `python3 tools/usbliter8rw.py test`，应返回 9 字节 `usbliter8`；脚本在 `a12x-tools/src/usbliter8-main/tools/usbliter8rw.py`，需要 `python3 -m pip install pyusb`。
4. `python3 tools/usbliter8rw.py read 0x100000000 0x40` 小范围读 SecureROM；如果返回非全 0/非全 FF，说明 `CUSTOM_READ` 可用。
5. 读 `0x10000EDEC` 附近，和 `T8027_offsets.md` 对照；确认原 handler 指令匹配。
6. 最后再测试 `CUSTOM_WRITE`（先写 SRAM 可回滚地址，不要先写 SecureROM 代码段），例如 `python3 tools/usbliter8rw.py write 0x19C02D600 test.bin`。
7. `CUSTOM_DEMOTE`/`CUSTOM_BOOT` 不在 RW-only handler 里；要验这两条，换回旧 116B 或 266B 全功能实验固件，等 ROM dump 完成、偏移核对后再碰。

## 6. 仍未验证

- `0x19C018440` 新窗口在真实 T8027 SRAM 的占用；
- `descriptors_t8027` 仍是 A12 512 字节模板衍生版；4 个堆链表指针已改为 T8027 的 `0x19c011728`，其余布局未验证；
- `JUMP_STATE`、`MAIN_TASK_STACK_LR` 是推断值；
- `CUSTOM_READ` 直接指针返回是否会被 USB 栈的拷贝路径接受（模拟器不做真实 DMA）；
- `tools/usbliter8rw.py` 只做了 fake-device 协议编码测试，未接真机。
