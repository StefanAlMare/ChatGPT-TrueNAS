import hashlib,json,os,pathlib,re,subprocess,tempfile
base=pathlib.Path(__file__).resolve().parents[1]
resources=base/'source/ChatGPT Drop Installer.app/Contents/Resources'
original=(resources/'install_or_update.command').read_text()
results=[]
for mode in ['clean','update','runtime-failure','invalid-config','missing-python']:
    fixture=pathlib.Path(tempfile.mkdtemp(prefix='drop-lifecycle-',dir=str(base/'tests')))
    home=fixture/'home'; support=home/'Library/Application Support/chatgpt-drop'; support.mkdir(parents=True)
    dest=fixture/'Applications/ChatGPT Drop.app'; dest.parent.mkdir()
    config=support/'config.json'; old=b'{"server":"example.invalid","share":"Example","username":"example","remote_root":"Original","drop_dir":"old"}\n'
    if mode=='invalid-config': old=b'invalid config retained\n'
    if mode!='clean':
        config.write_bytes(old)
        (support/'runtime').mkdir(); (support/'runtime/old-marker').write_text('ORIGINAL_RUNTIME')
        dest.mkdir(); (dest/'old-marker').write_text('ORIGINAL_APP')
    (support/'device-id').write_text('KEEP_DEVICE')
    (support/'active-batch.json').write_text('{"test":"keep"}')
    script=original
    script=script.replace('SELF_DIR="$(cd "$(dirname "$0")" && pwd)"','SELF_DIR='+__import__('shlex').quote(str(resources)))
    script=script.replace('DEST="/Applications/ChatGPT Drop.app"','DEST='+__import__('shlex').quote(str(dest)))
    script=script.replace('[[ "$EUID" -eq 0 ]] || fail "ADMIN_AUTHORIZATION_REQUIRED"',': # privilege boundary mocked for isolated lifecycle tests')
    a=script.index('as_user() {'); b=script.index('\npython_probe() {',a)
    script=script[:a]+'''as_user() {
  if [[ "$1" == /usr/bin/open || "$1" == /System/Library/CoreServices/pbs ]]; then return 0; fi
  if [[ "$1" == /usr/bin/security ]]; then return 1; fi
  if [[ "${AUDIT_MODE:-}" == runtime-failure && "$1" == /bin/zsh && "$2" == */build-runtime.zsh && "$5" == "$RUNTIME" ]]; then
    /bin/mkdir -p "$RUNTIME"; print 'INJECTED_PARTIAL_RUNTIME' > "$RUNTIME/partial"; return 23
  fi
  HOME="$TARGET_HOME" "$@"
}
''' +script[b:]
    a=script.index('stop_runtime() {'); b=script.index('\nrollback() {',a)
    script=script[:a]+'''stop_runtime() { print 'PROCESS_CONTROL_MOCKED=YES'; }
''' +script[b:]
    script=script.replace('/usr/sbin/chown','/usr/bin/true')
    script=script.replace('/bin/launchctl bootout','/usr/bin/true')
    script=script.replace("/usr/bin/pgrep -f '/Applications/ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop'",'/usr/bin/true')
    p=fixture/'install-test.zsh'; p.write_text(script)
    env=dict(os.environ, CHATGPT_DROP_TARGET_USER=__import__('getpass').getuser(),CHATGPT_DROP_TARGET_HOME=str(home),CHATGPT_DROP_TARGET_UID=str(os.getuid()),CHATGPT_DROP_PYTHON='/usr/bin/false' if mode=='missing-python' else '/opt/local/bin/python3.14',AUDIT_MODE=mode)
    result=subprocess.run(['/bin/zsh',str(p)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
    (fixture/'test.log').write_text(result.stdout)
    assert (support/'device-id').read_text()=='KEEP_DEVICE'
    assert (support/'active-batch.json').read_text()=='{"test":"keep"}'
    if mode in ['clean','update']:
        assert result.returncode==0,result.stdout[-3000:]
        c=json.loads(config.read_text())
        if mode=='update':
            assert c['server']=='example.invalid' and c['username']=='example'
            assert list(support.glob('runtime.pre-*/old-marker'))
            assert list(dest.parent.glob('ChatGPT Drop.app.pre-*/old-marker'))
        assert (support/'runtime/venv/bin/python').exists()
        subprocess.run([str(support/'runtime/venv/bin/python'),'-I','-m','pip','--version'],check=True,stdout=subprocess.DEVNULL)
    else:
        assert result.returncode!=0
        assert config.read_bytes()==old
        assert (support/'runtime/old-marker').read_text()=='ORIGINAL_RUNTIME'
        assert (dest/'old-marker').read_text()=='ORIGINAL_APP'
        if mode=='missing-python': assert 'PROCESS_CONTROL_MOCKED' not in result.stdout
    results.append({'case':mode,'status':'PASS','scope':'native filesystem and Python; GUI, privilege and process controls mocked','evidence':str(fixture/'test.log')})
    print(mode+'=PASS',flush=True)
(base/'output/lifecycle-results.json').write_text(json.dumps(results,indent=2))
