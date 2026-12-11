# 烽火 HG5382A（华邦 W29N02KV）刷机变砖复原实录

> 一次完整的踩坑记录：从「刷完免拆工具后全灯灭」到「断电自启动正常进 OpenWrt/PonWrt」。
> 适用同 PCB 的 HG5582A，以及其他用 **Winbond W29N02KVSIAF** 颗粒的 AN7581 机型。

## TL;DR

| 项目 | 内容 |
|---|---|
| 症状 | 刷完引导后重启全灯灭；或串口报 `Stored BL31 + U-Boot FIP failed (2)` / `ERROR: LZMA: res 2` |
| 根因 | 原厂系统整片 NAND 按 **8bit ECC** 编码读写；uboot-an758x v2026.07-3 起按芯片 ONFI 标称改成 **4bit/544B**，读出来全是不可纠错块 |
| 关键结论 | **只换 fip 文件永远修不好**，必须整片重建，让 8bit/4bit 两种编码不混用 |
| 解法 | XMODEM 送原厂 FIP 进 U-Boot → Web 界面：重建 UBI → 刷 BL2 → 刷 FIP → 恢复 factory → 刷 sysupgrade → 启动 |

## 适用机型

- **烽火 HG5382A**：Airoha AN7581（换皮 FSL61167D），512MB DDR4，256MB NAND（W29N02KVSIAF），无 WiFi、无电话口，2.5G×1
- **烽火 HG5582A**：同主板，多一个电话口
- 其他 AN7581 方案且使用 **W29N02KV** 颗粒的机型可参考

> 判断方法：进原厂 telnet 后 `cat /proc/mtd` 看 NAND 型号，或看 BL2 启动日志里的 `Parallel NAND: W29N02KVSIAF`。
> 如果是华邦颗粒，**不要**直接用普通版 `uboot-an758x` 的引导文件。

## 症状

### 现象一：全灯灭、无法进 U-Boot 网页

用 `AN758x stock2ubi` 免拆工具刷入 `preloader.bin` + `bl31-u-boot.fip` 后，页面提示写入和回读校验都成功，但重启后：

- 所有指示灯全灭
- 电脑能检测到网线物理链路（设备断电时会显示"网络电缆被拔出"）
- 无法获取 DHCP，手动设 `192.168.0.2/24` 也 ping 不通 `192.168.0.1`
- 按 Reset 上电仍进不去恢复页

### 现象二：串口能看到 `LZMA: res 2`

接 TTL（115200 8N1）抓到的启动链：

```
NOTICE:  BL21: v2.10.0 (release):v2026.07-4
...DRAM 初始化...
NOTICE:  BL22: v2.10.0 (release):v2026.07-4
NOTICE:  BL23: v2.10.0 (release):v2026.07-4
NOTICE:  Parallel NAND: W29N02KVSIAF, ID ef:da:069510, page 2048, erase 131072, ECC4/512
NOTICE:  UBI: attached by fastmap 255MB 2047 blocks
NOTICE:  UBI: Volume fip (Id #0) size is 414339 bytes

ERROR:   LZMA: res 2 state 0
ERROR:   Failed to decompress image (err=2)
ERROR:   BL2: Failure in post image load handling (2)
ERROR:   Stored BL31 + U-Boot FIP failed (2)

Press x to load BL31 + U-Boot FIP via XMODEM
```

## 根因

