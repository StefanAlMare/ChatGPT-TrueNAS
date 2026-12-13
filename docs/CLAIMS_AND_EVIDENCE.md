# Claims and evidence / Afirmații și dovezi

Updated / Actualizat: 2026-12-13.

The public main tree was inventoried on this date. It contains documentation, release metadata and a historical publication command, but no complete buildable implementation. **Independent compilation is not yet demonstrated.** The private development tree remains the source of truth pending sanitization and source reconciliation.

| Capability / Funcție | Current evidence / Dovezi | Remaining gate / Ce lipsește |
|---|---|---|
| Finder Quick Action, SMB, embedded tsnet, batch verification | [Architecture](ARCHITECTURE.md), [Protocol](PROTOCOL.md), [RC15.1](../releases/v0.9.0-rc15.1.md) | Publish sanitized source, pinned dependencies, build recipe, native regression evidence |
| Reader and Drive fallback | [Routes](ROUTES.md), [Setup](SETUP.md) | Publish Reader source and tests; verify current connector access |
| 168-hour retention and mirror deletion | [Status](STATUS.md), [Setup](SETUP.md); historical October 8 evidence | Publish cleaner and sanitized sync contract; revalidate live configuration |
| RC15.1 packaging | [Release record](../releases/v0.9.0-rc15.1.md), [validation record](../releases/v0.9.0-rc15.1-validation.json) | Independent build and full native E2E |
| Claude Desktop/cloud | Integration in development; installed local prototype did not complete MCP handshake | No new exposed ports or mandatory SSH tunnel; same clipboard; authorized Reader or Drive; parallel read isolation and actual content tests |
| Universal installer | [Design](UNIVERSAL_INSTALLER.md), [Acceptance](ACCEPTANCE_INSTALLER.md) | Implementation and native validation |

Owner reports that tested ChatGPT Drop scenarios work very well as of December 13; installed build identity and full scenario coverage have not been independently established.

For each future release: publish source revision, build instructions, dependency versions, tests, artifact bytes and SHA-256, known limitations and rollback. Never represent a design or historical report as a fresh test. Do not publish private infrastructure identifiers, keys or user batch data.

Română: inventarul public nu conține încă sursele complete compilabile. Fiecare funcție va fi legată de sursa publicabilă, rețeta de compilare și dovezi. Integrarea Claude este în dezvoltare, nu o funcție validată. Politica de utilizare rămâne proprietară; vezi [licența](../LICENSE.md).
