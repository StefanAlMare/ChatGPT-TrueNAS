# Claims and evidence / Afirmații și dovezi

Updated / Actualizat: 2026-12-14.

The public main tree was inventoried on this date. It contains documentation, release metadata and a historical publication command, but no complete buildable implementation. **Independent unsigned compilation and restore have been demonstrated from recovered private sources on Intel macOS.** The reviewed public source import is still pending; the signed release artifact has not been reproduced bit-for-bit.

| Capability / Funcție | Current evidence / Dovezi | Remaining gate / Ce lipsește |
|---|---|---|
| Finder Quick Action, SMB, embedded tsnet, batch verification | [Architecture](ARCHITECTURE.md), [Protocol](PROTOCOL.md), [RC15.1](../releases/v0.9.0-rc15.1.md) | Publish recovered sanitized source and build recipe; verify bytes and SHA before temporary-name promotion, not only after promotion |
| Reader and Drive fallback | [Routes](ROUTES.md), [Setup](SETUP.md) | Publish Reader source and tests; verify current connector access |
| 168-hour retention and mirror deletion | [Status](STATUS.md), [Setup](SETUP.md); historical October 8 evidence | 168h cleaner and scheduled PUSH/SYNC observed active; publish source and test live expiry propagation |
| RC15.1 packaging | [Release record](../releases/v0.9.0-rc15.1.md), [validation record](../releases/v0.9.0-rc15.1-validation.json) | Unsigned native build repeated with 34/34 matching files; signed packaging, final-launcher lifecycle and full native E2E still open |
| Claude Desktop/cloud | Integration in development; installed local prototype did not complete MCP handshake | No new exposed ports or mandatory SSH tunnel; same clipboard; authorized Reader or Drive; parallel read isolation and actual content tests |
| Universal installer | [Design](UNIVERSAL_INSTALLER.md), [Acceptance](ACCEPTANCE_INSTALLER.md) | Implementation and native validation |

Owner reports that tested ChatGPT Drop scenarios work very well as of December 13; installed build 16 identity and signatures were checked natively by the recovery agent. Full scenario coverage remains open. The recovery retained 859 protected file/link entries unchanged.

For each future release: publish source revision, build instructions, dependency versions, tests, artifact bytes and SHA-256, known limitations and rollback. Never represent a design or historical report as a fresh test. Do not publish private infrastructure identifiers, keys or user batch data.

Română: sursele complete au fost recuperate și compilate nesemnat în privat; inventarul public nu le conține încă. Fiecare funcție va fi legată de sursa publicabilă, rețeta de compilare și dovezi. Integrarea Claude este în dezvoltare, nu o funcție validată. Politica de utilizare rămâne proprietară; vezi [licența](../LICENSE.md).
