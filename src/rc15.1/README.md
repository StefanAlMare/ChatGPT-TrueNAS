# ChatGPT Drop · 0.9.0-rc15.1 · macOS Intel

**English** · Recovered source for inspection and local compilation of build 16. The [October preview](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1) is the existing signed distribution. This directory produces an unsigned development copy. Keep it outside Applications. Signing and team checks remain active. Use is subject to the [project license](https://github.com/StefanAlMare/ChatGPT-TrueNAS/blob/main/LICENSE.md) and third-party notices.

**Română** · Sursele recuperate permit verificarea și compilarea locală a buildului 16. Versiunea distribuită și semnată este [preview-ul din octombrie](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1). Copia rezultată este nesemnată. Păstrați-o în afara directorului Applications. Verificarea semnăturii rămâne activă. Respectați licența proiectului și condițiile componentelor terțe.

## Build and tests / Compilare și teste

Use Intel macOS 15+ with Xcode selected, a standard external CPython 3.14 x86_64 with pip, venv, SSL and ensurepip, and Go 1.26.6. MacPorts 3.14.10 was tested on macOS 26.7.3, Xcode 26.6, Swift 6.3.3, SDK 26.5. The installer probes MacPorts, python.org and Homebrew. It needs one compatible interpreter and creates its own environment. Removing that interpreter can break the environment. The SDK and interpreter are separate prerequisites.

Pe Mac Intel este necesar un Python 3.14 compatibil, instalat separat. MacPorts a fost testat nativ. Pentru python.org și Homebrew s-au verificat căile și alegerea simulată. Python furnizat doar de sistem și Apple Silicon nu sunt configurații validate. Rulați comenzile din acest director cu un Python compatibil și un director de lucru nou. Folosiți o copie verificată a surselor.

[Go archive](https://go.dev/dl/go1.26.6.darwin-amd64.tar.gz) · SHA-256 `08b65a63f244115121ced6c3b55ad38d801a7442acad5c949a17aad84ae6d684`. Go verifies modules using [go.sum](tsnet/go.sum). The first run downloads public modules and the 12 wheels in [requirements.lock](dependencies/requirements.lock). To reuse validated local caches set GOPROXY=off and pass `--wheelhouse /path/to/verified-wheels`. Keep the module cache available. No developer account is required for this build.

```sh
shasum -a 256 -c SHA256SUMS
work="$(mktemp -d)"
python3.14 -IB build.py "$work/build" --go "$(command -v go)"
"$work/build/runtime/venv/bin/python" -IB tests/offline.py desktop
python3.14 -I -m venv "$work/reader"
"$work/reader/bin/python" -I -m pip --isolated install --only-binary=:all: --require-hashes -r dependencies/reader-mac.lock
"$work/reader/bin/python" -IB tests/offline.py server
```

Read `build-hashes.json` in the output directory. It covers the image tree, excluding the separate test environment. Keep the exact existing .icns files for the build. Optional generation from the original PNG uses [Pillow](dependencies/branding.lock) in the separate environment.

```sh
"$work/reader/bin/python" -I -m pip --isolated install --only-binary=:all: --require-hashes -r dependencies/branding.lock
"$work/reader/bin/python" -IB branding/generate_platform_icons.py --source branding/chatgpt-drop-icon-source.png --out "$work/icons"
iconutil -c icns "$work/icons/ChatGPTDrop.iconset" -o "$work/icons/ChatGPTDrop.icns"
cmp "$work/icons/ChatGPTDrop.icns" installer/Resources/ChatGPTDrop.icns
```

The commands operate in disposable directories and never run Install, Update or Uninstall. For rollback leave the installed application, service, runtime, configuration, queue, journals, identity, Keychain and backups intact. Discard only the disposable output after inspection. Use the existing verified rollback for a managed installation.

Comenzile nu lansează installerul. Pentru revenire păstrați instalarea și backupul existent. Nu înlocuiți aplicația sau identitățile cu rezultatul compilării. [Evidence and limitations / Dovezi și limite](EVIDENCE.md) · [Reader and Drive / Retenție și sincronizare](server/CONTRACT.md).
