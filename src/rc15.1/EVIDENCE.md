# Build 16 · Evidence / Dovezi

Release artifact · [v0.9.0-rc15.1](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1) · 23,051,823 bytes · SHA-256 `ddd457567e63320621f61475559e2434d0434918c250d0c50a410dfb3e948074`. The original tag e529004a9a4b917497fc21f14d38e312d1ea811e points to documentation. This recovery was made later. Build commands are in [README](README.md) and [build.py](build.py). All results below apply to this scope only.

| Claim / Afirmație | Source and test | Result, 13 December 2026 |
|---|---|---|
| GUI and installer | [Swift](swift/), [identity](swift/StartupIdentity.swift), [outcomes](swift/InstallerOutcome.swift), [checks](tests/offline.py) | Intel native compile. 28/28 GUI and 26/26 installer file-backed Mach-O sections equal to release. Account lookup and outcomes checked with synthetic inputs. |
| Startup | [Launcher](installer/Resources/runtime/core_launcher.py), [health](installer/Resources/runtime/startup_health.py), [drivers](tests/rc15-update-fix/) | Historical series of 10 startup, 8 lifecycle and 2 stale-evidence cases. Lifecycle fixture used an earlier launcher. No fresh production Update. |
| Python | [Discovery](installer/Resources/python-discovery.zsh), [venv](installer/Resources/build-runtime.zsh), [wheels](dependencies/wheels.json), [tests](tests/portability/) | 12 downloaded file hashes checked. Native MacPorts passed. Other distributions need independent clean installations. Original cffi and cryptography native members were re-signed for release. |
| Finder, transfer and READY | [Workflow](finder/), [scripts](installer/Resources/), [engine](installer/Resources/runtime/chatgpt_drop.py), [offline](tests/offline.py) | Plists and copy stage verified. A simulated same-size corruption prevented READY. Frozen resume and clipboard text passed. No live transfer. |
| Embedded transport | [Go helper](tsnet/), [linked modules and notices](dependencies/go-linked.json) | Go 1.26.6, tailscale.com v1.102.3, 31 linked modules. Recovered original plus historical masking matched 13/13 sections. The staged source uses a documentation address and a relocated module, with 4/13 matching. No connection test. |
| Branding | [PNG and generator](branding/), [Pillow](dependencies/branding.json) | Rebuilt ICNS matched SHA-256 `846f90b733bb941bfaf33c53ed0c9a06e663e13b302d8d853e685747221cbff3`. |
| Reader, retention, mirror | [Contract](server/CONTRACT.md), [offline](tests/offline.py) | 15 read-only tool declarations, concurrent ZIP reads, path negatives, SHA, 168h boundary and mocked sync passed. Server configuration observed read-only. No live deletion test. |

**Release limits** · The signed original and the local builds have separate identities. Code signatures, tickets and disk metadata are outside the section comparison. The transfer engine promotes its temporary name before final read-back. READY waits for verification. Full pre-promotion verification remains open. macOS 15 is a build target. Apple Silicon, Python from the OS alone and cloud Claude operation are unverified.

**Limite** · Buildul local nesemnat permite verificarea surselor. Semnăturile Apple și imaginea DMG originală nu sunt reproduse. Datele de test din octombrie sunt istorice. Se cer verificări separate pentru instalare pe sisteme curate, revenire și transfer real. Redenumirea temporarului precede verificarea finală. READY este condiționat de verificare.

### Historical fixtures / Teste istorice

Only `tests/offline.py` is part of the default run. Archive drivers expect a disposable project tree, with tests copied into `rc15-update-fix/tests`, the built installer under `rc15-update-fix/source`, an empty `rc15-update-fix/output`, and a fresh environment at `portability/tests/notarized wheel runtime/venv`. Compile the GUI as in build.py with `-D ISOLATED_TEST` to `rc15-update-fix/tests/ChatGPTDropTest`. The lifecycle driver requires authorized signing via CDT_SIGN_IDENTITY. The separate portability drivers target build 15. Use only a disposable account on an isolated test Mac after reviewing launch, signing and process-control actions. Do not run these drivers on a working installation.
