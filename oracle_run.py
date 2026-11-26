import http.server, socketserver, threading, subprocess, time, os, sys, shutil, glob

HOST='127.0.0.1'; PORT=18080
LOG=[]; LOCK=threading.Lock()

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self, fmt, *args):
        pass
    def _send(self, code, body=b'', headers=None):
        with LOCK:
            LOG.append('REQUEST %s %s UA=%s' % (self.command, self.path, self.headers.get('User-Agent','')))
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('DAV', '1,2')
        self.send_header('Allow', 'OPTIONS, GET, HEAD, PROPFIND, PROPPATCH, MKCOL, DELETE, COPY, MOVE, LOCK, UNLOCK')
        if headers:
            for k,v in headers.items(): self.send_header(k,v)
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(body)
    def do_OPTIONS(self): self._send(200)
    def do_HEAD(self): self._send(200)
    def do_GET(self):
        self._send(200, b'hello from webdav\n', {'Content-Type':'text/plain'})
    def do_PROPFIND(self):
        body=b'''<?xml version="1.0" encoding="utf-8"?>
<D:multistatus xmlns:D="DAV:">
 <D:response><D:href>/</D:href><D:propstat><D:prop><D:resourcetype><D:collection/></D:resourcetype><D:getcontentlength>0</D:getcontentlength><D:getlastmodified>Wed, 26 Nov 2026 09:00:00 GMT</D:getlastmodified></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
 <D:response><D:href>/file.txt</D:href><D:propstat><D:prop><D:resourcetype/><D:getcontentlength>18</D:getcontentlength><D:getlastmodified>Wed, 26 Nov 2026 09:00:00 GMT</D:getlastmodified></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
</D:multistatus>'''
        self._send(207, body, {'Content-Type':'application/xml; charset=utf-8'})
    def do_LOCK(self):
        body=b'''<?xml version="1.0" encoding="utf-8"?><D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock><D:locktype><D:write/></D:locktype><D:lockscope><D:exclusive/></D:lockscope><D:depth>infinity</D:depth><D:timeout>Second-3600</D:timeout><D:locktoken><D:href>opaquelocktoken:00000000-0000-0000-0000-000000000000</D:href></D:locktoken></D:activelock></D:lockdiscovery></D:prop>'''
        self._send(200, body, {'Content-Type':'application/xml; charset=utf-8','Lock-Token':'<opaquelocktoken:00000000-0000-0000-0000-000000000000>'})
    def do_UNLOCK(self): self._send(204)

class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def get_request(self):
        conn, addr = super().get_request()
        with LOCK: LOG.append('ACCEPT from %s:%s' % addr)
        return conn, addr

def start_server():
    srv=Server((HOST,PORT), Handler)
    t=threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    return srv

def clear_log():
    with LOCK: LOG.clear()

def get_log():
    with LOCK: return list(LOG)

def run(label, args, timeout=30):
    clear_log()
    print('\n=== CASE: %s ===' % label, flush=True)
    t0=time.time()
    try:
        p=subprocess.run(['./oracle']+args, capture_output=True, text=True, timeout=timeout)
        print('exit=%s elapsed=%.1fs' % (p.returncode, time.time()-t0))
        if p.stdout.strip(): print('stdout:\n'+p.stdout.strip())
        if p.stderr.strip(): print('stderr:\n'+p.stderr.strip())
    except subprocess.TimeoutExpired as e:
        print('TIMEOUT after %ss' % timeout)
        for stream in (e.stdout, e.stderr):
            if stream:
                if isinstance(stream, bytes): stream=stream.decode('utf-8','replace')
                print(stream.strip())
    time.sleep(2.0)
    log=get_log()
    print('server events: %d' % len(log))
    for line in log[:30]: print('  SERVER '+line)
    return len(log)

def sh(cmd, timeout=60, check=False):
    print('\n$ %s' % (' '.join(cmd) if isinstance(cmd,list) else cmd), flush=True)
    try:
        p=subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=isinstance(cmd,str))
        print('exit=%s' % p.returncode)
        if p.stdout.strip(): print(p.stdout.strip())
        if p.stderr.strip(): print('stderr:\n'+p.stderr.strip())
        if check and p.returncode!=0: raise RuntimeError('command failed')
        return p
    except Exception as e:
        print('exception: %r' % (e,))
        if check: raise
        return None

