#!/usr/bin/env python3
"""Build a local, unsigned inspection copy. Never launches or installs the product."""
import argparse, hashlib, json, os, platform, shutil, subprocess as sp, sys, tempfile
from pathlib import Path

src=Path(__file__).resolve().parent
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def verify(root):
    for line in (root/'SHA256SUMS').read_text().splitlines():
        checksum, name=line.split('  ',1)
        p=root/name
        if not p.resolve().is_relative_to(root) or p.is_symlink() or sha(p)!=checksum:
            raise SystemExit('Source verification failed for '+name)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='fresh directory outside this tree')
    parser.add_argument('--wheelhouse',type=Path,help='verified upstream wheel download directory')
    parser.add_argument('--go',default='go',help='Go 1.26.6 executable')
    args=parser.parse_args()
    if sys.version_info[:2]!=(3,14) or sys.platform!='darwin' or platform.machine()!='x86_64':
        raise SystemExit('Intel macOS and standard CPython 3.14 required')
    if sys.flags.optimize or 't' in sys.abiflags or 'd' in sys.abiflags:
        raise SystemExit('Use standard CPython with assertions enabled')
    verify(src)
    output=args.output.resolve()
    if output.is_relative_to(src) or output.exists() or output.is_relative_to('/Applications'):
        raise SystemExit('Choose a new disposable build path outside the source and Applications')
    output.mkdir(parents=True)
    env=dict(os.environ,GOOS='darwin',GOARCH='amd64',GOAMD64='v1',CGO_ENABLED='0',GOTOOLCHAIN='local',
             GOWORK='off',GOENV='off',GOFLAGS='',GOSUMDB='sum.golang.org',GOMAXPROCS='4')
    if sp.check_output([args.go,'env','GOVERSION'],env=env,text=True).strip()!='go1.26.6':
        raise SystemExit('Expected Go 1.26.6')
    image=output/'image'
    installer=image/'ChatGPT Drop Installer.app/Contents'
    resources=installer/'Resources'
    payload=resources/'ChatGPT Drop.app/Contents'
    runtime=resources/'runtime'
    shutil.copytree(src/'disk', image)
    shutil.copytree(src/'installer',installer)
    (runtime/'wheelhouse').mkdir()
    if not args.wheelhouse:
        args.wheelhouse=output/'download'
        sp.run([sys.executable,'-I','-m','pip','--isolated','download','--no-cache-dir','--disable-pip-version-check',
                '--only-binary=:all:','--no-deps','--require-hashes','-r',src/'dependencies/requirements.lock','--dest',args.wheelhouse],check=True)
    for record in json.loads((src/'dependencies/wheels.json').read_text()):
        p=args.wheelhouse/record['file']
        if sha(p)!=record['upstream_sha256']:
            raise SystemExit('Invalid upstream wheel '+p.name)
        shutil.copyfile(p,runtime/'wheelhouse'/p.name)
    sdk=sp.check_output(['xcrun','--sdk','macosx','--show-sdk-path'],text=True).strip()
    def swift(name,files,frameworks):
        binary={'ChatGPTDrop':payload,'ChatGPTDropInstaller':installer}[name]/'MacOS'/name
        binary.parent.mkdir()
        sp.run(['xcrun','swiftc','-module-cache-path',output/'swift-cache','-sdk',sdk,'-target','x86_64-apple-macosx15.0','-O',
                *frameworks,*[src/'swift'/file for file in files],'-o',binary],check=True)
    swift('ChatGPTDrop',['ChatGPTDropApp.swift','StartupIdentity.swift'],['-framework','AppKit','-framework','Security'])
    swift('ChatGPTDropInstaller',['ChatGPTDropInstaller.swift','InstallerOutcome.swift'],['-framework','AppKit'])
    sp.run([args.go,'build','-buildvcs=false','-mod=readonly','-trimpath','-ldflags=-s -w','-o',runtime/'chatgpt-drop-tsnet','./cmd/chatgpt-drop-tsnet'],env=env,cwd=src/'tsnet',check=True)
    sp.run([args.go,'mod','verify'],env=env,cwd=src/'tsnet',check=True)
    for f in [resources/'install_or_update.command',resources/'uninstall.command',resources/'python-discovery.zsh',resources/'build-runtime.zsh',runtime/'send-to-chatgpt-drop.sh',payload/'Resources/chatgpt-drop-core']:
        sp.run(['/bin/zsh','-n',f],check=True)
    for p in (installer/'Info.plist',payload/'Info.plist',*(src/'finder/Send to ChatGPT Drop.workflow/Contents').glob('*')):
        sp.run(['/usr/bin/plutil','-lint',p],check=True)
    sp.run(['/bin/zsh',resources/'build-runtime.zsh',sys.executable,runtime,output/'runtime'],check=True)
    verify(src)
    inventory={str(f.relative_to(image)):sha(f) for f in sorted(image.rglob('*')) if f.is_file()}
    (output/'build-hashes.json').write_text(json.dumps(inventory,indent=2)+'\n')
    print('Unsigned development build only. Installer enforces original team signatures. Do not install.')
if __name__=='__main__':
    main()
