# 发到 Issue #21 的评论草稿

> 目标页面：https://github.com/pbs05/uboot-an758x/issues/21
> 已发布版本（2026-12-11，仓库地址已替换，先英文后中文）。

---

Confirmed and fixed on a **FiberHome HG5382A with Winbond W29N02KVSIAF**. Thanks to lyq1996's analysis — the root cause is exactly the 8bit/4bit ECC mismatch.

**What I found that is worth adding:**

1. Replacing **only** the `fip` UBI volume does **not** work, no matter which FIP file you flash. U-Boot writes the file as-is, but BL23 always skips the first 1024 bytes before LZMA decompression. Only the vendor FIP (`340992` bytes, 1024-byte header) is accepted. ImmortalWrt/loong1996 FIP (`414339`, 336-byte header) fails with `LZMA: res 2` even after `FIP written and verified`.

2. The working path is the full rebuild described in lyq1996's comment, and I confirmed it end-to-end on Windows:

```
XMODEM vendor FIP -> U-Boot Web recovery
  -> ubi-rebuild
  -> flash-bl2   (an7581-fiberhome-hg5382a-preloader.bin, 115712)
  -> flash-uboot (an7581-fiberhome-hg5382a-bl31-u-boot.fip, 340992)
  -> flash-board-data target=factory (factory-1m.bin, 1048576)
  -> flash (sysupgrade.itb)
```

After the rebuild the whole chip is 4bit and self-consistent, so the official release FIP works — no `-winbond` temporary build needed.

3. `preloader.bin` and `firstblock.bin` are indeed equivalent, confirmed.

4. One detail for Windows users: the CH340 adapter drops off USB every time the router is power-cycled, so the serial tool must reopen the port automatically.

I wrote up the full log + scripts (XMODEM boot, Web Recovery REST API wrapper) here: https://github.com/curtainyun-dev/hg5382a-winbond-unbrick

Cold boot after the fix:

```
NOTICE:  FIP source: UBI volume
NOTICE:  Volume fip (Id #0) size is 340992 bytes
NOTICE:  BL23: Booting BL31
U-Boot HG5382A ...
Hit any key to stop autoboot: 3 2 1
Read 14348288 bytes from volume fit ... crc32+ sha1+ OK
Starting kernel ...
Machine model: FiberHome HG5382A
ubi0: good PEBs: 2047, bad PEBs: 0
```

---

已确认并在 **烽火 HG5382A（Winbond W29N02KVSIAF）** 上修复。感谢 lyq1996 的分析，根因就是 8bit/4bit ECC 不匹配。

补充几个实测结论：

1. **只替换 fip 卷完全无效**。无论刷哪个 FIP 文件，U-Boot 都只是原样写入，而 BL23 固定跳过 1024 字节头再解 LZMA。只有原厂 FIP（340992 字节，1024 字节头）能被接受；ImmortalWrt/loong1996 版（414339，336 字节头）即使提示 `FIP written and verified`，重启仍报 `LZMA: res 2`。

2. 有效路径就是 lyq1996 说的完整重建，我在 Windows 上跑通了全流程：

```
XMODEM 送原厂 FIP → U-Boot Web recovery
  → 重建 UBI
  → 刷 BL2（preloader，115712）
  → 刷 U-Boot（官方版 FIP，340992）
  → 刷板级数据 factory（1MB）
  → 刷 sysupgrade
```

重建后整片闪存都是 4bit，自洽，所以**官方版 FIP 直接可用**，不需要 `-winbond` 临时版。

3. `preloader.bin` 和 `firstblock.bin` 确实等价，已确认。

4. Windows 用户注意：每次给光猫断电，CH340 都会从 USB 掉线，串口工具必须能自动重连。

完整日志和脚本（XMODEM 引导、Web Recovery REST API 封装）在：https://github.com/curtainyun-dev/hg5382a-winbond-unbrick