def main():
    srv=start_server()
    print('listener on %s:%d' % (HOST,PORT), flush=True)
    results={}
    # Direct bookmark data for a WebDAV URL (control).
    for opts in (0x100,0x200,0x300):
        results['direct_http_%#x'%opts]=run('direct http://%s:%d/ opts=%#x'%(HOST,PORT,opts),
                                            ['direct','http://%s:%d/'%(HOST,PORT),hex(opts)])

    mnt='/Volumes/kdrivewebdav'
    sh(['sudo','rm','-rf',mnt])
    sh(['sudo','mkdir','-p',mnt])
    sh(['sudo','chown','runner:staff',mnt])
    mount_ok=False; mount_as_root=False
    # Prefer a user mount so the runner can read the mounted files.
    for cmd in (['mount_webdav','http://%s:%d/'%(HOST,PORT),mnt],
                ['sudo','mount_webdav','http://%s:%d/'%(HOST,PORT),mnt],
                ['sudo','mount_webdav','-o','nosuid,noowners','http://%s:%d/'%(HOST,PORT),mnt]):
        print('\n=== MOUNT: %s ===' % ' '.join(cmd), flush=True)
        p=sh(cmd, timeout=45)
        if p and p.returncode==0:
            mount_ok=True; mount_as_root=cmd[0]=='sudo'; break
    sh('mount | grep -i kdrivewebdav || true')
    sh('sudo ls -la %s || true' % mnt)
    if mount_ok:
        # CF bookmark alias to a file on the mounted network volume.
        cf_alias='/tmp/webdav_cf.alias'
        try: os.unlink(cf_alias)
        except FileNotFoundError: pass
        writer=['./oracle'] if not mount_as_root else ['sudo','./oracle']
        p=subprocess.run(writer+['write','file://%s/file.txt'%mnt,cf_alias],capture_output=True,text=True,timeout=30)
        print('CF write alias exit=%s\nstdout:%s\nstderr:%s' % (p.returncode,p.stdout,p.stderr))
        if mount_as_root:
            sh(['sudo','chmod','644',cf_alias])
        # Finder alias (what the report says to use).
        before=set(glob.glob('/tmp/*alias*')+glob.glob('/tmp/*Alias*'))
        script='tell application "Finder" to make new alias file at (POSIX file "/tmp") to (POSIX file "%s/file.txt")' % mnt
        p=sh(['osascript','-e',script], timeout=45)
        after=set(glob.glob('/tmp/*alias*')+glob.glob('/tmp/*Alias*'))
        finder_new=sorted(after-before)
        print('new Finder alias files: %r' % finder_new)
        # Unmount and verify.
        sh(['sudo','diskutil','unmount','force',mnt], timeout=45)
        sh(['sudo','umount','-f',mnt], timeout=45)
        sh('mount | grep -i kdrivewebdav || echo "NOT MOUNTED"')
        time.sleep(1)
        aliases=[('cf',cf_alias)] + [('finder',a) for a in finder_new if os.path.isfile(a)]
        for kind,alias in aliases:
            print('\n### alias kind=%s path=%s size=%s' % (kind,alias,os.path.getsize(alias) if os.path.exists(alias) else 'missing'))
            for opts in (0x100,0x200,0x300):
                results['%s_%#x'%(kind,opts)]=run('%s alias resolve opts=%#x'%(kind,opts),
                                                   ['resolve',alias,hex(opts)])
    else:
        print('\nMOUNT FAILED - skipped mounted-volume alias case', flush=True)
    print('\n=== SUMMARY ===')
    for k,v in results.items(): print('%s connections=%d' % (k,v))
    print('DIRECT_0x100=%d DIRECT_0x200=%d' % (results.get('direct_http_0x100',0),results.get('direct_http_0x200',0)))
    for k in ('cf_0x100','cf_0x200','finder_0x100','finder_0x200'):
        if k in results: print('%s=%d' % (k.upper(),results[k]))
    srv.shutdown()

if __name__=='__main__':
    main()
