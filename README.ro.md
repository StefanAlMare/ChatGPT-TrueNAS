<div align="center">

# ChatGPT-TrueNAS
### ChatGPT Drop

**Trimite o singură dată. Păstrează controlul datelor. Analizează doar ce contează.**

[Descarcă preview-ul RC15.1](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1) · [Instalare](docs/INSTALLATION.md) · [Dovezi și surse](docs/CLAIMS_AND_EVIDENCE.md) · [English](README.md)

`macOS Intel preview` · `Reader read-only` · `Retenție 7 zile` · `Claude în dezvoltare`

</div>

---

## O singură acțiune. Date în stocarea ta.

Selectezi fișierele în Finder, alegi **Send to ChatGPT Drop**, apoi lipești mesajul verificat în asistentul AI. ChatGPT este fluxul existent; integrarea Claude urmărește aceeași experiență, fără modificarea acțiunii rapide sau deschiderea de porturi noi.

**13 decembrie 2026:** titularul raportează funcționare foarte bună în scenariile încercate; aplicația, componentele runtime și acțiunea Finder au fost identificate nativ ca RC15.1 build 16. Compilarea nesemnată și restaurarea independentă au fost demonstrate în privat; acceptanța completă și publicarea surselor rămân deschise. Integrarea Claude Desktop/cloud este în dezvoltare, nu disponibilă ca funcție validată. [Stadiu și dovezi](docs/CLAIMS_AND_EVIDENCE.md).

[English](README.md) · [De ce a apărut](docs/ORIGIN.md) · [Schemele traseelor](docs/ROUTES.md) · [Configurare](docs/SETUP.md) · [Handover Chat/Work](docs/HANDOVER.md) · [Istoric](HISTORY.md) · [Drepturi și securitate](docs/RIGHTS.md) · [Credite](docs/CREDITS.md)



**[Descarcă RC15.1 — Update & Keychain Fix, preview notarizat →](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1)** — macOS Intel, curățat de date private, licență proprietară necomercială.

### Proiectul următor — Universal Installer (ÎN PROIECTARE)

**[Ghid complet de instalare în română →](docs/UNIVERSAL_INSTALLER.ro.md)** · **[Versiunea engleză](docs/UNIVERSAL_INSTALLER.md)** · **[TrueNAS, alte NAS-uri, discuri și cloud](docs/HOSTING_AND_STORAGE.md)** · **[Securitate detaliată](docs/SECURITY_INSTALLER.md)** · **[Contractul wizardului](docs/WIZARD_CONTRACT.md)** · **[32 de teste de acceptare](docs/ACCEPTANCE_INSTALLER.md)**.

Fluxul începe cu aplicația oficială ChatGPT pe calculator și continuă cu ChatGPT Drop, alegerea stocării, Reader read-only, autorizarea conectorului, teste cap-coadă și retenție sigură. **Documentele definesc produsul de construit, nu pretind că installerul generalist este deja implementat în RC15.1.**

**ChatGPT-TrueNAS** este proiectul public de documentație și distribuție. **ChatGPT Drop** este denumirea actuală a aplicației pentru Apple/macOS. Proiect independent, neafiliat oficial OpenAI, Apple, GitHub, Tailscale sau iXsystems.

## De ce l-am creat

Pornim de la o problemă concretă: încărcarea repetată în conversații a unor arhive ZIP mari, loguri, surse și diagnostice ocupă cota de încărcări/stocare din ChatGPT și duplică aceleași date. Dorim **să evităm consumarea inutilă a cotei de fișiere ChatGPT**, nu să eliminăm costul token-urilor. Fișierul întreg ocupă în continuare spațiu pe propriul NAS (și pe Google Drive, dacă alegem oglindirea). Fragmentele citite consumă context, apeluri de instrumente și token-uri.

Am explorat aplicații existente de tip drop/cloud și transporturi spre ChatGPT. Unele integrări puteau fi accesate în Work/Codex, dar nu în Chat obișnuit sau Projects. Am descoperit că **transferul fișierului și posibilitatea ca ChatGPT să-l citească sunt două probleme diferite**. [Istoricul deciziilor](docs/ORIGIN.md).

## Trei mecanisme distincte

