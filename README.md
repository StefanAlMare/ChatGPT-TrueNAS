<div align="center">

# ChatGPT-TrueNAS
### ChatGPT Drop

**Send once. Keep control of your data. Analyze only what matters.**

[Download RC15.1 preview](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1) · [Installation](docs/INSTALLATION.md) · [Sources and evidence](docs/CLAIMS_AND_EVIDENCE.md) · [Română](README.ro.md)

`Intel macOS preview` · `Read-only Reader` · `7-day retention` · `Claude in development`

</div>

---

## One action. Your storage.

Select files in Finder, choose **Send to ChatGPT Drop**, then paste the verified batch message into your AI assistant. ChatGPT is the existing workflow; Claude integration targets the same experience without changing the Quick Action or opening new ports.

**14 December 2026** · [Build RC15.1 from the recovered source](src/rc15.1/README.md) · [SHA-256 manifest](src/rc15.1/SHA256SUMS) · [Tests and limits](src/rc15.1/EVIDENCE.md)

The owner reports good results in the scenarios tried on Intel macOS. The installed app, runtime and Finder action matched preview build 16. The published sources support a local unsigned build. The notarized October download is unchanged. Full native acceptance and Claude Desktop/cloud integration remain open.

[Română](README.ro.md) · [Why we built it](docs/ORIGIN.md) · [Route diagrams](docs/ROUTES.md) · [Set up storage](docs/SETUP.md) · [Chat/Work handover](docs/HANDOVER.md) · [History](HISTORY.md) · [Rights and security](docs/RIGHTS.md) · [Credits](docs/CREDITS.md)



**[Download RC15.1 — Update & Keychain Fix, notarized preview →](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1)** — Intel macOS, privacy-sanitized, proprietary non-commercial preview.

**ChatGPT-TrueNAS** hosts the documentation, reproducibility sources and downloads for **ChatGPT Drop**, the macOS app. The project is independent of OpenAI, Apple, GitHub, Tailscale and iXsystems.

## Universal Installer (design phase)

A guided setup will cover official ChatGPT installation, ChatGPT Drop, TrueNAS, generic NAS and other storage, secure Reader/MCP access and retention. This **is not yet part of the RC15.1 app**.

[Full English guide](docs/UNIVERSAL_INSTALLER.md) · [Complete Romanian guide](docs/UNIVERSAL_INSTALLER.ro.md) · [Hardware and storage](docs/HOSTING_AND_STORAGE.md) · [Security](docs/SECURITY_INSTALLER.md) · [Technical contract](docs/WIZARD_CONTRACT.md) · [Acceptance tests](docs/ACCEPTANCE_INSTALLER.md)

## Why it exists

We started with a practical problem: repeatedly uploading ZIPs, logs, code snapshots and other large files into ChatGPT conversations uses file-upload/storage allowances and duplicates the same data. The project aims to **avoid consuming ChatGPT file-upload/storage quota unnecessarily**, not to avoid consuming tokens. The original bytes still occupy the owner's NAS (and, if enabled, the Drive mirror); content retrieved for analysis still consumes model context, tool calls and tokens. No “unlimited quota” claim is made.

We examined existing file-drop/cloud integrations and attempted ways to read NAS data inside ChatGPT. Some tools or connectors appeared in Work/Codex but not ordinary Chat/Projects. A useful file-transfer mechanism was **not automatically a usable ChatGPT read path**. This led to two independent routes: verified file delivery **to storage** and controlled content access **from storage to ChatGPT**. [Read the decision history](docs/ORIGIN.md).

## Three different mechanisms — not one tunnel

| Purpose | Primary | Fallback / lifecycle |
| --- | --- | --- |
| **1. Upload from Mac** | Finder Quick Action → ChatGPT Drop → direct SMB → owner-controlled NAS | Private embedded Tailscale/tsnet → the **same** NAS SMB service when direct SMB is unavailable; failed batches remain resumable |
| **2. Read in Chat/Work** | Read-only TrueNAS Reader through an authorized MCP connector; ZIP member/chunk inspection at source | Configured Google Drive `ChatGPT Project Bridge` mirror, direct category/date/batch traversal; full object transfer only as last resort |
| **3. Clean up** | Batch UTC timestamp + 168 hours → TrueNAS scheduled cleaner | TrueNAS Cloud Sync `PUSH + SYNC` propagates deletions to Drive; retain permanent backups **outside** the expiring batch tree |

**Tailscale connects the Mac to the NAS.** Reader or Drive access depends on the current session. In [RC15.1](src/rc15.1/installer/Resources/runtime/chatgpt_drop.py), the app checks destination size after renaming the temporary file. It checks SHA-256 by default, but a configuration option can disable that check. READY reflects the checks enabled for that batch. The diagram shows the default settings.

### Data-flow map

```mermaid
flowchart TD
    F["Finder → ChatGPT Drop"] --> S{"SMB direct available?"}
    S -->|Yes| N["TrueNAS / NAS: ChatGPT-Live"]
    S -->|No| T["Embedded private Tailscale / tsnet"]
    T --> N
    N --> V["Verify BYTES + SHA-256 → READY"]
    N --> R{"Reader/MCP available in Chat or Work?"}
    R -->|Yes| M["Read-only Reader: ZIP members and chunks"]
    R -->|No| D["TrueNAS Cloud Sync → Google Drive mirror"]
    D --> P["Drive connector: category/date/batch"]
    M --> A["Relevant source content → ChatGPT"]
    P --> A
    N -.-> X["168h retention → delete batch"]
    X -.-> Y["PUSH + SYNC → propagate deletion to Drive"]
```

