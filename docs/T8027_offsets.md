# T8027 / A12X 偏移修改记录（Mac 侧）

更新时间：2026-11-27  
源码目录：`/Users/rt/Doubao/chats/2026-11-27/new-chat/a12x-tools/src/usbliter8-main`

## 2026-11-28 更新：ROM/反汇编已到 Mac

Windows `E:\a12x` 的 ROM 和反汇编已传到：

`/Users/rt/Doubao/chats/2026-11-27/new-chat/T8027_Windows_transfer`

ROM SHA-256：

| 文件 | SHA-256 |
|---|---|
| `t8027_4172.0.0.100.13.bin` | `eba21a87a0036e93a5f0065549efc0ac54e0207abc60742fe10e026e43fad8cf` |
| `t8027_4172.0.0.100.14.bin` | `223866855772be24ac57d4ac0033fd6f99012a2e94646b9e2094b3adee7a8baf` |
| `t8020_3865.0.0.4.7.bin` | `ac40b8e1ff399798a10d927913b426ae9cead81594ccfc534fa2fbe2a1262a43` |

关键核对：

- `descriptors_t8027.h` 仍是 A12 模板的衍生版本；其中 4 个堆链表指针字（偏移 0x18/0x98/0x118/0x1d8）已按 T8027 代码交叉引用改为 `0x19c011728`（A12 为 `0x19c011468`），其余字节仍未用真机堆 dump 验证。
- `analysis/t8027_usb_task.txt` 是 T8027 地址段真实反汇编，起始 `0x10000c2a0`。
- T8027 ROM 里能找到 USB config/interface 模板：`0x21c3c` 起 `09 04 00 00 00 fe 01 00 00`，`0x21c45` 起 `07 21 01 0a 00 00 08`。
- RW-only handler 已编到 **174 字节**，可以装进 188 字节保守窗口；资源头 `resources/handler_t8027_rw.h`，CMake 开关 `-DT8027_RW_ONLY=ON`。
- `T8027_RW_ONLY=ON` 固件已在云主机编出，UF2 为 `a12x-firmware/usbliter8-t8027-rw-only.uf2`（50,688 字节，99 块，SHA-256 `925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`）；虚拟 DFU 961 ACK 到达 `pwned=true`。

## 这次实际改了什么

| 文件 | 改动 | 状态 |
|---|---|---|
| `usb_req_handler/targets/t8027/offsets.h` | 新增 T8027 handler 目标常量 | 已写入 |
| `usbliter8ra1n-main/tools/dfu_probe.py` | 0x8027 的芯片名从错误的“Apple TV 4K 2G”改为 A12X/A12Z | 已修正 |
| `usbliter8ra1n-main/README.md` | A12X 支持状态从“offsets TBD”改为“offsets added; hardware unverified” | 已修正 |
| `src/usbliter8-main/exploit.c` | T8027 config / ROP / shellcode / `case 0x8027` 已在源码中 | 已核对，无需重复写 |
| `src/usbliter8-main/resources/handler_t8027.h` | 仍是旧 116B；未覆盖 | 默认固件使用；不要用 `--install` 误写 |

## T8027 exploit 关键偏移（已写入 `exploit.c`）

| 项目 | 值 |
|---|---|
| CPID | `0x8027` |
| 加载基址 | `0x100000000` |
| 运行时 SCTLR | `0x048D520D`（PAC 关闭） |
| 页表基址 | `0x19C000000` |
| `ov_start` | `0x19C02D60C` |
| `ov_size` | `0xB04` |
| `shc_base` | `0x19C018000` |
| `shc_start` | `0x19C0183EC` |
| `shc_size` | `0x400` |
| RP2350 delay | `10` |

### ROP / overwrite 帧

