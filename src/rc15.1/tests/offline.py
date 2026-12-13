"""CDT-01 temporary-directory checks. No GUI, port binding, Keychain, NAS or Drive."""
import asyncio, contextlib, hashlib, io, json, os, plistlib, shutil, subprocess as sp, sys, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
def desktop(tmp):
    resources=root/'installer/Resources'
    sys.path.insert(0,str(resources/'runtime'))
    import chatgpt_drop as engine
    import startup_health as health
    import keyring
    cfg=tmp/'profile'
    cfg.mkdir()
    engine.config_root=lambda:cfg
    account='fixture-smb'
    (cfg/'config.json').write_text(json.dumps({'username':account}))
    with patch.object(keyring,'get_password',side_effect=[None,'fixture']) as fake:
        assert health.credential_check(cfg/'config.json')=='CREDENTIAL_NOT_FOUND'
        assert health.credential_check(cfg/'config.json')=='CREDENTIAL_AVAILABLE'
        assert [tuple(c.args) for c in fake.call_args_list]==[(engine.SERVICE,account)]*2
    print('SMB_IDENTITY_FIXTURE=PASS')
    script=(resources/'install_or_update.command').read_text()
    for n,key in [('Info.plist','QINFO'),('document.wflow','QWF')]:
        raw=script.split("<<'"+key+"'\n",1)[1].split('\n'+key+'\n',1)[0].encode()+b'\n'
        assert raw==(root/'finder/Send to ChatGPT Drop.workflow/Contents'/n).read_bytes() and plistlib.loads(raw)
    helper=(resources/'runtime/send-to-chatgpt-drop.sh').read_text()
    # Do not open the production application or play system audio.
    queue_code=helper.split('  /usr/bin/open -g -a "ChatGPT Drop"',1)
    assert len(queue_code)==2 and '/usr/bin/open' not in queue_code[0]
    runner=tmp/'stage.zsh'
    runner.write_text(queue_code[0]+'  exit 0\nfi\nexit 2\n')
    original=tmp/'example.txt'
    original.write_bytes(b'bounded fixture')
    sp.run(['/bin/zsh',runner,original,original],env={'HOME':str(tmp),'PATH':'/usr/bin:/bin'},check=True)
    inbox=tmp/'Library/Application Support/chatgpt-drop/inbox'
    inputs=sorted(inbox.glob('*.txt'))
    assert len(inputs)==2 and all(p.read_bytes()==original.read_bytes() for p in inputs)
    print('QUICK_ACTION_TEMPLATES_AND_STAGING=PASS')
    c=engine.Config(drop_dir=str(inbox))
    engine.tree(c)
    class Destination:
        def __init__(self):
            self.files={};self.written=[];self.fail=True
        def connect(self):return 'memory'
        def path(self,*parts):return '/'.join(parts)
        join=path
        def makedirs(self,p):pass
        def matches(self,path,size,h,verify):
            if path not in self.files:return False
            data=self.files[path]
            return verify and len(data)==size and hashlib.sha256(data).hexdigest()==h
        def write_atomic(self,src,dst):
            self.written.append(dst)
            self.files[dst]=b'x'*len(src.read_bytes()) if self.fail and len(self.written)==2 else src.read_bytes()
        def relative_path(self,dst):return dst
        kind='fixture'
    backend=Destination()
    engine.storage_backend=lambda c:backend
    copied=[]
    engine.set_clipboard=copied.append
    journal=engine.create_journal(inputs)
    try:engine.process_journal(c,journal)
    except RuntimeError as err:assert 'post-upload verification failed' in str(err)
    else:raise AssertionError('corruption accepted')
    assert all(f.exists() for f in inputs) and not copied and engine.load_journal()==journal
    assert engine.load_status()['state']!='ready'
    backend.fail=False
    with contextlib.redirect_stdout(io.StringIO()):
        items=engine.process_journal(c,engine.load_journal())
    assert len(items)==2 and len(backend.written)==3 and backend.written[1]==backend.written[2]
    assert original.read_bytes()==b'bounded fixture' and engine.load_status()['state']=='ready'
    assert not engine.journal_path().exists() and len(copied)==1
    assert all(t in copied[0] for t in (journal['batch'],'LOCATE_RETRY_SECONDS=30','LOCATE_TIMEOUT_SECONDS=900','FILES_EXPECTED=2',hashlib.sha256(original.read_bytes()).hexdigest()))
    assert engine.last_ready_path().read_text().strip()==copied[0].strip()
    print('CORRUPTION_REJECTED_FROZEN_RETRY_READY_CLIPBOARD=PASS')
    swift=root/'swift';tests=root/'tests/rc15-update-fix'
    shutil.copyfile(tests/'account-fixture.json',tmp/'account-fixture.json')
    for name,dep in [('IdentityTest','StartupIdentity'),('OutcomeTest','InstallerOutcome')]:
        sp.run(['xcrun','swiftc','-module-cache-path',tmp/'modules',swift/(dep+'.swift'),tests/(name+'.swift'),'-o',tmp/name],check=True)
        sp.run([tmp/name,tmp],check=True)
    if Path('/opt/local/bin/python3.14').exists():
        sp.run(['/bin/zsh',root/'tests/portability/test_discovery.zsh',resources],check=True)