The three independently configured layers are **upload, content reading, and retention**. The detailed diagrams also show failure/retry and the rule against full-archive transfer by default.

[**View the three GitHub-rendered diagrams →**](docs/ROUTES.md)

## How to use the reference macOS workflow

1. Select files in Finder → **Quick Actions → Send to ChatGPT Drop**. Original files stay in place.
2. The app freezes the queued files as one batch. It uploads through the selected SMB route and verifies the final destination using the configured checks. An interrupted upload keeps the batch journal for retry.
3. On success, it places **BATCH + PATH + BYTES + SHA256** in the clipboard.
4. Paste the message into Chat or Work **with Reader/MCP or Drive access enabled**. Prefer listing and reading source members/parts; do not copy a complete large ZIP into the conversation when source inspection works.
5. The server can automatically remove managed batches after **seven days**, independently from the Mac application.

[TrueNAS setup](docs/SETUP.md) · [Ordinary NAS and local-drive roadmap](docs/SETUP.md) · [Exact handover protocol for new Chat and Work](docs/HANDOVER.md)

## Current status · 14 December 2026

**RC15.1 fixes startup after Update:** the GUI now uses the configured SMB account, consistently with the installer and Python engine. Startup verification distinguishes the app, helper and engine using fresh evidence for each launch. It never automatically creates an alternative `user` credential.

| Area | Verified state |
| --- | --- |
| **Newest prerelease** | **[ChatGPT Drop 0.9.0-rc15.1 — Update & Keychain Fix](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1)**, build 16, Intel x86_64 |
| **Signing and notarization** | Developer ID; Apple **Accepted** for app, installer and DMG; tickets stapled and validated; Gatekeeper accepts all three |
| **Repair tests** | [October records](releases/v0.9.0-rc15.1-validation.json) cover 10 startup, 8 installation and rollback, and 2 stale-evidence cases. The lifecycle fixture used an earlier launcher. |
| **Python** | External standard **CPython 3.14**. MacPorts 3.14.8 and 3.14.10 tested natively. [Discovery](src/rc15.1/installer/Resources/python-discovery.zsh) supports python.org and Homebrew paths. Neither distribution has full native acceptance. |
| **Still to validate** | Clean signed installation/rollback, final launcher lifecycle, full real transfer, pre-promotion integrity verification, python.org/Homebrew, macOS 15 and other computers |
| **Existing installation** | RC15.1 build 16 identified on Intel macOS; native signatures verified and 859 protected file/link entries unchanged during recovery |
| **[RC15.1 source](src/rc15.1/)** | The original recovery reproduced 34 unsigned files twice. The public export removes identifying metadata. [Build](src/rc15.1/build.py) · [Dependencies](src/rc15.1/dependencies/) · [Offline tests](src/rc15.1/tests/offline.py). Signed DMG byte parity remains unverified. |
| **TrueNAS Reader and retention** | Read-only observation confirmed active 168-hour cleaner and scheduled PUSH/SYNC; live expiry propagation not newly tested |
| **Other platforms and destinations** | Apple Silicon, Windows/Linux and generic NAS unvalidated; local/external backends and universal wizard unimplemented |

DMG: **23,051,823 bytes** · SHA-256: `ddd457567e63320621f61475559e2434d0434918c250d0c50a410dfb3e948074`.

[What changed and why](releases/v0.9.0-rc15.1.md) · [Installation](docs/INSTALLATION.md) · [Python compatibility](docs/COMPATIBILITY.md) · [Detailed status](docs/STATUS.md) · [Release identity](docs/RELEASE.md) · [Roadmap](docs/ROADMAP.md)

## Free for personal use · prior consent for commercial use

Source expressly published for reproducibility may be inspected, compiled and run privately for personal, non-commercial use. Commercial deployment or integration into a commercial product requires notifying the owner and obtaining explicit prior written consent. [License](LICENSE.md).

**Official binaries may be used free of charge for personal, educational and other non-commercial purposes. Commercial/business use requires prior written approval**, as do repackaging, resale, redistribution, paid hosting, white-label/OEM integration and use of proprietary code in other products. The private development repository remains private. Some owner-authored Python files are readable inside the official preview DMG: viewing them does **not** grant a source-reuse license. Third-party licenses and mandatory statutory rights remain intact.

Publishing on GitHub **does not make the product open-source**. GitHub users can view/fork public materials under GitHub's Terms. The owner authorizes the **privacy-sanitized, signed RC15.1 preview** and the historical sanitized RC14 V8 preview for public distribution; its readable runtime source does **not** grant derivative code rights. Private repository content, credentials, signing keys and personal logs are not part of the publication.

[Binding terms and permissions](LICENSE.md) · [Publishing/acceptance levels](docs/RIGHTS.md) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## Project team

Project owner: @StefanAlMare. ChatGPT (OpenAI), AI-assisted project management and engineering. Codex (OpenAI), source recovery and native engineering assistance. Claude (Anthropic), credited for actual integrated contributions when accepted.

**Initiative, product direction and acceptance decisions:** [@StefanAlMare](https://github.com/StefanAlMare). **Technical research, drafting and development assistance:** ChatGPT (OpenAI), used as an AI assistant under the project owner's direction. This credit does not imply an OpenAI partnership, copyright transfer or endorsement. See [credits](docs/CREDITS.md).

**Naming notice:** “ChatGPT” is an OpenAI trademark. The current project/app names must be reviewed against [OpenAI's branding guidelines](https://openai.com/brand/) before public software distribution; no trademark permission or endorsement is claimed.

[Report a sanitized issue](https://github.com/StefanAlMare/ChatGPT-TrueNAS/issues) · [See full technical history](HISTORY.md)