来自 [pbs05/uboot-an758x Issue #21](https://github.com/pbs05/uboot-an758x/issues/21) 中 lyq1996 的分析：

> 这台 HG5382A 的 NAND 是 Winbond W29N02KVSIAF。实测原厂系统（tcboot/BL2 与内核）整片闪存按 **8bit ECC** 编码读写；而本仓库 v2026.07-3 起，把这块芯片的 ECC 需求按 Winbond AN0000025 的 ONFI 标称值（4bit/544B）从 8bit 改成了 4bit。
>
> 而 Stock2UBI 免拆刷入的 BL2 和 BL31+U-Boot FIP，是经原厂内核写入的，页数据全部按 8bit 编码。Release 的 BL2 只会按 4bit 解码，于是 UBI 扫描时大量块 ECC 不可纠，找不到 fip 卷。

也就是说：

```
原厂数据（8bit 写） ──► 新 BL2（4bit 读） = 读出乱码 → LZMA 解压失败
```

**换任何 fip 文件都没用**，问题不在文件，在读写编码不匹配。

## 完整恢复流程

### 0. 准备

- USB-TTL 串口线（CH340 即可），115200 8N1
- 网线一根，电脑与光猫直连
- 文件：
  - 原厂/官方版 `an7581-fiberhome-hg5382a-bl31-u-boot.fip`（340992 字节，1024 字节头）
  - `an7581-fiberhome-hg5382a-preloader.bin`（115712 字节）
  - 原厂 `factory.bin`（1MB，从备份中提取，含 MAC 等出厂信息）
  - 目标系统 `sysupgrade.itb`（如 PonWrt/ImmortalWrt 对应机型固件）

### 1. 接 TTL

焊盘在主板 **J9** 区域，靠近 `2R2` / `1R0` 两颗电感，板号 `7203352R1B/COMP`，丝印从左到右为 `rxd` / `txd` / `gnd`（部分批次标 `PRXD` / `PTXD` / `GNDD`）。

![TTL 接线示意](docs/ttl-wiring.svg)

| 光猫焊盘 | 信号方向 | USB-TTL 模块 |
|---|---|---|
| `gnd` | 地 | `GND` |
| `txd` | 光猫 → 电脑 | `RXD` |
| `rxd` | 电脑 → 光猫 | `TXD` |
| — | 电源 | **不接**（VCC / 3V3 悬空） |

**交叉接法，只接三根线**，串口参数 **115200 8N1**，电平 **3.3V**（不要选 5V）。

接反的典型表现：串口零字节，或收到大量不可打印乱码（可打印率接近 0%）。

详细说明（接线位置、接反排查、免焊技巧、常见问题）见 **[docs/ttl-wiring.md](docs/ttl-wiring.md)**。

### 2. XMODEM 送原厂 FIP（进 U-Boot）

**只有原厂 340992 版的 FIP 能被 BL23 接受**（1024 字节头 + LZMA 流）。

脚本逻辑（`tools/hg_xmodem_boot.py`）：

1. 打开串口，等 `Press x`
2. 收到后发 `x`，等 `C`
3. 用 XMODEM-1K（CRC16）发送 FIP，发 EOT
4. 40 秒内抓 `Hit any key` / `autoboot`，连发空格打断自动启动
5. 发 `2` 回车，进入 Web recovery

进入后串口会打印：

```
DHCP pool: 192.168.0.100 - 192.168.0.199
HTTP management: http://192.168.0.1/  (DHCP enabled)
```

电脑 `ipconfig /renew` 拿到 `192.168.0.x` 后，浏览器能打开 `192.168.0.1`。

### 3. Web recovery 的 REST API

页面本身是静态 HTML，所有操作走三个接口：

```
POST /api/upload         body = 文件原始二进制，返回 {"upload_id": N}
POST /api/task           body = {"operation": "...", "upload_id": N, ...}
GET  /api/task           查询当前任务 state / code / output
```

可用的 operation：

| operation | 作用 | 额外参数 |
|---|---|---|
| `ubi-rebuild` | 重建 UBI（**擦除全部数据**） | — |
| `flash-bl2` | 刷 BL2（preloader） | — |
| `flash-uboot` | 刷 BL31+U-Boot FIP | — |
| `flash-board-data` | 刷板级数据（factory） | `target: "factory"` |
| `flash` | 刷 sysupgrade 系统 | — |
| `boot-upload` | 启动上传的 initramfs | — |
| `write` | 写指定分区 | `kind`, `target` |
| `nand-scrub` | 清除坏块标记（危险） | — |

### 4. 执行顺序（**中途绝对不能断电**）

```bash
# ① 重建 UBI —— 会擦掉所有卷
POST /api/task {"operation": "ubi-rebuild"}
# 输出：
#   Creating static volume fip of size 1048576
#   Creating dynamic volume ubootenv of size 126976
#   Creating dynamic volume ubootenv2 of size 126976
#   Creating static volume factory of size 1048576

# ② 刷 BL2（重建后必须立刻刷，否则重启进不了 U-Boot）
POST /api/upload  < an7581-fiberhome-hg5382a-preloader.bin
POST /api/task    {"operation": "flash-bl2", "upload_id": N}
# 输出：BL2 written and verified (131072 bytes)

# ③ 刷 U-Boot
POST /api/upload  < an7581-fiberhome-hg5382a-bl31-u-boot.fip
POST /api/task    {"operation": "flash-uboot", "upload_id": N}
# 输出：FIP written and verified (340992 bytes)

# ④ 恢复 factory（板级数据，含 MAC）
POST /api/upload  < factory-1m.bin
POST /api/task    {"operation": "flash-board-data", "target": "factory", "upload_id": N}
# 输出：Wrote and verified 1048576 bytes in UBI volume 'factory' (CRC ...)

# ⑤ 刷系统
POST /api/upload  < sysupgrade.itb
POST /api/task    {"operation": "flash", "upload_id": N}
# 输出：Firmware FIT verified for fiberhome,hg5382a (14291217 bytes)
#       Firmware written to UBI volume 'fit'; readback CRC ...
```

### 5. 断电验证

拔电 → 等 2 秒 → 插上，串口应看到：

```
NOTICE:  FIP source: UBI volume
NOTICE:  Volume fip (Id #0) size is 340992 bytes
NOTICE:  BL23: Booting BL31          ← 不再报 LZMA 错误
U-Boot HG5382A ...
Hit any key to stop autoboot: 3 2 1   ← 自动启动
Read 14348288 bytes from volume fit ... crc32+ sha1+ OK
Starting kernel ...
Machine model: FiberHome HG5382A
ubi0: good PEBs: 2047, bad PEBs: 0
```

系统起来后电脑 DHCP 到 `192.168.1.x`，能 ping 通 `192.168.1.1` 即成功。

**首次启动没有 root 密码**，SSH 会拒绝登录。用串口执行 `passwd root` 设置，或浏览器进 LuCI 首次配置。

## 几个必须知道的坑

### 1. 只换 fip 卷修不好

我们试过把 loong1996 版 FIP（414339，336 字节头）直接写进 fip 卷，U-Boot 报告 `FIP written and verified`，但重启依旧 `LZMA: res 2`。

原因：U-Boot 只原样写，不做压缩转换；而 BL23 固定跳过 1024 字节头再解 LZMA。**只有 header 恰好 1024 的原厂 FIP 能被接受**。

| 文件 | 大小 | 头长度 | BL23 是否接受 |
|---|---|---|---|
| 官方版 `an7581-fiberhome-hg5382a-bl31-u-boot.fip` | 340992 | 1024 | ✅ |
| loong1996 ImmortalWrt 版 | 414339 | 336 | ❌ |
| 纯 LZMA 流（切掉 336 头） | 414003 | 0 | ❌ |

### 2. `preloader.bin` 和 `firstblock.bin` 等价

`firstblock` 只是把 `preloader` 按 BootROM 约定垫到 128KiB 首块的 `0x800` 偏移，其余补 `0xff`。刷哪个都一样。

### 3. 重建 UBI 后必须立刻刷 BL2 + FIP

工具红线：②（重建 UBI）之后必须马上刷④（U-Boot）。因为重建后 fip 卷是空的，一旦重启，BL23 找不到可加载的 FIP，设备就回到只能靠 XMODEM 救的状态（能救，但要重来一遍）。

### 4. 修改版和官方版不是一回事

`xe5700/uboot-an758x-winbond` 提供的"修改版"（8bit 读 / 4bit 写）是**临时过渡引导**，用于"原厂 8bit 数据 + 新 4bit 引导"的中间态。

而本流程走的是**完整重建**：整片闪存全部用 4bit 链重写，自洽，所以直接用**官方版**（4bit 链）即可，不需要修改版。

两条路别混用：

| 路线 | 适用 | 引导文件 |
|---|---|---|
| 只换引导、保留原厂数据 | 设备还能进系统、只是引导有问题 | 修改版（winbond 临时）→ 进系统后立刻换官方版 |
| 完整重建（本文） | 已经变砖、或要换系统 | 官方版，配合 ubi-rebuild |

### 5. 电源要稳

流程中会多次擦写 NAND，中途掉电会导致卷损坏。建议用原装 12V 电源，别用劣质适配器。

**HG5382A 的电源规格是 12V/1A**（acwifi 拆机实测待机 5.2W）。如果出现"电源灯不亮但 CPU 有温度"，先怀疑适配器老化。

## 工具

`tools/` 目录：

| 文件 | 说明 |
|---|---|
| `hg_xmodem_boot.py` | 等 `Press x` → XMODEM 发送 FIP → 打断 autoboot → 进 Web recovery |
| `hg_web_flash.py` | Web recovery REST API 封装：`rebuild` / `bl2` / `uboot` / `board` / `flash` |
| `mon_loop.py` | 串口监听，带掉电重连自愈（拔插电源时 CH340 会瞬断） |

依赖：`pip install pyserial`

用法：

```bash
# 进 U-Boot + Web recovery
python tools/hg_xmodem_boot.py COM3 an7581-fiberhome-hg5382a-bl31-u-boot.fip

# 等电脑拿到 192.168.0.x 后，依次执行
python tools/hg_web_flash.py rebuild
python tools/hg_web_flash.py bl2    an7581-fiberhome-hg5382a-preloader.bin
python tools/hg_web_flash.py uboot  an7581-fiberhome-hg5382a-bl31-u-boot.fip
python tools/hg_web_flash.py board  factory-1m.bin factory
python tools/hg_web_flash.py flash  sysupgrade.itb
```

## 验证日志

完整启动日志见 `logs/cold_boot_success.log`。

## 参考

- [pbs05/uboot-an758x Issue #21](https://github.com/pbs05/uboot-an758x/issues/21) — 根因分析（lyq1996）与救砖思路
- [xe5700/uboot-an758x-winbond](https://github.com/xe5700/uboot-an758x-winbond) — 华邦颗粒专用临时引导
- [猫点饭：烽火HG5382A 刷机翻车全过程](https://mao.fan/article/579)
- [猫点饭：华邦闪存导致黑灯变砖，如何救砖](https://mao.fan/article/624)
- [acwifi：烽火HG5382A拆机](https://www.acwifi.net/28300.html)

## 免责声明

刷机有风险，变砖需自救。本文记录的是特定设备（HG5382A + W29N02KVSIAF）上的实际操作过程，不同批次硬件可能存在差异，请自行评估风险并先做完整备份。
