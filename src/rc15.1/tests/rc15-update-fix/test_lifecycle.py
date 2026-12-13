from pathlib import Path
import json, os, shlex, shutil, subprocess, tempfile
base=Path(__file__).resolve().parents[1]
r=base/'source/ChatGPT Drop Installer.app/Contents/Resources'
resources=base/'tests/lifecycle-resources'
if not resources.exists(): shutil.copytree(r,resources,symlinks=True)
shutil.copy2(base/'tests/ChatGPTDropTest',resources/'ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop')
subprocess.run(['/usr/bin/codesign','--force','--sign',os.environ['CDT_SIGN_IDENTITY'],'--options','runtime','--timestamp',str(resources/'ChatGPT Drop.app')],check=True)
keyring_stub=base/'tests/fake-keyring-template.txt'
keyring_stub.write_text('''import json,os
from pathlib import Path
def get_password(service,account):
    assert service == "ChatGPT Drop TrueNAS SMB"
    home=Path(os.environ['HOME'])
    with (home/'keychain-queries.jsonl').open('a') as f:f.write(json.dumps({'account':account})+'\\n')
    return json.loads((home/'fake-keychain.json').read_text()).get(account)
''')
stop_script=base/'tests/stop_fixture.py'
stop_script.write_text('''from pathlib import Path
import json,os,signal,subprocess,sys
fixture=Path(sys.argv[1]);pids=[]
for p in fixture.glob('home/Library/Application Support/chatgpt-drop/startup/*/gui.json'):
    try:
        data=json.loads(p.read_text());pids += [data.get('gui_pid'),data.get('helper_pid')]
    except Exception:pass
pidfile=fixture/'gui.pid'
if pidfile.exists():
    try:pids.append(int(pidfile.read_text()))
    except ValueError:pass
for pid in set(pids):
    if not isinstance(pid,int) or pid<=1:continue
    command=subprocess.run(['/bin/ps','-p',str(pid),'-o','command='],capture_output=True,text=True).stdout
    if str(fixture) in command:
        try:os.kill(pid,signal.SIGTERM)
        except ProcessLookupError:pass
''')
real_account=json.loads((base/'tests'/'account-fixture.json').read_text())['username']
results=[]
for mode in ['update','clean-waiting-config','runtime-failure','crash-rollback','timeout-rollback','missing-credential','invalid-config','missing-python']:
    fixture=Path(tempfile.mkdtemp(prefix='lifecycle-'+mode+'-',dir=base/'tests'))
    home=fixture/'home';support=home/'Library/Application Support/chatgpt-drop';support.mkdir(parents=True)
    dest=fixture/'Applications/ChatGPT Drop.app';dest.parent.mkdir()
    config=support/'config.json'
    old=json.dumps({'server':'example.invalid','share':'Fixture','username':real_account,'remote_root':'PreserveRoot','drop_dir':'original'}).encode()+b'\n'
    if mode=='invalid-config':old=b'INVALID CONFIG RETAINED\n'
    clean=mode=='clean-waiting-config'
    if not clean:
        config.write_bytes(old);(support/'runtime').mkdir();(support/'runtime/old-marker').write_text('ORIGINAL_RUNTIME')
        dest.mkdir();(dest/'old-marker').write_text('ORIGINAL_APP')
    agent=home/'Library/LaunchAgents/com.stefanalmare.chatgpt-drop-app.plist';agent.parent.mkdir(parents=True);agent.write_bytes(b'ORIGINAL_APP_AGENT')
    (support/'device-id').write_text('dv4a3b2c1d');(support/'active-batch.json').write_text('{}')
    (home/'fake-keychain.json').write_text(json.dumps({} if mode in ['missing-credential','clean-waiting-config'] else {real_account:'FIXTURE_ONLY'}));credential_before=(home/'fake-keychain.json').read_bytes()
    script=(r/'install_or_update.command').read_text()
    script=script.replace('SELF_DIR="$(cd "$(dirname "$0")" && pwd)"','SELF_DIR='+shlex.quote(str(resources)))
    script=script.replace('DEST="/Applications/ChatGPT Drop.app"','DEST='+shlex.quote(str(dest)))
    script=script.replace('[[ "$EUID" -eq 0 ]] || fail "ADMIN_AUTHORIZATION_REQUIRED"',': # privilege boundary mocked')
    a=script.index('as_user() {');b=script.index('\npython_probe() {',a)
    wrapper='''as_user() {
  if [[ "$1" == /System/Library/CoreServices/pbs ]]; then return 0; fi
  if [[ "$1" == /usr/bin/open ]]; then
    shift; [[ "${1:-}" == -g ]] && shift
    local app="$1"; shift; [[ "${1:-}" == --args ]] && shift
    [[ -x "$app/Contents/MacOS/ChatGPTDrop" ]] || { print 'FIXTURE_OLD_APP_RELAUNCH_REQUESTED=YES'; return 0; }
    if [[ "$AUDIT_MODE" == crash-rollback || "$AUDIT_MODE" == timeout-rollback ]]; then print 'INJECTED_NEW_AGENT' > "$APP_PLIST"; fi
    HOME="$TARGET_HOME" DROP_TEST_HOME="$TARGET_HOME" "$app/Contents/MacOS/ChatGPTDrop" "$@" >> "$FIXTURE/native-app.log" 2>&1 &
    print $! > "$FIXTURE/gui.pid"
    return 0
  fi
  if [[ "$1" == /bin/zsh && "$2" == */build-runtime.zsh ]]; then
    if [[ "$AUDIT_MODE" == runtime-failure && "$5" == "$RUNTIME" ]]; then /bin/mkdir -p "$RUNTIME";print PARTIAL > "$RUNTIME/partial";return 23;fi
    HOME="$TARGET_HOME" "$@" || return $?
    /bin/cp "$KEYRING_STUB" "$5/keyring.py"
    if [[ "$5" == "$RUNTIME" && "$AUDIT_MODE" == crash-rollback ]]; then
      HOME="$TARGET_HOME" /opt/local/bin/python3.14 -c 'from pathlib import Path;import sys;p=Path(sys.argv[1]);s=p.read_text();p.write_text(s.replace("    tree(c)\\n    get_device_id()", "    raise RuntimeError(\\"INJECTED_CRASH\\")\\n    tree(c)\\n    get_device_id()"))' "$5/chatgpt_drop.py"
    fi
    if [[ "$5" == "$RUNTIME" && "$AUDIT_MODE" == timeout-rollback ]]; then
      HOME="$TARGET_HOME" /opt/local/bin/python3.14 -c 'from pathlib import Path;import sys;p=Path(sys.argv[1]);s=p.read_text();p.write_text(s.replace("    tree(c)\\n    get_device_id()", "    time.sleep(30)\\n    tree(c)\\n    get_device_id()"))' "$5/chatgpt_drop.py"
    fi
    return 0
  fi
  HOME="$TARGET_HOME" "$@"
}
'''
    script=script[:a]+wrapper+script[b:]
    a=script.index('stop_runtime() {');b=script.index('\nrollback() {',a)
    script=script[:a]+'''stop_runtime() { /opt/local/bin/python3.14 "$STOP_SCRIPT" "$FIXTURE";print 'FIXTURE_PROCESSES_STOPPED=YES'; }
'''+script[b:]
    script=script.replace('/usr/sbin/chown','/usr/bin/true').replace('/bin/launchctl bootout','/usr/bin/true')
    if mode=='timeout-rollback':script=script.replace('"$RUNTIME/core_launcher.py" 90','"$RUNTIME/core_launcher.py" 2.5')
    p=fixture/'install-test.zsh';p.write_text(script)
    env=dict(os.environ,CHATGPT_DROP_TARGET_USER=__import__('getpass').getuser(),CHATGPT_DROP_TARGET_UID=str(os.getuid()),CHATGPT_DROP_TARGET_HOME=str(home),CHATGPT_DROP_PYTHON='/usr/bin/false' if mode=='missing-python' else '/opt/local/bin/python3.14',AUDIT_MODE=mode,FIXTURE=str(fixture),KEYRING_STUB=str(keyring_stub),STOP_SCRIPT=str(stop_script))
    try:
        result=subprocess.run(['/bin/zsh',str(p)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
        (fixture/'test.log').write_text(result.stdout)
        assert (support/'device-id').read_text()=='dv4a3b2c1d'
        assert (support/'active-batch.json').read_text()=='{}'
        assert (home/'fake-keychain.json').read_bytes()==credential_before
        assert agent.read_bytes()==b'ORIGINAL_APP_AGENT'
        if mode=='update':
            assert result.returncode==0,result.stdout[-3000:]
            assert 'CORE_VERIFIED=PASS' in result.stdout and 'CHATGPT_DROP_INSTALL_UPDATE=PASS' in result.stdout
            assert json.loads(config.read_text())['remote_root']=='PreserveRoot'
            assert list(support.glob('runtime.pre-*/old-marker')) and list(dest.parent.glob('ChatGPT Drop.app.pre-*/old-marker'))
            assert list(agent.parent.glob(agent.name+'.pre-*'))
        elif clean:
            assert result.returncode==0,result.stdout[-3000:]
            assert 'CHATGPT_DROP_INSTALL_UPDATE=WAITING_FOR_CONFIGURATION' in result.stdout
            assert 'CHATGPT_DROP_INSTALL_UPDATE=PASS' not in result.stdout
            assert 'STARTUP_RESULT=CREDENTIAL_NOT_FOUND' in result.stdout
        else:
            assert result.returncode!=0,result.stdout[-2000:]
            assert config.read_bytes()==old
            assert (support/'runtime/old-marker').read_text()=='ORIGINAL_RUNTIME'
            assert (dest/'old-marker').read_text()=='ORIGINAL_APP'
            if mode in ['crash-rollback','timeout-rollback','runtime-failure']:
                assert result.stdout.count('ROLLBACK=BEGIN')==1
                assert 'ROLLBACK_APP_LAUNCH_AGENT=RESTORED' in result.stdout
            if mode=='crash-rollback':assert 'INSTALL_UPDATE_FAIL=CORE_EXITED' in result.stdout
            if mode=='timeout-rollback':assert 'INSTALL_UPDATE_FAIL=CORE_START_TIMEOUT' in result.stdout
            if mode in ['missing-credential','invalid-config','missing-python']:assert 'FIXTURE_PROCESSES_STOPPED' not in result.stdout
        results.append({'case':mode,'status':'PASS','exit_code':result.returncode,'evidence':str(fixture/'test.log'),'scope':'real filesystem/offline Python/native test GUI; fixture credentials; privilege, process-control and old-app relaunch boundaries isolated'})
        print(mode+'=PASS',flush=True)
    finally:subprocess.run(['/opt/local/bin/python3.14',str(stop_script),str(fixture)],check=True)
(base/'output/lifecycle-results.json').write_text(json.dumps(results,indent=2))