| Scop | Calea principală | Alternativă |
| --- | --- | --- |
| **1. Mac → stocare** | Finder → ChatGPT Drop → SMB direct → NAS propriu | Tailscale/tsnet privat integrat → **același** SMB de pe NAS când ruta directă nu merge |
| **2. Stocare → Chat/Work** | TrueNAS Reader exclusiv citire, prin MCP autorizat; analiză ZIP pe membri/fragmente | Oglindă Google Drive `ChatGPT Project Bridge`, traversare directă categorie/dată/batch; transfer integral doar în ultimă instanță |
| **3. Ștergere după 7 zile** | ID batch UTC + 168 ore → curățare automată TrueNAS | Cloud Sync `PUSH + SYNC` propagă ștergerile în Drive; backupurile permanente se păstrează în afara arborelui temporar |

**Tailscale rezolvă transportul Mac → NAS**, nu îi oferă singur lui ChatGPT acces la SMB. **READY/verde** înseamnă doar că întregul lot a fost transferat și verificat, nu că ChatGPT l-a citit.

### Schema fluxului de date

```mermaid
flowchart TD
    F["Finder → ChatGPT Drop"] --> S{"SMB direct disponibil?"}
    S -->|Da| N["TrueNAS / NAS: ChatGPT-Live"]
    S -->|Nu| T["Tailscale / tsnet privat integrat"]
    T --> N
    N --> V["Verificare BYTES + SHA-256 → READY"]
    N --> R{"Reader/MCP disponibil în Chat sau Work?"}
    R -->|Da| M["Reader read-only: membri ZIP / fragmente"]
    R -->|Nu| D["Cloud Sync TrueNAS → oglindă Google Drive"]
    D --> P["Conector Drive: categorie/dată/batch"]
    M --> A["Conținut relevant la sursă → ChatGPT"]
    P --> A
    N -.-> X["Retenție 168h → ștergere batch"]
    X -.-> Y["PUSH + SYNC → ștergere propagată în Drive"]
```

Cele trei niveluri configurate independent sunt **transferul, citirea și retenția**. Schemele detaliate includ și tratarea erorilor, reluarea și evitarea descărcării integrale a arhivelor.

[**Vezi schemele complete, cu alternative →**](docs/ROUTES.md)

## Cum se folosește

1. Selectezi fișiere în Finder → **Quick Actions → Send to ChatGPT Drop**; originalele rămân pe loc.
2. Aplicația stabilește lotul, transferă prin SMB privat și verifică fiecare fișier la destinație prin **BYTES + SHA-256**. Întreruperile păstrează jurnalul și copiile de lucru pentru reluare.
3. La succes, pune în clipboard **BATCH + PATH + BYTES + SHA256**.
4. Lipești mesajul într-un Chat sau Work unde Reader/MCP ori Drive este conectat. Asistentul trebuie să citească membrii sau fragmentele relevante direct la sursă, nu să descarce implicit arhive întregi.
5. TrueNAS poate elimina automat batch-urile gestionate după **7 zile**, independent de aplicația de pe Mac.

[Configurare TrueNAS](docs/SETUP.md) · [NAS obișnuit / disc propriu](docs/SETUP.md) · [Protocol de predare către orice Chat sau Work](docs/HANDOVER.md)

## Stadiul real · 14 decembrie 2026

**RC15.1 corectează pornirea după Update:** interfața folosește acum contul SMB din configurație, la fel ca installerul și motorul Python. Verificarea urmărește separat aplicația, helperul și motorul, cu dovezi proaspete pentru fiecare lansare. Nu creează automat parola unui cont alternativ `user`.