| 写入地址 | 值 | 作用 |
|---|---|---|
| `0x19c02cb18` | `0x100010684` | 新 LR（epilogue） |
| `0x19c02cb58` | `0x19C02CD00` | X19 帧 |
| `0x19c02cb68` | `0x100007C00` | 下一 LR：load W8 |
| `0x19c02cd00` | `0x19C018400` | store 的目标值 |
| `0x19c02cb78` | `0x239100b14` | X19：`DOEPDMA0` 寄存器地址 |
| `0x19c02cb88` | `0x100007A3C` | 下一 LR：store W8 |
| `0x19c02cba8` | `0x10000eCB8` | 下一 LR：load W0 |
| `0x19c02cb90` | `0x19c02cd00` | X20：delay 地址 |
| `0x19c02cd08` | `TASK_SLEEP_US`（`0x400000`） | delay 值 |
| `0x19c02cbd8` | `0x100003E78` | 下一 LR：BLR X19 |
| `0x19c02cbc8` | `0x10000A054` | X19：`task_sleep()` |
| `0x19c02cc28` | `0x100008FB4` | 下一 LR：escalate EL1 |
| `0x19c02cc00` | `0x19C034000` | X22 |
| `0x19c02cbf8` | `0x19C034000` | X23 |
| `0x19c02cbf0` | `0x100000200` | X24 |
| `0x19c02d400` | `ov_descriptors_t8027` | 恢复 descriptor 模板 |

## T8027 handler 常量（新增 `targets/t8027/offsets.h`）

| 宏 | 值 | 置信度 |
|---|---|---|
| `HANDLE_USB_REQ` | `0x10000EDEC` | 从 T8027 ROM 符号表提取 |
| `PLATFORM_DEMOTE` | `0x10000844C` | 从 T8027 ROM 符号表提取 |
| `PLATFORM_SET_REMOTE_BOOT` | `0x100006E9C` | 从 T8027 ROM 符号表提取 |
| `MAIN_TASK_STACK_LR` | `0x19C01DF08` | 与 T8020 同布局，推断 |
| `JUMP_AWAY` | `0x1000020A0` | 从 T8027 ROM 符号表提取 |

## 已验证的部分

本机使用当前 `handler.c` 编译：

```bash
cd usb_req_handler
TARGET=t8027 ./make_macos.sh
# -> build/handler_t8027.bin: 266 bytes
# -> SHA-256 e01a858f75d9d1a6ad25e5cd02dda267cee05e47d4a1fb59a627cacb79e971d0

./make_t8027_rw.sh
# -> build/handler_t8027_rw.bin: 174 bytes
# -> SHA-256 a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9
```

- 两个变体都编译成功，生成 `Mach-O 64-bit preload executable arm64`。
- 174B 版本可装进保守 188B 窗口；266B 版本只能用于 `0x19C018440` 实验迁移。
- `resources/handler_t8027.h` 仍是旧的 116B 版本（SHA-256 `e9bd476a1db16a142e396a68b7c20649ca692d7bc6fb59a26c2b2e85e90f0d85`），故意不被 `make_macos.sh` 覆盖。
- 这只能证明“编译侧尺寸/哈希”，不能证明这些地址在真机 SecureROM 上正确。

## 仍未完成 / 不要当成已解决

| 项目 | 现状 | 风险 |
|---|---|---|
| `descriptors_t8027` | A12 的 `0x200` 字节堆块模板 + T8027 指针修正 | **最大未验证点**；4 个堆链表指针已改为 `0x19c011728`，其余布局仍需真机 dump 确认 |
| `JUMP_STATE` | `0x19C01404A` 为推断值 | 错则 PWND 后跳转失败 |
| `MAIN_TASK_STACK_LR` | `0x19C01DF08` 与 T8020 相同，推断 | 错则 `CUSTOM_BOOT` 写错栈槽 |
| `handler_t8027` | 默认 resource 仍是 116B（仅 `CUSTOM_DEMOTE`/`CUSTOM_BOOT`）；`build/handler_t8027.bin` 是 266B 全功能，RW-only 是 174B | 默认固件没有读/写；要 dump 用 `-DT8027_RW_ONLY=ON` |
| `USB_DMA_DEST` | `0x239100B14` 是 `DOEPDMA0` 寄存器地址，不是 DMA 目标地址 | 不能把它当成“DMA 写到哪”的证据 |
| 准确 DMA | 需要 PWND 后读 `DOEPDMA0` / `DOEPTSIZ0`，或真机逻辑分析 | 模拟器只验证 host 发包，看不到 iPad 内部 DMA |
| T8027 SecureROM | Mac 上已有 `T8027_Windows_transfer/roms/t8027_4172.0.0.100.13.bin` 和 `.14.bin` | 静态分析只做了初步扫描，未逐条复核所有偏移 |

