# Changelog

## v1.1.0

### Nuove funzionalità
- **Connessione Ethernet (UDP):** supporto nativo LAN sulla porta `18190` con selettore `USB / Serial` ↔ `Ethernet (UDP)` nella barra superiore.
- **LED di attività comunicazione:** indicatore luminoso lampeggiante nella tile `Connection` per verificare in tempo reale la continuità del polling (verde pulsante = attivo, rosso = errore, spento = disconnesso).
- **Grafico Live integrato (`Live Trend`):** plot in tempo reale su `tk.Canvas` per `Voltage`, `Current`, `Power` e `Temp` senza dipendenze esterne.
- **Contatore software `Ah` / `Wh`:** integrazione continua durante `INPUT ON` con pulsante `Reset Ah/Wh`.
- **Live CSV Data Logger esteso:** aggiunte colonne `elapsed_s`, `active_setpoint`, `reverse_polarity`, `ah`, `wh` e intervallo di campionamento configurabile (`Live`, `1 s`, `2 s`, `5 s`).
- **Pannello Limiti Hardware (`:UPP`):** lettura e modifica di `OVP`, `OCP`, `ORP`, `OPP` direttamente dalla tab `Modes & Tests`.
- **Sweep / Ramp Wizard:** generatore automatico di sequenze a rampa nella tab `Sequence / Timer`.
- **Sicurezza laboratorio:**
  - Conferma esplicita e stile dedicato per la modalità `SHORT`.
  - `Auto-Lock Keys on Connect/Disconnect` (blocca il tastierino fisico alla connessione e lo sblocca automaticamente alla disconnessione/chiusura).
  - `Safe Disconnect` (`INPUT OFF` automatico alla disconnessione) e conferma in chiusura se `INPUT ON`.
  - `Auto-Stop` automatico su `reverse_polarity` o sovratemperatura configurabile.

### Miglioramenti & Fix
- Architettura modularizzata nel pacchetto `rs_kel2050/` (`client`, `sequence`, `storage`, `theme`, `ui/`).
- Thread-safety su `open()`/`close()` in `KEL2050Client`, gestione terminatore `\r` in `query_raw()`, logging `<TIMEOUT>` in `query_text()`, `ProtocolError` in `decode_status()`, validazione numerica setter e supporto context manager.
- Handshake di connessione asincrono in worker thread (niente freeze GUI), rilevamento disconnessione fisica USB/rete nel polling, drenaggio non bloccante di `ui_queue` e limite righe log SCPI.
- Fix handle leak `winreg` su Windows, supporto HiDPI su Windows e layout adattivo con scrollbar automatica coerente con il tema Light/Dark.
- Rimozione dei binari compilati dal tracking Git (`release/` in `.gitignore`) ed esecuzione automatica di `unittest` (16 test) nella pipeline CI GitHub Actions.
