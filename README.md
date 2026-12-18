# RS PRO RS-KEL2050 - Python GUI Remote Controller

Interfaccia grafica open-source sviluppata in Python per il controllo remoto del carico elettronico programmabile DC **RS PRO RS-KEL2050** (serie Korad KEL2000) tramite collegamento **USB/Seriale** o **Ethernet LAN (UDP)**, compatibile nativamente con **macOS**, **Linux** e **Windows**.

<p align="center">
  <img src="./logo.png" width="200" alt="RS PRO RS-KEL2050 project logo">
</p>

## Panoramica

Questo progetto fornisce una GUI desktop moderna progettata per semplificare il controllo remoto del carico elettronico programmabile **RS PRO RS-KEL2050** (fino a **80 V / 85 A / 1200 W**), offrendo un'alternativa open-source e multipiattaforma al software ufficiale Windows/LabVIEW.

È pensato per laboratori, banchi prova, maker e test su alimentatori o batterie, con supporto nativo per **USB CDC** (**macOS** senza driver aggiuntivi, **Linux**, **Windows**) e **Ethernet LAN (UDP porta 18190)**.

## Screenshot

### Overview

Vista principale con stato di connessione, **LED di heartbeat** della comunicazione, modalità attiva, indicatori `INPUT ON/OFF` e polarità, misure live (`V`, `I`, `P`, `Temp`), contatore software **`Ah` / `Wh`**, grafico **Live Trend** in tempo reale, setpoint memorizzati, preset rapidi personalizzabili e **Live CSV Data Logger** con intervallo configurabile.

<p align="center">
  <img src="./assets/Screenshot-Overview.png" width="1000" alt="Overview screenshot of the RS-KEL2050 controller GUI">
</p>

### Modes & Tests

Sezione dedicata ai test dinamici (`:DYN`, `*TRG`), ai profili di scarica batterie (`:BATT`, `:BATT:TIM?`, `:BATT:CAP?`), alle impostazioni di sistema e sicurezza (`BEEP`, `Key Lock`, `Auto-Lock Keys on Connect/Disconnect`, `Remote Sense COMP`, `Safe Disconnect`, `Auto-Stop` su inversione polarità o sovratemperatura), alle memorie interne (`*SAV` / `*RCL` 1–100) e alla modifica dei **limiti di protezione hardware** (`OVP`, `OCP`, `ORP`, `OPP`).

<p align="center">
  <img src="./assets/Screenshot-Modes.png" width="1000" alt="Modes and Tests page screenshot">
</p>

### Sequence / Timer

Scheduler integrato per programmare sequenze temporizzate automatiche: ogni step può impostare `CC`, `CV`, `CR`, `CW`, `SHORT` oppure `OFF` (pausa) per una durata definita, con ripetizione ciclica, `Safe Stop` automatico, **Sweep / Ramp Wizard** per generare rampe automatiche ed export/import JSON.

<p align="center">
  <img src="./assets/Screenshot-Sequence.png" width="1000" alt="Sequence and Timer page screenshot">
</p>

### Advanced & SCPI