## 下一步建议（按优先级）

1. **descriptor 模板只做了有依据的指针修正**：`descriptors_t8027` 的 4 个堆链表指针按 T8027 代码改为 `0x19c011728`；没有真机 dump 前，不要改其余布局。
2. **PWND 后第一件事**：用扩展 handler 读 `0x239100B00`（`DOEPCTL0`）、`0x239100B10`（`DOEPTSIZ0`）、`0x239100B14`（`DOEPDMA0`），并在 OUT DONE 后回读，拿真实 DMA 指针。
3. **再 dump SecureROM**：确认 `HANDLE_USB_REQ`、`PLATFORM_DEMOTE`、`PLATFORM_SET_REMOTE_BOOT`、`JUMP_AWAY`、`MAIN_TASK_STACK_LR` 是否与当前常量一致。
4. **最后才动 descriptor / heap 模板**：用真实 dump 的 USB descriptor 和堆块布局确认/替换当前模板。

## 一句话结论

Mac 侧源码现在有完整的 T8027 exploit 偏移、可编译的 T8027 handler target，以及修正后的 CPID 映射；但 **T8027 仍然不是“已验证可用”**，`descriptors_t8027`（除已修正的 4 个指针外）和 `JUMP_STATE` 仍是推断，必须靠 RP2350 真机 PWND 后的 dump 来定稿。

## 本轮新增的 Mac 侧文件/校验

- `a12x-tools/src/usbliter8-main/usb_req_handler/targets/t8027/offsets.h`：新增。
- `a12x-tools/src/usbliter8-main/usb_req_handler/make_macos.sh`：不依赖 `vmacho` 的 handler 构建脚本。
- `a12x-tools/src/usbliter8-main/tools/macho_text.py`：从 Mach-O 的 `__TEXT,__text` 提取原始 handler 字节。
- `a12x-firmware/usbliter8-t8027-pico2.uf2`：旧保守 UF2，50,688 字节，99 个标准 512 字节块，family `0xE48BFF59`，SHA-256 `EF866F6B34B23DD7B303350E1CC91ED5D406ADC16FAB7B4A4B09F8907C7844EE`；未真机验证。
- `a12x-firmware/usbliter8-t8027-rw-only.uf2`：174B RW-only UF2，50,688 字节，99 块，SHA-256 `925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df`；虚拟 DFU 961 ACK 通过。
- `a12x-firmware/usbliter8.elf`：对应 ELF，676K。
- `a12x-firmware/exploit.c.linux`：Linux 侧同版本 `exploit.c`，与 Mac 侧 `src/usbliter8-main/exploit.c` 的 SHA-256 完全一致（`d6e03d8c...e9262d5f`）。

## 本机最终校验

```bash
cd a12x-tools/src/usbliter8-main/usb_req_handler
TARGET=t8027 ./make_macos.sh
# -> build/handler_t8027.bin: 266 bytes
# -> SHA-256 e01a858f75d9d1a6ad25e5cd02dda267cee05e47d4a1fb59a627cacb79e971d0

./make_t8027_rw.sh
# -> build/handler_t8027_rw.bin: 174 bytes
# -> SHA-256 a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9
```

`resources/handler_t8027.h` 是旧 116B 版本，未被覆盖；默认固件仍用它。`make_macos.sh --install` 会把当前 266B 写进该 header，**不要对默认固件执行**，除非你明确要启用全功能 handler + 实验窗口。
