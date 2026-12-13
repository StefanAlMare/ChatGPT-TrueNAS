from pathlib import Path
import importlib.util,json,subprocess,tempfile,uuid,time
base=Path(__file__).resolve().parents[1];path=base/'source/ChatGPT Drop Installer.app/Contents/Resources/runtime/startup_health.py'
spec=importlib.util.spec_from_file_location('health',path);health=importlib.util.module_from_spec(spec);spec.loader.exec_module(health)
results=[]
for mode in ['stale-no-challenge-response','wrong-session-token']:
    fixture=Path(tempfile.mkdtemp(prefix=mode+'-',dir=base/'tests'));token=str(uuid.uuid4());session=fixture/token
    process=subprocess.Popen(['/opt/local/bin/python3.14','-c','import time; time.sleep(20)'])
    try:
        time.sleep(0.25)
        health.write(session/'gui.json',{'token':token,'gui_pid':process.pid,'helper_pid':process.pid,'state':'HELPER_STARTED'})
        health.write(session/'python.json',{'token':str(uuid.uuid4()) if mode=='wrong-session-token' else token,'python_pid':process.pid,'state':'ENGINE_INITIALIZED','initialized':True,'sequence':999999,'nonce':'OLD_NONCE'})
        result=health.verify(session,'/opt/local/','/opt/local/',timeout=1.3)
        assert result=='CORE_START_TIMEOUT',result
        results.append({'case':mode,'result':result,'status':'PASS'})
        print(mode+'=PASS',flush=True)
    finally:process.terminate();process.wait()
(base/'output/stale-evidence-results.json').write_text(json.dumps(results,indent=2))
