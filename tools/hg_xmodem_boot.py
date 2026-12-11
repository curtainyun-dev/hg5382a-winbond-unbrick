#!/usr/bin/env python3
"""
XMODEM 引导进 U-Boot Web Recovery（适用于 Airoha AN7581 / 烽火 HG5382A 等）
用法:
    python hg_xmodem_boot.py COM3 an7581-fiberhome-hg5382a-bl31-u-boot.fip

流程:
    等待串口打印 "Press x" -> 发 'x' -> 等 'C' -> XMODEM-1K 发送 FIP
    -> 40 秒内抓 "Hit any key"/"autoboot" 连发空格打断
    -> 发 '2' 回车进入 Web recovery

依赖: pip install pyserial
"""

import os
import sys
import time

import serial

BAUD = 115200
PACKET_SIZE = 1024


def crc16(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if (crc & 0x8000) else (crc << 1)
            crc &= 0xFFFF
    return crc


def open_port(port: str) -> serial.Serial:
    return serial.Serial(port, BAUD, timeout=0.2)


def read_until(ser: serial.Serial, tokens, timeout, echo=True):
    """读到任一 token 出现（返回 token），或超时（返回 None）"""
    buf = b""
    end = time.time() + timeout
    while time.time() < end:
        data = ser.read(4096)
        if not data:
            continue
        buf += data
        if echo:
            sys.stdout.write(data.decode("utf-8", "replace"))
            sys.stdout.flush()
        for token in tokens:
            if token in buf:
                return token, buf
    return None, buf


def xmodem_send(ser: serial.Serial, path: str) -> bool:
    data = open(path, "rb").read()
    total = (len(data) + PACKET_SIZE - 1) // PACKET_SIZE
    print("开始发送 %s (%d 字节, %d 包)" % (os.path.basename(path), len(data), total), flush=True)

    seq = 0
    offset = 0
    while offset < len(data):
        chunk = data[offset:offset + PACKET_SIZE]
        if len(chunk) < PACKET_SIZE:
            chunk += b"\x1a" * (PACKET_SIZE - len(chunk))
        packet = bytes([0x01, seq & 0xFF, 0xFF - (seq & 0xFF)]) + chunk
        crc = crc16(chunk)
        packet += bytes([(crc >> 8) & 0xFF, crc & 0xFF])

        ser.write(packet)
        ser.flush()

        deadline = time.time() + 10
        acked = False
        while time.time() < deadline:
            r = ser.read(1)
            if not r:
                continue
            if r == b"\x06":      # ACK
                acked = True
                break
            if r == b"\x15":      # NAK
                break
        if not acked:
            print("\n包 %d 未确认" % seq, flush=True)
            return False

        seq = (seq + 1) & 0xFF
        offset += PACKET_SIZE
        if seq % 16 == 0 or offset >= len(data):
            pct = min(100, int(offset * 100 / len(data)))
            print("\r  %d%%  %d/%d" % (pct, min(offset, len(data)), len(data)), end="", flush=True)

    ser.write(b"\x04")  # EOT
    ser.flush()
    print("\n  EOT 已发送", flush=True)
    return True


def one_round(ser: serial.Serial, fip: str) -> bool:
    print("[等 Press x]", flush=True)
    token, _ = read_until(ser, [b"Press x"], 100)
    if not token:
        print("  本轮没有 Press x", flush=True)
        return False

    ser.write(b"x")
    ser.flush()

    got_c = False
    t0 = time.time()
    while time.time() - t0 < 20:
        d = ser.read(4096)
        if d and b"C" in d:
            got_c = True
            break
        time.sleep(0.05)
    if not got_c:
        print("  没等到 C", flush=True)
        return False

    if not xmodem_send(ser, fip):
        print("  FIP 发送失败", flush=True)
        return False

    print(">>> FIP 已送入，等 U-Boot 菜单", flush=True)
    buf = b""
    interrupted = False
    t0 = time.time()
    while time.time() - t0 < 40:
        d = ser.read(4096)
        if not d:
            time.sleep(0.05)
            continue
        buf += d
        sys.stdout.write(d.decode("utf-8", "replace"))
        sys.stdout.flush()
        if (not interrupted) and (b"Hit any key" in buf or b"autoboot" in buf):
            for _ in range(8):
                ser.write(b" ")
                ser.flush()
                time.sleep(0.15)
            interrupted = True
            print("\n>>> 已发空格打断自动启动", flush=True)

    time.sleep(0.8)
    print("\n>>> 发送 2 选择 Web recovery", flush=True)
    ser.write(b"2")
    ser.flush()
    time.sleep(0.4)
    ser.write(b"\r")
    ser.flush()

    read_until(ser, [b"__never__"], 70)
    print("\n>>> 串口交互结束，检查 http://192.168.0.1/", flush=True)
    return True


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM3"
    fip = sys.argv[2] if len(sys.argv) > 2 else "an7581-fiberhome-hg5382a-bl31-u-boot.fip"

    for attempt in range(1, 16):
        ser = None
        try:
            ser = open_port(port)
            print("=== 尝试 %d ===" % attempt, flush=True)
            if one_round(ser, fip):
                return
        except Exception as exc:
            print("异常: %s，重开串口继续" % exc, flush=True)
            try:
                if ser:
                    ser.close()
            except Exception:
                pass
            time.sleep(2)
    print("多次尝试失败，检查 TTL 接线与供电", flush=True)


if __name__ == "__main__":
    main()
