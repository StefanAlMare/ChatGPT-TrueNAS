from pathlib import Path
import importlib.util, json, os, shutil, signal, subprocess, sys, tempfile, time, uuid
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parents[1]
r=base/'source/ChatGPT Drop Installer.app/Contents/Resources'
spec=importlib.util.spec_from_file_location('startup_health',r/'runtime/startup_health.py')
health=importlib.util.module_from_spec(spec);spec.loader.exec_module(health)
real_config=json.loads((base/'tests'/'account-fixture.json').read_text())
real_account=real_config['username']
assert real_account!='user'
results=[]
for mode,expected in [('real-account-no-generic','CORE_VERIFIED'),('credential-absent','CREDENTIAL_NOT_FOUND'),('generic-only','CREDENTIAL_NOT_FOUND'),('python-credential-absent','CREDENTIAL_NOT_FOUND'),('python-credential-error','CORE_START_FAILED'),('delayed-11-seconds','CORE_VERIFIED'),('crash-before-ready','CORE_EXITED'),('crash-after-ready','CORE_EXITED'),('helper-missing','CORE_START_FAILED'),('startup-timeout','CORE_START_TIMEOUT')]:
    fixture=Path(tempfile.mkdtemp(prefix=mode+'-',dir=base/'tests'))
    home=fixture/'home';support=home/'Library/Application Support/chatgpt-drop';runtime=support/'runtime';runtime.mkdir(parents=True)
    app=fixture/'ChatGPT Drop Test.app';(app/'Contents/MacOS').mkdir(parents=True);(app/'Contents/Resources').mkdir()
    shutil.copy2(base/'tests/ChatGPTDropTest',app/'Contents/MacOS/ChatGPTDrop')
    if mode!='helper-missing': shutil.copy2(r/'ChatGPT Drop.app/Contents/Resources/chatgpt-drop-core',app/'Contents/Resources/chatgpt-drop-core')
    for f in ['chatgpt_drop.py','core_launcher.py','startup_health.py']:
        shutil.copy2(r/'runtime'/f,runtime/f)
    (runtime/'venv').symlink_to((base.parent/'portability/tests/notarized wheel runtime/venv').resolve(),target_is_directory=True)
    engine=runtime/'chatgpt_drop.py';s=engine.read_text()
    if mode=='delayed-11-seconds': s=s.replace('    tree(c)\n    get_device_id()', '    time.sleep(11)\n    tree(c)\n    get_device_id()')
    if mode=='crash-before-ready': s=s.replace('    tree(c)\n    get_device_id()', '    raise RuntimeError("INJECTED_STARTUP_CRASH")\n    tree(c)\n    get_device_id()')
    if mode=='crash-after-ready': s=s.replace('        startup_ready()','        startup_ready()\n        time.sleep(0.3)\n        raise RuntimeError("INJECTED_POST_READY_CRASH")')
    if mode=='startup-timeout': s=s.replace('    tree(c)\n    get_device_id()', '    time.sleep(30)\n    tree(c)\n    get_device_id()')
    engine.write_text(s)
    config={'username':real_account,'server':'example.invalid','share':'Fixture','remote_root':'PreserveRoot','drop_dir':str(support/'inbox')}
    (support/'config.json').write_text(json.dumps(config))
    store={} if mode=='credential-absent' else {'user':'WRONG_GENERIC_ONLY'} if mode=='generic-only' else {real_account:'FIXTURE_ONLY_NOT_A_REAL_PASSWORD'}
    store_path=home/'fake-keychain.json';store_path.write_text(json.dumps(store));before=store_path.read_bytes()
    (runtime/'keyring.py').write_text('''import json,os
from pathlib import Path
def get_password(service,account):
    assert service == "ChatGPT Drop TrueNAS SMB"
    home=Path(os.environ['HOME'])
    with (home/'keychain-queries.jsonl').open('a') as f: f.write(json.dumps({'service':service,'account':account})+'\\n')
    if os.environ.get('DROP_TEST_PYTHON_CREDENTIAL_ERROR')=='1':raise RuntimeError('FIXTURE_KEYCHAIN_LOCKED')
    if os.environ.get('DROP_TEST_PYTHON_CREDENTIAL_ABSENT')=='1':return None
    return json.loads((home/'fake-keychain.json').read_text()).get(account)
''')
    token=str(uuid.uuid4()); session=support/'startup'/token
    env=dict(os.environ,HOME=str(home),DROP_TEST_HOME=str(home),DROP_TEST_PYTHON_CREDENTIAL_ABSENT='1' if mode=='python-credential-absent' else '0',DROP_TEST_PYTHON_CREDENTIAL_ERROR='1' if mode=='python-credential-error' else '0')
    log=(fixture/'native-gui.log').open('w')
    process=subprocess.Popen([str(app/'Contents/MacOS/ChatGPTDrop'),'--startup-token',token],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    started=time.monotonic()
    try:
        result=health.verify(session,str(app/'Contents/MacOS/ChatGPTDrop'),str(runtime/'core_launcher.py'),timeout=2.5 if mode=='startup-timeout' else 25)
        elapsed=time.monotonic()-started
        assert result==expected,(mode,result,log.name)
        assert store_path.read_bytes()==before
        assert not (home/'Library/LaunchAgents').exists()
        after=json.loads((support/'config.json').read_text());assert after['remote_root']=='PreserveRoot' and after['username']==real_account
        queries=home/'keychain-queries.jsonl'
        if queries.exists():
            assert all(json.loads(line)['account']==real_account for line in queries.read_text().splitlines())
        if mode=='delayed-11-seconds': assert elapsed>=11
        if mode in ['credential-absent','generic-only','helper-missing']:assert not health.read(session/'gui.json').get('helper_pid')
        results.append({'case':mode,'expected':expected,'result':result,'seconds':round(elapsed,2),'status':'PASS','evidence':str(session),'scope':'native Swift GUI/helper/Python/engine; fixture Keychain backend; empty isolated queue; no network transfer'})
        print(mode+'='+result+' PASS',flush=True)
    finally:
        try:os.killpg(process.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        try:process.wait(timeout=3)
        except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        log.close()
(base/'output/native-startup-results.json').write_text(json.dumps(results,indent=2))
