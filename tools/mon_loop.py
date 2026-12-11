import serial, time, sys

port = 'COM3'
secs = int(sys.argv[1]) if len(sys.argv) > 1 else 180
out = sys.argv[2] if len(sys.argv) > 2 else 'mon_loop.log'

end = time.time() + secs
while time.time() < end:
    try:
        s = serial.Serial(port, 115200, timeout=0.2)
    except Exception:
        time.sleep(0.4)
        continue
    try:
        with open(out, 'ab') as f:
            while time.time() < end:
                try:
                    d = s.read(4096)
                except Exception:
                    break
                if d:
                    f.write(d)
                    f.flush()
    finally:
        try:
            s.close()
        except Exception:
            pass
    time.sleep(0.3)
print('done', out)
