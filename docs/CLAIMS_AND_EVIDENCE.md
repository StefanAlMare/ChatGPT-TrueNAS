# Claims and evidence / Afirmații și dovezi

**14 December 2026 · 14 decembrie 2026**

[RC15.1 sources](../src/rc15.1/) · [Build guide / Compilare](../src/rc15.1/README.md) · [Manifest](../src/rc15.1/SHA256SUMS) · [Test record / Verificări](../src/rc15.1/EVIDENCE.md) · [October preview](../releases/v0.9.0-rc15.1.md)

The recovered sources support an unsigned Intel macOS build of preview 16. The October tag identifies the earlier documentation and distribution. The existing [notarized DMG](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1) is unchanged. The local build has its own identity and cannot reproduce Apple's signatures, tickets or disk metadata.

**Limita RC15.1** · Aplicația verifică destinația **după** redenumirea fișierului temporar. Opțiunea `verify_remote_sha256` poate dezactiva verificarea conținutului. READY depinde de verificările configurate. Publicarea acestor surse documentează versiunea istorică. Installerul din octombrie rămâne neschimbat.

| Capability / Funcție | Implementation and evidence / Surse și dovezi | Remaining gate / Ce lipsește |
|---|---|---|
| GUI, installer and startup | [Swift](../src/rc15.1/swift/), [installer](../src/rc15.1/installer/Resources/install_or_update.command), [launcher](../src/rc15.1/installer/Resources/runtime/core_launcher.py), [challenge](../src/rc15.1/installer/Resources/runtime/startup_health.py), [October tests](../src/rc15.1/tests/rc15-update-fix/) | The original lifecycle fixture had an earlier launcher. Clean signed installation and rollback on another Mac remain open. |
| Finder, SMB and embedded tsnet | [Workflow](../src/rc15.1/finder/), [queue helper](../src/rc15.1/installer/Resources/runtime/send-to-chatgpt-drop.sh), [engine](../src/rc15.1/installer/Resources/runtime/chatgpt_drop.py), [Go helper](../src/rc15.1/tsnet/cmd/chatgpt-drop-tsnet/main.go), [checks](../src/rc15.1/tests/offline.py) | RC15.1 promotes the temporary file before read-back. `verify_remote_sha256` can disable the hash check. Require mandatory size and SHA-256 checks before and after promotion in a successor, then real transfer and recovery trials. |
| Python and dependencies | [Discovery](../src/rc15.1/installer/Resources/python-discovery.zsh), [runtime](../src/rc15.1/installer/Resources/build-runtime.zsh), [lock](../src/rc15.1/dependencies/requirements.lock), [wheel inventory](../src/rc15.1/dependencies/wheels.json), [portability tests](../src/rc15.1/tests/portability/) | MacPorts CPython 3.14 was exercised on Intel. Physical python.org and Homebrew installations and other platforms remain open. |
| Reader and Drive | [Reader](../src/rc15.1/server/mcp/truenas_reader.py), [contract](../src/rc15.1/server/CONTRACT.md), [routes](ROUTES.md), [test dependencies](../src/rc15.1/dependencies/reader-mac.lock) | Isolated concurrent reads and SHA verified. Actual connector access depends on the client and authorization. |
| 168-hour retention | [Cleaner](../src/rc15.1/server/retention/chatgpt_live_retention.py), [tests](../src/rc15.1/tests/offline.py), [setup](SETUP.md) | UTC expiry boundary and simulated sync passed. A scheduled PUSH/SYNC job was observed. Live deletion propagation requires separate validation. |
| Release and branding | [Build](../src/rc15.1/build.py), [original PNG](../src/rc15.1/branding/chatgpt-drop-icon-source.png), [generator](../src/rc15.1/branding/generate_platform_icons.py), [validation](../releases/v0.9.0-rc15.1-validation.json) | Rebuilt ICNS matched. Signed DMG byte parity and full native acceptance remain open. |
| Claude Desktop/cloud | Integration in development. The original local prototype did not complete its MCP handshake. | Verify actual file contents and session isolation on authorized clients. |
| Universal installer | [Design](UNIVERSAL_INSTALLER.md) · [Acceptance](ACCEPTANCE_INSTALLER.md) | Implementation and native validation. |

## Publication record / Registrul publicării

The 13 December recovery produced 34 identical image files in two independent unsigned builds. For the public export, the signer name was removed from the disk note and internal Git references from the RC14 base manifest. Only those two text files changed in the new 34-file image. A third-party test previously classified as a notice was excluded and the [Go attribution index](../src/rc15.1/dependencies/go-linked.json) corrected. All 31 linked modules retain license texts. The public Apple team check in the installer is unchanged. No signing material is included.

Exportul din 14 decembrie păstrează codul și grafica recuperate. Compilarea Intel nesemnată și testele izolate au trecut. Dintre cele 34 de fișiere rezultate, 32 coincid cu verificarea anterioară. Cele două diferențe sunt nota de pe disc și manifestul istoric curățate de date de identificare. Sumele pachetelor originale și ale celor semnate sunt distincte. Consultați [licențele Go](../src/rc15.1/dependencies/go-notices/), [versiunile și sumele Go](../src/rc15.1/tsnet/go.sum) și [notificările terților](../THIRD_PARTY_NOTICES.md).

SHA-256 · [91-file source manifest / Manifest de 91 de fișiere](../src/rc15.1/SHA256SUMS) · `e46d988f180c4e4010cfdc292b770608e6dea5940e7658e427de092d5bcad99c`

The owner reports good operation in tested scenarios. Recovery verified build 16 and 859 protected entries. Further releases must identify the precise source revision, build, dependencies, tests, artifact checksums, limitations and rollback.

[License §3a](../LICENSE.md) permits private personal non-commercial compilation of these expressly published sources. Commercial use and redistribution require prior permission under the project terms. Independent upstream rights remain intact. [Rights / Drepturi](RIGHTS.md).
