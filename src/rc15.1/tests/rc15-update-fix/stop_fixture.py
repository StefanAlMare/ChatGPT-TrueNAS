from pathlib import Path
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