Console SCPI manuale con log TX/RX dedicato ai comandi utente (il polling di monitoraggio in background rimane silenzioso per mantenere leggibile l'ultimo comando inviato).

<p align="center">
  <img src="./assets/Screenshot-Advanced.png" width="1000" alt="Advanced SCPI console screenshot">
</p>

## Funzionalità principali

- **Doppia interfaccia di connessione:** supporto nativo **USB / Serial** (rilevamento automatico `VID_0416:PID_5011`) ed **Ethernet (UDP)** sulla porta `18190`.
- **Controllo completo:** modalità **CC**, **CV**, **CR**, **CW** e **SHORT** (con conferma di sicurezza dedicata) e gestione `INPUT ON/OFF`.
- **Monitoraggio e Grafico Live:** tensione, corrente, potenza, temperatura del dissipatore, allarme **inversione di polarità**, **LED di attività comunicazione**, contatore software **`Ah` / `Wh`** e grafico **Live Trend** su `tk.Canvas` (zero dipendenze pesanti).
- **Sicurezza in laboratorio:** `Safe Disconnect` (`INPUT OFF` automatico alla disconnessione), conferma in uscita se il carico è attivo, `Auto-Lock Keys on Connect/Disconnect` (blocco/sblocco automatico del tastierino fisico), e `Auto-Stop` su inversione polarità o sovratemperatura configurabile.
- **Limiti hardware:** lettura e modifica dei limiti superiori (`:VOLT:UPP`, `:CURR:UPP`, `:RES:UPP`, `:POW:UPP`).
- **Preset rapidi:** personalizzabili per ogni modalità (salvati in `~/.rs_kel2050_presets.json`).
- **Sequence / Timer & Sweep Wizard:** automatizzazione profili a step temporizzati, generatore di rampe I-V/V-I e import/export JSON.
- **Live CSV Data Logger:** registrazione con intervallo configurabile (`Live`, `1 s`, `2 s`, `5 s`) e colonne `timestamp`, `elapsed_s`, `mode`, `input_on`, `active_setpoint`, `voltage_V`, `current_A`, `power_W`, `temp_C`, `reverse_polarity`, `ah`, `wh`.
- **Supporto test Dynamic (`:DYN`), Battery Discharge (`:BATT`) e memorie `*SAV` / `*RCL`.**
- **Tema adattivo:** interfaccia desktop Tkinter/ttk con tema **System / Light / Dark** automatico (`darkdetect`) e supporto HiDPI su Windows.

## Struttura del progetto

```text
rs-kel2050-gui-controller/
├── rs_kel2050/
│   ├── __init__.py
│   ├── client.py          # Client SCPI thread-safe (USB Serial & Ethernet UDP/TCP)
│   ├── sequence.py        # SequenceRunner, validazione JSON e Sweep Wizard
│   ├── storage.py         # Preset e Live CSV Data Logger esteso
│   ├── theme.py           # Palette Light/Dark, font, stili ttk e HiDPI
│   └── ui/
│       ├── app.py         # Finestra principale, polling, sicurezza e code UI
│       ├── widgets.py     # MetricTile, CommLed e LiveChart
│       ├── overview.py    # Pagina Overview
│       ├── modes.py       # Pagina Modes & Tests
│       ├── sequence.py    # Pagina Sequence / Timer
│       └── advanced.py    # Console SCPI
├── tests/
│   ├── test_kel2050_client.py
│   └── test_sequence.py
├── rs_kel2050_gui.py      # Entrypoint applicazione
├── kel2050_client.py      # Wrapper retrocompatibile
├── build_macos.sh
├── installer/windows/setup.iss
└── .github/workflows/release.yml
```

## Requisiti

### Software

- Python 3.10+
- `pyserial`
- `Pillow`
- `darkdetect`

### Hardware

- Carico elettronico programmabile **RS PRO RS-KEL2050** (o modello compatibile serie Korad KEL2000)
- Cavo USB **oppure** cavo Ethernet (collegamento diretto o su rete locale, porta UDP `18190`)

## Installazione da sorgente

1. Clonare la repository:

   ```bash
   git clone https://github.com/LucarVicti/rs-kel2050-gui-controller.git
   cd rs-kel2050-gui-controller
   ```

2. Creare un ambiente virtuale e installare le dipendenze:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Su Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Avviare l'applicazione:

   ```bash
   python3 rs_kel2050_gui.py
   ```

> Su macOS, se `tkinter` non fosse incluso nell'installazione Python di sistema, installare Python dal sito ufficiale `python.org` oppure via Homebrew (`brew install python-tk`).

## Releases & Build eseguibili

Nella sezione [Releases](../../releases) del repository sono disponibili sia i pacchetti portatili che gli installer nativi pronti all'uso:

- **Windows:** `rs_kel2050_gui_windows_setup.exe` (installer guidato) e `rs_kel2050_gui_windows-portable.zip` (portatile)
- **macOS Apple Silicon (`arm64`):** `rs_kel2050_gui_macos_arm64.dmg` (immagine disco drag & drop) e `rs_kel2050_gui_macos_arm64.zip`
- **macOS Intel (`x86_64`):** `rs_kel2050_gui_macos_intel.dmg` (immagine disco drag & drop) e `rs_kel2050_gui_macos_intel.zip`
- **Linux (`amd64` / `x86_64`):** `rs_kel2050_gui_linux_amd64.deb` (pacchetto Debian/Ubuntu) e `rs_kel2050_gui_linux.zip` (portatile)

Il repository include il workflow GitHub Actions (`.github/workflows/release.yml`) che esegue i test unitari e compila automaticamente tutti i pacchetti e gli installer al push di un tag `v*` (o manualmente dalla tab *Actions* di GitHub). Su macOS è inoltre disponibile lo script `./build_macos.sh`.

## Guida rapida

### Connessione USB / Seriale
1. Collegare il carico elettronico al computer tramite USB.
2. Avviare il programma e lasciare **Interface** su `USB / Serial`.
3. La porta seriale del dispositivo (`VID_0416&PID_5011`, es. `COM8` su Windows o `/dev/cu.usbmodem...` su macOS) viene selezionata automaticamente.
4. Verificare baud rate (`115200` di default) e line ending (`LF \n`), poi premere **Connect**.

### Connessione Ethernet (UDP)
1. Collegare il carico elettronico via cavo Ethernet (es. IP di fabbrica `192.168.1.100`, subnet `255.255.255.0`, porta `18190`).
2. Selezionare **Interface** -> `Ethernet (UDP)`.
3. Inserire IP/Host (`192.168.1.100`) e Port (`18190`), quindi premere **Connect**.

## Note tecniche

- **macOS senza driver:** l'interfaccia USB del carico RS-KEL2050 (`SHENZHEN KORAD TECHNOLOGY Co., Ltd.`, `VID_0416`, `PID_5011`) utilizza la classe standard **USB CDC**. Su macOS (`AppleUSBCDC`) e Linux (`cdc_acm`) è riconosciuta nativamente dal kernel senza bisogno di driver di terze parti.
- **Linux:** potrebbe essere necessario aggiungere il proprio utente al gruppo `dialout` (`sudo usermod -aG dialout $USER`) per accedere alla porta `/dev/ttyACM*`.
- **Ethernet UDP:** il firmware RS-KEL2050 risponde ai pacchetti UDP inviando la risposta verso la porta `18190` locale; assicurarsi che la porta `18190/UDP` non sia bloccata dal firewall locale.
- **Funzione SHORT:** imposta lo stato `CHOICE SHORT` sul carico; richiede conferma esplicita prima dell'attivazione e il cortocircuito controllato ai morsetti viene applicato solo quando si attiva `INPUT ON`.

## Test

```bash
python3 -m unittest discover -s tests -t . -v
```

## Disclaimer

Questo progetto non è ufficialmente affiliato, sponsorizzato o supportato da RS Components o Korad Technology.

## Licenza

Questo progetto è distribuito sotto licenza **GNU General Public License v3.0**.
Vedere il file `LICENSE` per il testo completo.