def server(tmp):
    live=tmp/'ChatGPT-Live';live.mkdir()
    os.environ.update(CHATGPT_INBOX_ROOT=str(live),CHATGPT_LIVE_ROOT=str(live))
    sys.path[0:0]=[str(root/'server/mcp'),str(root/'server/retention')]
    import truenas_reader as reader
    import chatgpt_live_retention as cleaner
    tools=asyncio.run(reader.mcp.list_tools())
    assert len(tools)==15 and all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in tools)
    category=live/'Arhive/2026-01-01'
    name='20260101T000000Z-dv00000001-a0000001'
    batch=category/name;batch.mkdir(parents=True)
    path=batch/'fixture.zip'
    with zipfile.ZipFile(path,'w') as archive:archive.writestr('entry.txt',b'HELLO-ARCHIVE')
    rel=path.relative_to(live).as_posix()
    assert reader.file_info(rel)['sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
    assert reader.list_batch(name)[0]['path']==rel
    with ThreadPoolExecutor(max_workers=2) as pool:
        actual=list(pool.map(lambda offset: reader.zip_read_text_chunk(rel,'entry.txt',offset,5)['text'],(0,6)))
    assert actual==['HELLO','ARCHI']
    (live/'link').symlink_to(path)
    for invalid in ['../file','/outside','link']:
        try:reader.safe(invalid)
        except ValueError:pass
        else:raise AssertionError(invalid)
    print('READER_15_READONLY_ZIP_HASH_TWO_THREADS_PATHS=PASS')
    origin=datetime(2026,1,1,tzinfo=timezone.utc)
    assert cleaner.TTL==timedelta(hours=168)
    (category/'20250101T000000Z-fake').symlink_to(batch,target_is_directory=True)
    assert not cleaner.discover_expired(origin+timedelta(hours=168,seconds=-1))
    found=cleaner.discover_expired(origin+timedelta(hours=168))
    assert [b.path for b in found]==[batch] and path.exists()
    with patch.object(cleaner,'remove_batch') as delete, patch.object(cleaner,'trigger_cloud_sync') as sync, patch.object(sys,'argv',['cleaner','--cloudsync-id','1']),contextlib.redirect_stdout(io.StringIO()):
        assert cleaner.main()==0
        delete.assert_not_called();sync.assert_not_called()
        with patch.object(sys,'argv',['cleaner','--apply','--cloudsync-id','1']),patch.object(cleaner,'discover_expired',return_value=found):
            assert cleaner.main()==0
            delete.assert_called_once();sync.assert_called_once_with(1)
    assert path.exists()
    print('RETENTION_168H_DRY_RUN_AND_MOCK_SYNC=PASS')
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions')
    with tempfile.TemporaryDirectory(prefix='cdt-offline-') as name:
        {'desktop':desktop,'server':server}[sys.argv[1]](Path(name))
