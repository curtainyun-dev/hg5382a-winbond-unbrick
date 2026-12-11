import urllib.request, json, time, os, sys

BASE = 'http://192.168.0.1'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def raw(path, data=None, ctype='application/octet-stream'):
    req = urllib.request.Request(BASE + path, data=data, method=('POST' if data is not None else 'GET'))
    if data is not None:
        req.add_header('Content-Type', ctype)
    with OPENER.open(req, timeout=60) as r:
        return r.read()

def upload(path):
    d = open(path, 'rb').read()
    j = json.loads(raw('/api/upload', d))
    uid = j.get('upload_id')
    print('  上传完成 upload_id=%s (%d 字节)' % (uid, len(d)), flush=True)
    return uid

def task(op, uid=None, extra=None, wait=900):
    body = {'operation': op}
    if uid is not None:
        body['upload_id'] = uid
    if extra:
        body.update(extra)
    j = json.loads(raw('/api/task', json.dumps(body).encode(), 'application/json'))
    tid = j.get('id')
    print('  任务提交: %s id=%s' % (op, tid), flush=True)
    t0 = time.time()
    last_state = None
    last_out_len = 0
    while time.time() - t0 < wait:
        time.sleep(1.5)
        try:
            s = json.loads(raw('/api/task'))
        except Exception as e:
            print('    查询失败(可能已在重启): %s' % e, flush=True)
            return {'state': 'gone'}
        if tid is not None and s.get('id') != tid:
            print('    任务 id 变化，设备可能已重启', flush=True)
            return s
        st = s.get('state')
        out = s.get('output') or ''
        if st != last_state:
            print('    状态: %s' % st, flush=True)
            last_state = st
        if len(out) > last_out_len:
            delta = out[last_out_len:]
            for line in delta.splitlines():
                if line.strip():
                    print('      | ' + line, flush=True)
            last_out_len = len(out)
        if st in ('done', 'error', 'failed'):
            print('  结束: state=%s code=%s' % (st, s.get('code')), flush=True)
            return s
    print('  超时', flush=True)
    return {'state': 'timeout'}

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if mode == 'check':
        print(raw('/api/task').decode('utf-8', 'replace'))
    elif mode == 'bl2':
        p = sys.argv[2]
        print('=== 刷写 BL2: %s ===' % os.path.basename(p), flush=True)
        uid = upload(p)
        task('flash-bl2', uid)
    elif mode == 'uboot':
        p = sys.argv[2]
        print('=== 刷写 U-Boot: %s ===' % os.path.basename(p), flush=True)
        uid = upload(p)
        task('flash-uboot', uid)
    elif mode == 'flash':
        p = sys.argv[2]
        print('=== 刷写系统: %s ===' % os.path.basename(p), flush=True)
        uid = upload(p)
        task('flash', uid)
    elif mode == 'rebuild':
        print('=== 重建 UBI ===', flush=True)
        task('ubi-rebuild')
    elif mode == 'board':
        p = sys.argv[2]
        target = sys.argv[3] if len(sys.argv) > 3 else 'factory'
        print('=== 刷写板级数据: %s -> %s ===' % (os.path.basename(p), target), flush=True)
        uid = upload(p)
        task('flash-board-data', uid, {'target': target})