| Domeniu | Stare confirmată |
| --- | --- |
| **Cel mai nou pre-release** | **[ChatGPT Drop 0.9.0-rc15.1 — Update & Keychain Fix](https://github.com/StefanAlMare/ChatGPT-TrueNAS/releases/tag/v0.9.0-rc15.1)**, build 16, Intel x86_64 |
| **Semnare și notarizare** | Developer ID; Apple **Accepted** pentru aplicație, installer și DMG; ticket-uri atașate și validate; Gatekeeper acceptă toate trei |
| **Teste de reparație** | **20 cazuri izolate PASS:** 10 de pornire, 8 de instalare/rollback, 2 pentru dovezi vechi; Keychain simulat, fără parola SMB reală |
| **Python** | Fără dependență de Homebrew; CPython standard **3.14 extern** necesar. MacPorts **3.14.8 testat nativ**; detectarea Python oficial/Homebrew păstrată, fără teste native noi pe acestea |
| **Ce rămâne de verificat** | Instalare semnată separată și rollback, lifecycle pe launcherul final, transfer real complet, integritate înaintea promovării, python.org/Homebrew, macOS 15 și alte calculatoare |
| **Instalația existentă** | RC15.1 build 16 identificat pe macOS Intel; semnături verificate nativ și 859 intrări protejate nemodificate în timpul recuperării |
| **Recuperarea surselor** | Două construcții native nesemnate cu 34 fișiere identice; publicarea surselor în pregătire. DMG-ul semnat nu a fost reprodus bit cu bit |
| **TrueNAS Reader și retenție** | Observație read-only: curățare activă la 168 ore și PUSH/SYNC programat; propagarea efectivă a expirării nu a fost retestată |
| **Alte platforme și destinații** | Apple Silicon, Windows/Linux și NAS generic nevalidate; backend local/extern și wizard universal neimplementate |

DMG: **23,051,823 octeți** · SHA-256: `ddd457567e63320621f61475559e2434d0434918c250d0c50a410dfb3e948074`.

[Ce s-a schimbat și de ce](releases/v0.9.0-rc15.1.md) · [Instalare](docs/INSTALLATION.md) · [Compatibilitate Python](docs/COMPATIBILITY.md) · [Stadiu detaliat](docs/STATUS.md) · [Identitatea release-ului](docs/RELEASE.md) · [Roadmap](docs/ROADMAP.md)

## Gratuit în interes propriu · acord prealabil pentru uz comercial

Sursele publicate explicit pentru reproducere pot fi inspectate, compilate și rulate în interes propriu, necomercial. Implementarea comercială sau integrarea într-un produs comercial necesită înștiințarea titularului și acordul său explicit, scris și prealabil. [Licență](LICENSE.md).

**Oricine poate utiliza gratuit binarul oficial în scop personal, educațional ori alt scop necomercial. Utilizarea comercială/profesională necesită acord scris în prealabil.** Aceeași regulă se aplică redistribuirii, revânzării, găzduirii plătite, integrării OEM, derivatelor și reutilizării codului proprietar în alte produse. Repository-ul de dezvoltare rămâne privat; fișierele Python lizibile în DMG nu primesc licență de reutilizare. Licențele terțe și drepturile legale obligatorii sunt respectate.

Publicarea pe GitHub **nu transformă proiectul în open-source**. Materialele publice pot fi vizualizate și *forked* în condițiile GitHub. Titularul permite distribuirea **preview-ului RC15.1 curățat, semnat și notarizat**, precum și a variantei istorice RC14 V8 SANITIZED, chiar dacă unele fișiere Python rămân lizibile, **fără a autoriza reutilizarea codului în alte produse**. Nu publicăm chei, credențiale, jurnale private ori repository-ul intern.

[Licență și permisiuni](LICENSE.md) · [Niveluri de securitate/acceptare](docs/RIGHTS.md) · [Politică securitate](SECURITY.md) · [Componente terțe](THIRD_PARTY_NOTICES.md)

## Echipa proiectului

Proprietar: @StefanAlMare. ChatGPT (OpenAI), management și dezvoltare asistată AI. Codex (OpenAI), recuperare surse și inginerie nativă asistată. Claude (Anthropic), contribuții tehnice creditate după integrare și acceptanță.

**Inițiativă, conducerea proiectului și decizii de acceptare:** [@StefanAlMare](https://github.com/StefanAlMare). **Asistență la cercetare, dezvoltare și redactare:** ChatGPT (OpenAI), utilizat ca asistent AI sub conducerea titularului proiectului. Mențiunea nu înseamnă parteneriat, transfer de drepturi sau susținere oficială din partea OpenAI. [Credite detaliate](docs/CREDITS.md).

**Atenție la denumire:** „ChatGPT” este marcă OpenAI. Numele actual al proiectului și al aplicației necesită evaluare în raport cu [regulile de marcă OpenAI](https://openai.com/brand/) înainte de distribuția publică a produsului.

[Trimite un raport fără date private](https://github.com/StefanAlMare/ChatGPT-TrueNAS/issues) · [Istoric integral](HISTORY.md)
