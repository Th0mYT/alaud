# Registro delle decisioni

> RESEARCH, ROADMAP e HANDOFF, citati qui, sono note di lavoro non pubblicate.

Formato: **ID, titolo, stato** (proposta / accettata / superata), data, contesto, decisione, alternative scartate, conseguenze.

---

## D-001 App locale separata da Claude Code. Accettata (2026-10-30)
- **Contesto:**
  - gli hook di Claude Code non possono riscrivere il prompt (`UserPromptSubmit` aggiunge solo contesto o blocca);
  - `/voice` fa solo dettatura, senza anteprima né risposta parlata;
  - si lavora su dati riservati.
- **Decisione:** un'app locale gestisce STT, pulizia, anteprima e TTS; Claude Code resta invariato e comunica tramite hook.
- **Alternative scartate:**
  - solo hook con `say`: niente anteprima, qualità vocale bassa;
  - solo `/voice`: niente anteprima né voce in uscita, e l'audio passa dai servizi Anthropic.
- **Conseguenze:** serve un canale locale hook → app e una strategia di consegna del testo.

## D-002 Repository separato. Accettata (2026-10-30)
- **Decisione:** il progetto vive in `claude-voice-local`, indipendente da altri progetti.

## D-003 sherpa-onnx come libreria unica per VAD, STT, TTS e parola chiave. Proposta (TTS confermato il 2026-11-01)
- **Motivo:** una sola dipendenza offline per tutto, modelli ONNX, binding Python e Swift.
- **Alternative:** whisper.cpp o MLX-Whisper per lo STT, Piper standalone per il TTS.
- **Da verificare:** prestazioni su M1 Max, voci italiane disponibili, qualità di Whisper turbo tramite sherpa-onnx rispetto a whisper.cpp con Metal.

## D-004 Prototipo in Python, versione rifinita in Swift. Superata da D-021 (2026-11-24)
- **Motivo:** velocità di sviluppo nel prototipo; Swift per un'app nativa nella barra dei menu.
- **Alternativa:** Swift subito (più lento a iterare).

## D-005 Consegna: terminale nel prototipo, senza terminale come obiettivo. Proposta
- **Prototipo:** strategia A (incollare nella sessione attiva), per non cambiare abitudini.
- **Obiettivo:** strategia B (`claude -p` con ripresa della sessione).
- **Agent SDK:** solo dopo aver verificato l'autenticazione con l'abbonamento.

## D-006 Riassunto vocale iniettato solo a voce attiva. Accettata (2026-10-30)
- **Decisione:** l'istruzione "termina con Riassunto vocale:" non va nel CLAUDE.md globale; la aggiunge l'hook `UserPromptSubmit` solo quando l'app è in ascolto.
- **Motivo:** non sporcare le sessioni scritte a tastiera né gli altri progetti.

## D-007 Hook sempre silenziosi in caso di errore. Accettata (2026-10-30)
- **Decisione:** se l'app è spenta o non risponde entro 300 ms, gli hook escono con 0 senza output.
- **Motivo:** la voce è un'aggiunta; non deve mai rallentare o rompere Claude Code.

## D-008 Default solo in `config.toml`, override in `config.local.toml`. Accettata (2026-11-01)
- **Decisione:**
  - `config.toml` nella radice è l'unica fonte dei default, ogni chiave commentata;
  - `config.local.toml` (escluso da git) o il file indicato da `CVL_CONFIG` sovrascrive chiave per chiave;
  - il caricatore (`src/cvl/config.py`) rifiuta chiavi sconosciute, tipi errati, `server.host` non di loopback e `cleanup.ollama_url` non locale.
- **Motivo:** un solo posto per i valori, nessun default duplicato nel codice, principi di sicurezza imposti al caricamento.
- **Alternative scartate:** default nelle dataclass (valori sparsi nel codice); librerie esterne come pydantic (dipendenza non necessaria per ora).

## D-009 Manifest `models.toml` con checksum fissati dopo il primo download. Accettata (2026-11-01)
- **Decisione:** lo script `scripts/download_models.py` legge `models.toml` (nome, scopo, URL, tipo di archivio, dimensione, sha256). Se lo sha256 è vuoto scarica e stampa quello calcolato, da fissare a mano dopo aver verificato il modello; se è fissato e non coincide, si ferma senza lasciare residui. Estrazione con il filtro `data` di `tarfile` (blocca path traversal).
- **Motivo:** i modelli definitivi non sono ancora scelti (domande 4 e 5), ma lo script serve già in fase 1.
- **Alternative scartate:** rimandare lo script alla fase 1; elenco dei modelli scritto nel codice.

## D-010 sherpa-onnx bloccato alla serie 1.x per le voci Piper. Superata da D-014 (2026-11-01)
- **Contesto:** da sherpa-onnx 2.0 espeak-ng non è più incluso; per le voci Piper (VITS) bisogna passare i fonemi con `GenerationConfig.phoneme_codepoints` usando un fonetizzatore esterno (es. `piper_phonemize`). Con la 2.0.1 le voci si caricano ma la sintesi non produce audio (vedi RESEARCH).
- **Decisione:** `sherpa-onnx>=1.12,<2`, che usa ancora espeak-ng interno (`data_dir` = `espeak-ng-data` dell'archivio).
- **Alternative scartate (per ora):** fonetizzatore esterno con sherpa-onnx 2.x: dipendenza in più, disponibilità per macOS arm64 e Python 3.13 da verificare, rischio di fonemi diversi da quelli usati in addestramento da Piper.
- **Conseguenze:** da rivalutare se servono correzioni della 2.x o se si sceglie Kokoro; il porting in Swift (D-004) dovrà affrontare lo stesso tema.
- **Nota (2026-11-01):** con Python 3.13 uv ha trovato per la 1.13.8 solo il sorgente; i metadati del sorgente non dichiarano `sherpa-onnx-core`, che fornisce `libonnxruntime.dylib`, quindi l'import falliva. `sherpa-onnx-core` è ora dichiarato esplicitamente in `pyproject.toml` con gli stessi limiti.

## D-011 Lettura vocale a frasi, in memoria, interrompibile a blocchi. Accettata (2026-11-01)
- **Decisione:**
  - `src/cvl/speaker.py`: un thread per enunciato; il testo è diviso in frasi, la frase successiva si sintetizza mentre la precedente suona (coda di 2);
  - uscita con `sounddevice` (PortAudio), PCM a 16 bit scritto in blocchi da `tts.block_ms` (20 ms); lo stop si controlla tra un blocco e l'altro e scarta il buffer (`abort`);
  - un nuovo `speak()` interrompe quello in corso;
  - ripiego su `say -v Alice` se la voce Piper non si carica; il testo passa da stdin (`-f -`), lo stop termina il processo.
- **Motivo:** principio "nessun audio su disco"; prima voce entro la sintesi della prima frase invece che dell'intero testo; interruzione entro un blocco più la latenza del dispositivo.
- **Alternative scartate:** file WAV + `afplay` (audio su disco, stop meno preciso); callback di streaming di sherpa-onnx (richiede numpy, API da verificare); sintesi dell'intero testo prima di suonare (latenza maggiore).

## D-012 Dizionario di pronuncia per i termini inglesi. Accettata (2026-11-01)
- **Contesto:** la voce Piper legge con le regole italiane di espeak-ng: "file" diventa "fìle" (segnalato dall'utente).
- **Decisione:** `pronunciation.toml` (radice, percorso in `[paths] pronunciation`) con riscritture alla pronuncia italiana ("file" → "fail"), applicate da `src/cvl/pronunciation.py` prima della sintesi Piper; parole intere, in un solo passaggio, espressioni lunghe prima; chiavi minuscole indipendenti dalle maiuscole, chiavi con maiuscole esatte ("API" ≠ "api"). Non si applica al ripiego `say`. `cvl say --raw` lo esclude per confronto.
- **Alternative scartate:** fonemi espliciti di espeak (`[[...]]`, supporto in sherpa-onnx da verificare e illeggibile da tarare); voce inglese per i termini inglesi (cambio di voce a metà frase); nessun intervento.
- **Conseguenze:** il dizionario va tarato a orecchio e cresce con l'uso; la pulizia del riassunto (modulo `summary`) avverrà prima del dizionario.

## D-013 Pronuncia corretta prima del server; normalizzazione del testo indipendente dal motore. Accettata (2026-11-01)
- **Contesto:** l'utente vuole passare al server solo quando ciò che arriva scritto è pronunciato correttamente. Il dizionario fisso (D-012) copre solo le parole elencate.
- **Decisione:**
  - criterio di uscita: le frasi di `scripts/pronunciation_samples.txt` (riassunti tipici di Claude) suonano corrette all'ascolto dell'utente (`scripts/check_pronunciation.py --speak`);
  - passo 1 (fatto): `SpeechNormalizer` in `src/cvl/pronunciation.py`: simboli → dizionario → regole per termini tecnici (sigle lette lettera per lettera, `snake_case`/`kebab-case`/`camelCase` spezzati, nomi di file con "punto", versioni, sequenze senza vocali). Tutti i dati linguistici in `pronunciation.toml` (`[spoken]`, `[letters]`, `[symbols]`, `[words]`);
  - passo 2 (da fare): parole inglesi non presenti nel dizionario, riconosciute in automatico. Motore e tecnica da scegliere con una prova d'ascolto: fonemi iniettati (sherpa-onnx 2.x con `phoneme_codepoints`, o Piper diretto con `[[ ]]`) oppure riscrittura automatica da fonemi inglesi; strato appreso con memoria.
- **Motivo:** la normalizzazione serve con qualunque motore; la scelta del motore dipende da una verifica non ancora fatta.
- **Alternative scartate:** passare subito a sherpa-onnx 2.x (richiede di rifare anche la fonetizzazione italiana, rischio di peggiorare l'italiano).

## D-014 sherpa-onnx 2.x con fonemi nostri; parole inglesi da CMU. Accettata (2026-11-01, scelta dell'utente, confermata dalla sonda)
- **Decisione:** superare D-010 tornando a sherpa-onnx 2.x e passare alla voce i fonemi (`GenerationConfig.phoneme_codepoints`):
  - parole italiane: espeak-ng come libreria (pacchetto `espeakng-loader`, chiamato con ctypes), voce `it`, fonemi IPA;
  - parole inglesi: CMU Pronouncing Dictionary (`cmudict`), fonemi ARPAbet con accento, adattati ai suoni italiani con una tabella in `pronunciation.toml`;
  - riconoscimento della lingua: nei nomi di variabili, funzioni e file una parola presente in CMU è inglese; nella frase serve anche che sia più frequente in inglese che in italiano (`wordfreq`);
  - il dizionario manuale e le regole di D-013 restano e hanno la precedenza.
- **Motivo:** controllo parola per parola della pronuncia; copre le parole inglesi mai viste.
- **Da verificare prima di accettarla** (`scripts/probe_sherpa2.py`): formato di `phoneme_codepoints`; `espeakng-loader` su macOS arm64 e Python 3.13; qualità dell'italiano fonetizzato da noi rispetto a sherpa 1.x; simboli prodotti presenti nell'inventario della voce paola.
- **Alternative scartate:** sherpa 1.x con riscritture automatiche (meno precise); Piper diretto (cambio di motore, licenza GPL).
- **Esito della sonda (2026-11-01):** tutte le verifiche positive (vedi RESEARCH); la frase mista suona "molto meglio" all'ascolto dell'utente.
- **Implementazione:** `src/cvl/english.py` (CMU + suffissi + adattamento, regole in `[english]` di `pronunciation.toml`), `src/cvl/phonemes.py` (espeak-ng via ctypes, punteggiatura reinserita), `PiperVoice` con `phoneme_codepoints=[[...]]`; il normalizzatore marca le parole inglesi e lavora in un solo passaggio, così le riscritture del dizionario non vengono rilette come inglese.
- **Correzioni dopo il primo controllo (2026-11-01):**
  - valore `"@en"` nel dizionario: la parola si legge con i fonemi CMU, perché la riscrittura italiana non può rendere certi suoni ("brènc" → /brˈɛnk/, "bècend" → /bˈɛtʃend/);
  - parole composte assenti da CMU ricostruite da due parole CMU (backend = back + end; la seconda perde l'accento principale);
  - una parola seguita da apostrofo è un'elisione italiana e non è mai inglese ("all'endpoint" era diventato ‹all›);
  - l'italiano accanto a una parola inglese si trasforma in fonemi con una parola di riempimento ("casa") dal lato della parola inglese, poi tolta: da solo espeak lo trattava come fine frase ("in" → /ˈiːn/).

## D-015 Inglese lingua di base, pacchetti di lingua intercambiabili. Accettata (2026-11-01, indicazione dell'utente)
- **Contesto:** l'utente precisa che la lingua di base del progetto è l'inglese; l'italiano è la prima implementazione e l'architettura deve permettere altre lingue.
- **Decisione:**
  - **nucleo inglese** comune (`languages/core.toml` + CMU): il lessico tecnico di Claude Code è inglese per ogni lingua di voce; suffissi e parole composte sono regole inglesi, non italiane;
  - **pacchetto di lingua** per ogni lingua di voce, `languages/<codice>/language.toml`: voce espeak-ng, voce Piper predefinita, voce `say` di ripiego, marcatore del riassunto (D-006), parola di riempimento, `[spoken]`, `[letters]`, `[symbols]`, `[words]` e, per le lingue diverse dall'inglese, `[english]` (adattamento dei fonemi inglesi e soglie); frasi di controllo in `samples.txt`;
  - `config.toml` sceglie solo la lingua (`[language] code`); `[tts] voice` e `fallback_say_voice` vuoti = quelli del pacchetto; il codice lingua serve anche a wordfreq e allo STT;
  - due pacchetti reali: **it** (primo, completo) ed **en** (riferimento: nessuna sezione `[english]`, i termini tecnici li legge direttamente espeak-ng `en-us`).
- **Motivo:** aggiungere una lingua = scrivere un pacchetto, senza toccare il codice; il pacchetto inglese dimostra che l'astrazione regge.
- **Alternative scartate:** solo astrazione con il solo italiano (non dimostra l'astrazione); pacchetto inglese con fonemi CMU tradotti in IPA (rischio di discostarsi dai fonemi con cui la voce inglese è stata addestrata, che vengono da espeak-ng).
- **Conseguenze:** `pronunciation.toml` e `scripts/voice_samples.txt` sono sostituiti da `languages/`; il manifest dei modelli registra la lingua di ogni voce; la voce inglese (`piper-en-lessac-medium`) va scaricata e il suo URL è da verificare.

## D-016 Nucleo vocale indipendente; politiche come strati sopra. Accettata (2026-11-01, scelta dell'utente)
- **Contesto:** la lettura vocale serve anche ad altri: un software che genera testi e vuole solo farli pronunciare, un LLM diverso da Claude.
- **Decisione:**
  - **nucleo vocale** `src/cvl/speech/` (lingue, pronuncia, fonemi, sintesi, uscita audio) senza alcun riferimento a Claude, al server o alla configurazione dell'app: riceve le proprie impostazioni (`SpeechSettings`); `src/cvl/voice.py` le ricava da `config.toml`; un test verifica che il nucleo non importi altri moduli di `cvl`;
  - **una sola regola nel nucleo: l'ultimo testo vince** (un nuovo testo interrompe quello in corso); il nucleo segnala la fine della lettura, così una politica può essere costruita sopra senza toccarlo;
  - strati sopra il nucleo: interfacce (API HTTP locale su 127.0.0.1 con token, lettura in streaming frase per frase per gli LLM), adattatori per sorgente (Claude Code: estrazione del riassunto, pulizia del markdown); in futuro, se servirà, una coda con priorità che offre la stessa interfaccia del nucleo;
  - stesso repository, nucleo in un pacchetto separato.
- **Motivo:** il nucleo resta semplice e riusabile; chi lo usa non eredita regole che non gli servono.
- **Alternative scartate:** livelli di priorità e regole di precedenza dentro il nucleo (complessità non richiesta ora); repository separato (costo di manutenzione prematuro).
- **Ordine di lavoro:** 1) riorganizzazione senza cambi di comportamento; 2) streaming nel nucleo; 3) server HTTP generico, `cvl say` come suo client; 4) adattatore Claude Code (hook Stop, riassunto).
- **Da sistemare al passo 4:** `summary_marker` è ancora nel `[language]` dei pacchetti, ma serve solo all'adattatore Claude Code.
- **Passo 1 (2026-11-01):** moduli spostati in `src/cvl/speech/`; `speech/factory.py` con `SpeechSettings`; `cvl/voice.py`; test `test_speech_boundary.py`.
- **Passo 2 (2026-11-01):** `speech/sentences.py` (divisione in frasi incrementale: una frase è completa quando la segue un'interruzione, così `config.toml` a cavallo di due pezzi non viene spezzato); `Speaker.stream()` e `on_finished`; la pronuncia si applica frase per frase; il ripiego `say` lancia un processo per frase; `cvl say -` legge stdin man mano che arriva.
- **Semplificazione (2026-11-01, indicazione dell'utente):** il passo 3 si riduce a un server con il solo `POST /v1/speak`; streaming via HTTP, motore multilingua per richiesta e `cvl say` come client del server sono rimandati finché non servono. Prima si affronta la fase 2 (ascolto).

## D-017 Scelta del modello STT per confronto al microfono. Accettata (2026-11-22)
- **Decisione:** due candidati, entrambi via sherpa-onnx 2.x (già nel progetto, nessuna dipendenza nuova): **Parakeet TDT 0.6B v3 int8** (465 MB, transducer, punteggiatura) e **Whisper turbo** (538 MB). Si sceglie con `scripts/compare_stt.py`: stesse registrazioni, testo, tempo e WER su frasi con termini tecnici (`languages/<codice>/dictation.txt`). Il vincitore va in `[stt] model`.
- **Moduli:** `src/cvl/audio.py` (microfono in memoria), `src/cvl/stt.py` (file del modello, `Transcriber`, WER); `[stt] num_threads` e `provider` in `config.toml`.
- **Alternative scartate per ora:** Whisper large-v3 (1 GB, più lento; da provare solo se i due candidati deludono); whisper.cpp con Metal (dipendenza nuova); Canary, Qwen3-ASR e altri modelli disponibili in sherpa-onnx (da considerare se servisse).
- **Esito (2026-11-22, 10 frasi italiane, M1 Max, CPU 4 thread):** **Whisper turbo** WER 5,9%, RTF 0,31 (1,3-1,8 s a frase); Parakeet v3 WER 12,7%, RTF 0,033 (0,1-0,2 s a frase). Scelto Whisper turbo: Parakeet sbaglia proprio i termini tecnici (`load underscorconfig`, `nuc` per hook, `config.com`, `a weight` per await), che la pulizia difficilmente recupera; Whisper scrive `load_config` e `config.toml` correttamente. 1,5 s in più restano accettabili, perché prima dell'invio c'è comunque l'anteprima.
- **Errori comuni ai due modelli:** `pytest` (`compai test` / `paio test`), README (`REAM` / `ritmi`), ripetizioni del parlato tenute così come sono. Sono casi per il glossario e la pulizia.
- **Da verificare:** se `provider = "coreml"` riduce la latenza di Whisper; il confronto in inglese (`--language en`).

## D-018 Adattatore Claude Code: hook `Stop` in Python, riassunto lato hook. Accettata (2026-11-23)
- **Decisione:** l'hook `Stop` esegue `<python del progetto> -m cvl.claude_code stop` (percorso assoluto del Python di `.venv`, scritto da `cvl hooks install`). Il modulo estrae il riassunto da `last_assistant_message` e manda solo il testo da leggere a `POST /v1/speak`; il server (`cvl serve`) resta generico e non sa nulla di Claude (D-016). Ogni errore finisce in silenzio con codice 0; timeout `[server] hook_timeout_ms`.
- **Riassunto:** la riga con `[claude_code] summary_marker` (spostato dal `[language]` dei pacchetti: il nucleo vocale non lo usa più); altrimenti l'inizio della risposta in prosa senza markdown, codice, tabelle e URL, tagliato a fine frase entro `[summary] max_chars`. Ripiego Ollama rimandato.
- **Installazione:** `cvl hooks install|uninstall` tocca in `~/.claude/settings.json` solo le voci il cui comando contiene `cvl.claude_code`; mostra il diff e chiede conferma. Il file viene riscritto con indentazione di 2 spazi.
- **Alternative scartate:** script di shell con `jq` e `curl` (la logica del riassunto andrebbe duplicata fuori da Python); `uv run` nel comando dell'hook (avvio più lento); riassunto nel server (lo legherebbe a Claude Code).

## D-019 Istruzione del riassunto con l'hook `UserPromptSubmit`, solo a server vivo. Accettata (2026-11-24)
- **Contesto:** con il solo hook `Stop` Claude non scrive la riga del riassunto, quindi si legge l'inizio della risposta (prova dell'utente del 2026-11-24): nel terminale c'è molto più testo di quello letto.
- **Decisione:** attua D-006.
  - `cvl hooks install` aggiunge anche l'hook `UserPromptSubmit`, che esegue `<python del progetto> -m cvl.claude_code prompt`.
  - Il comando stampa su stdout `[claude_code] summary_instruction` del pacchetto di lingua; Claude Code aggiunge quel testo al contesto (RESEARCH, hook).
  - Stampa solo se `runtime.json` esiste **e** il processo `pid` è vivo (`os.kill(pid, 0)`): un file rimasto dopo un crash non inietta nulla. Altrimenti esce in silenzio (D-007).
  - L'istruzione cita testualmente `summary_marker` (un test lo verifica).
- **Alternative scartate:** richiesta HTTP di prova al server (latenza su ogni prompt, per un'informazione che il pid già dà); istruzione fissa in `~/.claude/CLAUDE.md` (sarebbe attiva anche a voce spenta, contro D-006); `hookSpecificOutput.additionalContext` in JSON (lo stdout semplice basta).

## D-020 App di controllo: icona nell'area di notifica con `pystray`, server nello stesso processo. Accettata (2026-11-24, scelta dell'utente)
- **Contesto:** per usare la voce serviva un terminale aperto con `cvl serve`; l'utente vuole un piccolo programma da avviare, come Ollama o Docker Desktop, **leggero e multipiattaforma** (D-021).
- **Decisione:**
  - `cvl app` mostra un'icona nella barra dei menu (macOS), nell'area di notifica (Windows) o nel vassoio di sistema (Linux) con `pystray`; Pillow disegna l'icona (pallino verde = voce accesa, grigio = spenta, giallo = caricamento), nessun file immagine.
  - Menu: **Voce attiva** (spunta), **Interrompi lettura**, **Esci**; lo stato si legge anche nel suggerimento dell'icona (errori compresi).
  - Voce, server e `runtime.json` si accendono e spengono insieme in `cvl/service.py` (`VoiceService`), condiviso con `cvl serve`: "voce spenta" = nessun `runtime.json`, quindi gli hook tacciono e Claude non riceve l'istruzione del riassunto (D-019).
  - La voce si carica alla prima accensione in un thread a parte (l'icona resta reattiva) e poi resta in memoria; se un altro server vivo possiede `runtime.json`, l'avvio si rifiuta.
  - Voci del menu in italiano nel codice, per ora; nel pacchetto di lingua se servirà un'altra lingua.
- **Alternative scartate:** `rumps` (solo macOS; provato a scrivere, sostituito lo stesso giorno); pagina web locale come pannello (niente icona sempre visibile, il server va comunque avviato); app che avvia `cvl serve` come processo figlio (due processi da sorvegliare).
- **Da verificare:** icona e spunta su macOS, Windows e Linux (su Linux `pystray` richiede AppIndicator o GTK per i menu); assenza dell'icona nel Dock su macOS; aggiornamento dell'icona da un thread diverso da quello dell'interfaccia su macOS.

## D-021 Progetto multipiattaforma: macOS, Windows, Linux. Accettata (2026-11-24, scelta dell'utente)
- **Decisione:** l'obiettivo è funzionare su macOS, Windows e Linux. Si sviluppa e si prova su macOS (M1 Max); nessuna nuova scelta solo-Mac senza un'alternativa per gli altri sistemi.
- **Già multipiattaforma:** sherpa-onnx, sounddevice, espeak-ng (`espeakng-loader`), server HTTP, hook di Claude Code, `pystray`.
- **Ancora solo macOS (da sistemare):** motore `say` e ripiego `fallback_say_voice`; `afplay` in `speech/tts.py`; strategia di consegna A basata su accessibilità/AppleScript (ARCHITECTURE); comando degli hook con `shlex.quote` (su Windows da verificare).
- **Corretto subito:** `runtime.is_alive` usava `os.kill(pid, 0)`, che su Windows termina il processo; su Windows ora usa `OpenProcess`/`GetExitCodeProcess`.
- **Conseguenze:** D-004 (versione rifinita in Swift) superata: la versione rifinita resta in Python.

## D-022 Più sessioni: coda, nome del progetto, voce per progetto, ultimi riassunti. Accettata (2026-11-24, scelta dell'utente)
- **Contesto:** con più finestre di Claude Code il server è uno solo; il nucleo vocale ("l'ultimo testo vince", D-016) faceva interrompere un riassunto dall'altro, senza dire da quale progetto arrivava.
- **Decisione** (tutto in `VoiceService`, sopra il nucleo, che non cambia):
  - **progetto** = nome della cartella `cwd` dell'input dell'hook; `/v1/speak` accetta un campo facoltativo `source` (etichetta generica: il server resta ignaro di Claude);
  - **coda**: un testo alla volta; "Interrompi lettura" svuota la coda e ferma la lettura (ogni testo in coda porta un'epoca, così uno già prelevato non riparte dopo l'interruzione);
  - **nome detto solo quando cambia** rispetto al testo precedente ("claude-voice-local. fatto, …");
  - **voce per progetto**: sottomenu "Progetti" con una spunta ciascuno; i progetti spenti sono scritti in `runtime.json` (`muted`), l'hook `UserPromptSubmit` non chiede loro il riassunto e il server ignora i loro testi;
  - **ultimi riassunti**: sottomenu con gli ultimi `[summary] history` (10) testi, clic = rileggi; **solo in memoria**, mai su disco (principio del progetto).
- **Limiti accettati:** un progetto compare nel menu dopo la sua prima risposta; due cartelle con lo stesso nome sono lo stesso progetto; l'elenco si azzera alla chiusura dell'app.
- **Alternative scartate:** nome del progetto sempre (inutile con una sola finestra); nome solo con più sessioni attive (richiede di seguire le sessioni); interrogazione HTTP del server dall'hook del prompt (latenza; il file di runtime basta).

## D-023 Da "voce per Claude Code" a alaud (prima ai-vox): voce per qualsiasi LLM tramite adattatori. Accettata (2026-11-24, scelta dell'utente)
- **Contesto:** l'utente vuole un'app che, configurata, dia la voce a qualsiasi LLM in modo facile e trasparente. Nucleo vocale, ascolto, server, `VoiceService` e icona sono già indipendenti da Claude (D-016, D-022); legati a Claude Code sono solo `claude_code.py`, `hooks.py`, la sezione `[claude_code]` dei pacchetti di lingua, la consegna prevista in fase 2 e i nomi.
- **Decisione:**
  - interfaccia **`Adapter`**: da dove arrivano le risposte da leggere e dove va il testo dettato; configurazione in `[[adapters]]` di `config.toml`;
  - tre famiglie: **API** (Ollama, LM Studio, servizi compatibili OpenAI: l'app è il client, legge la risposta in streaming, il riassunto si chiede nel prompt di sistema), **agenti con hook** (Claude Code, primo adattatore), **generico** (dettato nella finestra attiva, lettura del testo selezionato o degli appunti);
  - l'istruzione e il marcatore del riassunto diventano opzioni di ogni adattatore (oggi in `[claude_code]`);
  - "Progetti" diventa "Sorgenti" nell'icona;
  - ordine: interfaccia `Adapter` con Claude Code dentro, poi adattatore API provato con Ollama, poi rinomina (pacchetto, comando, repository) in ai-vox, solo quando il secondo adattatore funziona.
  - **aggiornamento (2026-11-25, scelta dell'utente):** il nome è **alaud**; il repository GitHub è già `Th0mYT/alaud`. Restano da rinominare pacchetto Python, comando `cvl` e cartelle utente (`claude-voice-local`), con migrazione dei file esistenti.
- **Principi invariati:** l'audio non lascia il computer; con un LLM in cloud esce solo testo, per scelta esplicita dell'utente nella configurazione.
- **Conseguenze:** la consegna "senza terminale" (prima in fase 3, strategia B) arriva in fase 2 con l'adattatore API; la ROADMAP è riorganizzata di conseguenza.
- **Alternative scartate:** rinominare subito (nessuna prova che l'astrazione regga); restare su Claude Code (contro l'obiettivo dell'utente).
- **Attuazione, primo passo (2026-11-24):**
  - `[[adapters]]` in `config.toml` con `type`, `name`, `enabled`, `summary` e una tabella libera `options` per le chiavi proprie del tipo; in `config.local.toml` l'elenco si sostituisce per intero; tipi sconosciuti e nomi doppi rifiutati;
  - `cvl/adapters/claude_code.py` (hook) e `cvl/adapters/claude_code_hooks.py` (installazione); `cvl/summary.py` con la logica comune del riassunto; nei pacchetti di lingua `[claude_code] summary_marker/summary_instruction` → `[summary] marker/instruction`;
  - `cvl.claude_code` è rimasto come punto d'ingresso per gli hook installati prima, poi rimosso (hook reinstallati dall'utente il 2026-11-24);
  - nessuna classe `Adapter` ancora: con un solo adattatore che vive negli hook non si sa quale interfaccia serva; si definisce insieme all'adattatore API.

## D-024 Distribuzione: prima pacchetto Python con `cvl setup`, poi app autonome. Accettata (2026-11-24, scelta dell'utente)
- **Decisione:**
  - **passo 1:** pacchetto installabile con `uv tool install`; risorse (`config.toml`, `models.toml`, `languages/`) incluse nel pacchetto in `cvl/_data` (`force-include` di hatch) e trovate da `cvl.paths`;
  - **file dell'utente nelle cartelle standard di ogni sistema** (macOS `~/Library/Application Support`, Windows `%APPDATA%`/`%LOCALAPPDATA%`, Linux XDG), calcolate in `cvl/paths.py` senza dipendenze nuove; in `config.toml` un percorso vuoto = quella cartella; dalla cartella del progetto (sviluppo) modelli e risorse restano dove sono;
  - **configurazione utente:** `config.toml` nella cartella di configurazione utente; precedenza `CVL_CONFIG` > `config.local.toml` (solo sviluppo) > configurazione utente > default;
  - **`cvl setup`:** controlla l'ambiente (uscita e ingresso audio, PortAudio, espeak-ng, icona di notifica, permesso del microfono su macOS, Claude Code), scarica i modelli necessari per lingua e funzioni (`--listen` per l'ascolto) dopo conferma, installa gli hook con diff e conferma; `--language` propone di creare la configurazione utente;
  - **modelli mai inclusi nel pacchetto** (voce ≈ 80 MB, Whisper turbo ≈ 1 GB): si scaricano solo quelli che servono;
  - **CI** (GitHub Actions) su macOS, Windows, Linux: lint, tipi, test, build del pacchetto, controllo delle risorse incluse, avvio del pacchetto installato;
  - **passo 2 (dopo):** app autonome con PyInstaller (.app, .exe, Linux) che riusano `cvl setup`.
- **Alternative scartate:** `platformdirs` (dipendenza in più per una quindicina di righe); app autonome subito (più lavoro prima di avere un'installazione funzionante); modelli inclusi (pacchetto da oltre 1 GB).
- **Da verificare:** che `uv build` includa le risorse e che il pacchetto installato funzioni (lo controlla la CI al primo push); nomi dei pacchetti Linux su distribuzioni diverse da Debian/Ubuntu; comportamento su Windows e Linux in uso reale.

## D-025 Icona di controllo: simbolo monocromatico, riga di stato, dettatura negli appunti, impostazioni rapide. Accettata (2026-11-24, scelta dell'utente)
- **Decisione:**
  - **icona monocromatica** disegnata con Pillow (`cvl/tray_icons.py`): onda sonora = voce accesa, onda barrata = spenta, tre puntini = caricamento, microfono = ascolto. Su macOS l'immagine è "template" e il sistema la colora per il tema chiaro o scuro; pystray non lo prevede, quindi `TrayIcon` sovrascrive il metodo interno `_assert_image`. Su Windows e Linux il simbolo è bianco;
  - **riga di stato** in cima al menu (spenta, accesa, "legge: progetto", caricamento, ascolto, ultimo esito o errore), ripetuta nel tooltip; "Interrompi lettura" è attiva solo mentre la voce legge (`VoiceService.current`);
  - **dettatura dall'icona:** "Avvia ascolto" / "Ferma ascolto e copia". Le frasi (`cvl/dictation.py`, la stessa usata da `cvl listen`) vanno negli **appunti** (`cvl/clipboard.py`: `pbcopy`, `clip`, `wl-copy`/`xclip`/`xsel`) e nel sottomenu "Ultima dettatura" (clic = copia di nuovo), solo in memoria. Incollare a mano fa da anteprima finché non c'è la finestra di anteprima (fase 3). Durante l'ascolto la coda dei riassunti è in pausa (`pause`/`resume`) e la lettura in corso si interrompe, così il microfono non sente la voce;
  - **impostazioni rapide** (lingua, voce, velocità) salvate nel file di override attivo (`config.local.toml` in sviluppo, altrimenti la configurazione utente), modificato riga per riga per mantenere commenti e disposizione (`cvl/settings.py`). Se il risultato non è valido si ripristina il testo precedente. Cambiare lingua riporta `[tts] voice` alla voce del pacchetto. Dopo il salvataggio `VoiceService.reload` ricarica la voce; la dettatura si ricarica al successivo avvio.
- **Alternative scartate:** pallino colorato (non segue il tema e non dice lo stato con la forma); `tomli_w` o riscrittura completa del TOML (perde i commenti dell'utente); impostazioni solo per la sessione (scelta dell'utente: salvate); finestra di anteprima subito (è lavoro della fase 3).
- **Da verificare:** il template su macOS (API interna di pystray, da ricontrollare ad ogni aggiornamento di pystray); icona e appunti su Windows e Linux; se la pausa della coda durante l'ascolto è il comportamento giusto all'uso.

## D-026 Kokoro come seconda famiglia di voci, accanto a Piper. Accettata (2026-11-25, scelta dell'utente)
- **Contesto:** all'ascolto Piper paola resta poco naturale; l'utente ha provato Kokoro e preferisce la voce **nicola**.
- **Decisione:**
  - modello `kokoro-multi-lang-v1_0` (sherpa-onnx) nel manifest con `speakers = { it = { im_nicola = 36, if_sara = 35 } }`; in configurazione una voce di un modello multi-voce si scrive `modello:voce`;
  - stesso percorso di Piper: fonemi IPA da espeak-ng e CMU passati con `phoneme_codepoints`; `PiperVoice` riconosce Kokoro da `voices.bin` e usa `sid`;
  - il nucleo vocale (D-016) riceve solo cartella e id (`SpeechSettings.speaker`); la traduzione del nome sta in `cvl/voice.py`;
  - le voci Kokoro compaiono nel menu Voce dell'icona se il modello è scaricato; la voce del pacchetto italiano resta paola finché nicola non è provato a lungo.
- **Alternative scartate:** voci Premium di macOS (solo Mac, contro D-021); modelli più grandi come Chatterbox o XTTS (più lenti, licenze); un campo `[tts] speaker` separato (due chiavi da tenere coerenti).
- **Conseguenze:** primo audio ≈ 1 s invece di ≈ 0,15 s (RESEARCH); 394 MB in più su disco. Da verificare all'uso se la latenza pesa e la pronuncia delle frasi di controllo con nicola.

## D-027 Tasto premi-per-parlare: Option destro tenuto premuto, testo negli appunti. Accettata (2026-11-25, scelta dell'utente)
- **Contesto:** avviare e fermare l'ascolto dal menu dell'icona è lento; l'utente vuole tenere premuto un tasto e trovarsi il testo negli appunti, pronto da incollare.
- **Decisione:**
  - `[hotkey] push_to_talk = "alt_r"` (Option destro su macOS, Alt destro / AltGr altrove); vuoto = disattivato;
  - premuto: parte la dettatura (la coda dei riassunti va in pausa); rilasciato: trascrizione e copia negli appunti, come "Ferma ascolto e copia";
  - un altro tasto premuto mentre è tenuto (⌥ò per @ sulla tastiera italiana) **annulla** la dettatura: niente copia;
  - solo copia, nessun incolla automatico (scelta dell'utente): l'incolla a mano resta l'anteprima (D-025), e l'app non invia tasti ad altre finestre;
  - tastiera globale con `pynput` (macOS, Windows, Linux X11), in `cvl/hotkey.py`; pressione e rilascio passano da un solo thread di lavoro, così un rilascio durante il caricamento dei modelli ferma l'ascolto appena è partito.
- **Alternative scartate:** il tasto P (scriverebbe una p in ogni app e partirebbe a ogni parola); Ctrl+Option+P (scomodo da tenere premuto parlando); F5 (su Mac spesso tasto di sistema, serve Fn); incolla automatico (permesso Accessibilità, incolla nella finestra in primo piano qualunque sia).
- **Conseguenze:** su macOS serve il permesso Accessibilità (pynput controlla `AXIsProcessTrusted`) per il terminale che avvia l'app (in futuro per l'app installata); su Linux Wayland pynput non vede i tasti (da verificare). La domanda aperta 8 di RESEARCH è risolta da questa scelta.

## D-028 Dettatura: modelli precaricati e trascrizione a frasi intere. Proposta (2026-11-26, da confermare all'uso)
- **Contesto:** con `cvl app` la prima dettatura aspetta il caricamento dei modelli, che avviene solo al primo ascolto. Inoltre all'uso Whisper capisce male alcune parole e non mette punteggiatura. `Dictation` trascriveva ogni segmento del VAD da solo, e con `[vad] min_silence_ms = 400` (override locale) ogni pausa breve spezza la frase in pezzi di poche parole, senza contesto.
- **Decisione:**
  - `[stt] preload = true`: `cvl app` carica i modelli di ascolto in background subito dopo la voce, e di nuovo dopo un cambio di impostazioni. Il caricamento passa dallo stesso thread di lavoro della dettatura, quindi un tasto premuto durante il caricamento parte appena i modelli sono pronti;
  - `[stt] max_chunk_s = 25`: nella dettatura dell'icona i segmenti del VAD si uniscono, separati da 0,3 s di silenzio, e si trascrivono insieme fino a 25 s (Whisper legge al massimo 30 s alla volta; il valore è limitato a 0-30). `cvl listen` resta a 0, un segmento alla volta, per stampare frase per frase;
  - stato «Trascrizione…» nell'icona tra il rilascio del tasto e la copia;
  - `scripts/compare_stt.py --providers cpu coreml` confronta i provider sulla stessa registrazione e mostra il testo grezzo, punteggiatura compresa (il WER la ignora).
- **Alternative scartate:** alzare solo `min_silence_ms` (aiuta, ma taglia comunque nelle pause lunghe e ritarda `cvl listen`); trascrivere tutto l'audio registrato senza VAD (si perde il taglio dei silenzi e il limite dei 30 s va gestito a parte); trascrizione a flusso (Whisper offline non la supporta).
- **Conseguenze:** dopo il rilascio del tasto si aspetta la trascrizione dell'ultimo blocco (RTF 0,31 su CPU: circa 1,5 s per 5 s di parlato); i modelli occupano memoria anche se non si detta. **Misurato (2026-11-26, RESEARCH):** CoreML dà la stessa qualità della CPU ma è due volte più lento e carica in 5,4 s invece di 0,8 s: si resta su `provider = "cpu"`. Sulle frasi intere Whisper punteggia quasi sempre, il che conferma che la punteggiatura mancava per i pezzi troppo corti. **Da verificare:** la dettatura reale in `cvl app`. Se la punteggiatura resta scarsa, se ne occuperà il modulo `cleanup` con Ollama.

## D-029 Alaud.app: avviatore leggero di `cvl app` su macOS. Accettata (2026-11-26, scelta dell'utente)
- **Contesto:** il tasto Option destro non registra perché Terminale non ha i permessi Accessibilità e Monitoraggio dell'input (verificato, RESEARCH). L'utente vuole avviare l'app quando serve, senza terminale.
- **Decisione:**
  - `scripts/build_macos_app.py` crea `~/Applications/Alaud.app` (`--dest`, `--force`): `Info.plist` con `io.github.th0myt.alaud`, `LSUIElement` (niente Dock) e `NSMicrophoneUsageDescription`; eseguibile C di poche righe compilato con `xcrun clang` e firmato ad hoc;
  - l'eseguibile entra nella cartella del progetto e avvia `.venv/bin/cvl app` **come processo figlio** (`posix_spawn`), inoltra i segnali e aspetta: restando padre, l'app è il "processo responsabile" e i permessi del sistema vanno ad Alaud, non a Python o a Terminale;
  - uscita di `cvl app` su `/dev/null` (nulla su disco); per il debug si lancia `cvl app` dal terminale;
  - usa `.venv`, `config.local.toml` e `models/` del progetto: le modifiche al codice valgono al successivo avvio, senza rifare l'app.
- **Alternative scartate:** app autonoma PyInstaller (centinaia di MB, librerie native da includere a mano, modelli da spostare nella cartella utente, nuova firma e nuovi permessi a ogni build: resta il passo 2 di D-024); script shell con `exec` (il processo diventa il binario Python e i permessi rischiano di andare a lui); applet AppleScript (il processo figlio staccato perde il legame con l'applet); dare i permessi a Terminale (li avrebbe ogni comando lanciato da lì).
- **Conseguenze:** solo macOS; rifare l'avviatore cambia la firma ad hoc e macOS richiede i permessi; se si sposta il progetto l'app va ricostruita. **Verificato (2026-11-26):** microfono, Accessibilità e Monitoraggio dell'input vanno ad Alaud; il tasto funziona.

## D-030 Lancio pubblico: rinomina in alaud prima del lancio, licenza MIT, faccia pubblica in inglese. Accettata (2026-11-27, scelta dell'utente)
- **Contesto:** l'utente vuole rendere pubblico il repository e annunciarlo. D-023 rimandava la rinomina a dopo il secondo adattatore, ma dopo il lancio rinominare romperebbe le installazioni degli utenti.
- **Decisione:**
  - pacchetto, modulo e comando diventano `alaud` (`src/alaud/`); nessun alias `cvl` (l'unica installazione esistente è quella dell'utente);
  - le cartelle utente `claude-voice-local` si spostano in `alaud` al primo avvio del comando (`paths.migrate_legacy_dirs`), solo se la nuova non esiste;
  - `alaud hooks install` riconosce e sostituisce gli hook `cvl.adapters.claude_code` e `cvl.claude_code`;
  - variabile d'ambiente `ALAUD_CONFIG` (prima `CVL_CONFIG`);
  - licenza MIT; `THIRD_PARTY.md` elenca le licenze di dipendenze e modelli (espeak-ng e cmudict GPL-3.0, installati a parte);
  - README, CONTRIBUTING, SECURITY, CHANGELOG, modelli di issue e post in inglese; i documenti di lavoro restano in italiano;
  - piattaforme dichiarate: macOS usato ogni giorno, Linux e Windows sperimentali;
  - versione 0.1.0; al tag `v*` la release GitHub con pacchetto e note dal CHANGELOG (`.github/workflows/release.yml`); PyPI più avanti (scelta dell'utente, 2026-11-27).
- **Alternative scartate:** rinomina dopo il lancio (rompe le installazioni); alias `cvl` per una versione (ingombro senza utenti da proteggere); GPL-3.0 (allineata a espeak-ng ma meno adozione); README in italiano o bilingue (pubblico ristretto o doppia manutenzione).
- **Conseguenze:** l'utente deve rilanciare `uv sync`, ricostruire `Alaud.app` (punta a `.venv/bin/alaud`) e rilanciare `alaud hooks install`. Un'app autonoma che includa espeak-ng o cmudict andrà distribuita rispettando la GPL.

## D-031 Logo e caricamento animato. Accettata (2026-11-27, scelta dell'utente)
- **Contesto:** i tre puntini del caricamento nella barra dei menu non si capivano; Alaud.app e il repository non avevano un'icona.
- **Decisione:**
  - caricamento (voce, ascolto, trascrizione): la stessa onda dell'icona accesa, con le barre che si muovono a onda (8 fotogrammi, uno ogni 0,12 s; `tray_icons.loading_frames`, thread di animazione in `tray.run_app` attivo solo durante il caricamento);
  - logo: la stessa onda in bianco su quadrato arrotondato con sfumatura verde acqua → blu, disegnato con Pillow (`alaud/logo.py`), senza file di grafica da mantenere;
  - usato per l'icona di Alaud.app (`AppIcon.icns` creato con `iconutil` in `build_macos_app.py`), il README e l'immagine social di GitHub (`scripts/make_logo.py` → `docs/media/`);
  - nome nella barra dei menu: "Alaud" (prima "Claude Voice").
- **Alternative scartate:** onda vuota ferma (meno evidente); clessidra (forma estranea al resto); arancione (troppo vicino ai colori di Anthropic).

## D-032 Testi del menu nei pacchetti di lingua; `config.toml` commentato in inglese. Accettata (2026-11-27, scelta dell'utente)
- **Contesto:** la faccia pubblica è in inglese (D-030) ma il menu dell'icona e i commenti di `config.toml`, che arrivano agli utenti, erano in italiano.
- **Decisione:**
  - sezione `[ui]` nei pacchetti di lingua: `languages/en` completa (base), `languages/it` traduce; chiave mancante → testo inglese, chiave sconosciuta → la chiave stessa (`alaud/ui_text.py`, fuori dal nucleo vocale, D-016);
  - il menu segue subito la lingua scelta in Impostazioni → Lingua (i testi sono letti a ogni apertura del menu);
  - `hotkey.missing_permissions` restituisce chiavi (`accessibility`, `input_monitoring`), tradotte dal menu;
  - commenti di `config.toml` e testo del permesso del microfono di Alaud.app in inglese; `alaud config` indica il file di configurazione dell'utente.
- **Alternative scartate:** menu solo in inglese (l'utente lo vuole in italiano); gettext (strumenti e file in più per due lingue).
- **Conseguenze:** una nuova lingua traduce anche `[ui]`; il test `test_ui_text.py` controlla che nessun pacchetto usi chiavi sconosciute e che l'italiano sia completo.

## D-033 Inglese lingua predefinita, voce Kokoro heart. Accettata (2026-11-27, scelta dell'utente)
- **Contesto:** la faccia pubblica è in inglese (D-030); la voce inglese (Piper lessac) non era mai stata ascoltata.
- **Decisione:**
  - `[language] code = "en"` in `config.toml`; l'utente resta in italiano con `[language] code = "it"` nel suo `config.local.toml`;
  - voce del pacchetto inglese: `kokoro-multi-lang-v1_0:af_heart`, scelta all'ascolto fra lessac, heart, bella, michael, george (tutte e quattro le Kokoro nel menu, `speakers.en` in `models.toml`);
  - la voce di un pacchetto può essere `modello:voce`: la risolve `alaud/voice.speech_settings`, non il nucleo vocale (D-016);
  - con `--language` diversa da quella configurata si usa la voce di quella lingua, non `[tts] voice`; `--voice` in `alaud say` e `check_pronunciation.py`.
- **Alternative scartate:** lessac (più robotica, licenza del dataset con limiti, anche se parte in 0,3 s invece di 1,7–1,9 s); italiano predefinito (pubblico ristretto).
- **Conseguenze:** `alaud setup` in inglese scarica Kokoro (~350 MB) invece di ~65 MB; il ritardo di caricamento si paga una volta perché l'app tiene il modello in memoria.

## D-034 Pulizia del codice prima del lancio. Accettata (2026-11-27, richiesta dell'utente)
- **Contesto:** l'utente vuole un codice che un tecnico appena arrivato capisca in fretta. Una revisione "a occhi nuovi" ha trovato 25 punti.
- **Decisione:**
  - `ARCHITECTURE.md` in inglese nella cartella principale: strati, moduli, i due flussi, thread, stato su disco, dove cambiare cosa; `docs/ARCHITECTURE.md` resta come note di progetto (anche ciò che non esiste ancora);
  - tolte le opzioni senza codice: `[cleanup]`, `[review]`, `[delivery]`, `[stt] glossary`, `[audio] channels`, `[debug]` (la modalità debug non era mai stata scritta), `kws` fra gli scopi dei modelli; torneranno con il codice che le usa;
  - nomi chiari: `Player` (ciò che il servizio fa parlare), `Synthesizer` (testo → audio), `Utterance` (testo in coda), `SherpaVoice`/`SherpaBackend` (anche Kokoro), `speech_config.py` (prima `voice.py`), `missing_listen_models` / `missing_specs`;
  - una sola funzione decide la voce in uso (`speech_config.effective_voice`); un solo lettore dei pacchetti di lingua (`read_pack`) e delle frasi di prova (`read_phrases`); un solo `ask` (`prompt.py`);
  - `tray.py` diviso: `tray_state.py` (stato mostrato) e `dictation_controller.py` (dettatura dal menu e dal tasto, con test); una sola procedura di chiusura;
  - tolti `Speaker.on_finished` (mai usato dall'app), `scripts/probe_stt.py` (sonda una tantum);
  - corretto: su Windows i dati andavano in `AppData/Roaming` invece di `AppData/Local` se mancava `LOCALAPPDATA`; `compare_voices.py` ignorava la voce scelta dentro Kokoro e aggiungeva `say` anche fuori da macOS;
  - commenti e manifest in inglese; i commenti chiariscono i due timeout degli hook e perché l'hook `Stop` non controlla pid e mute.
- **Alternative scartate:** lasciare le opzioni previste in configurazione (promettono funzioni che non ci sono); dividere `tray.py` in una classe (più righe, nessun vantaggio senza test della UI).

## D-035 Installazione in due comandi, Alaud.app creata da `alaud setup`. Accettata (2026-11-30, richiesta dell'utente)
- **Contesto:** per Alaud.app serviva un clone del repository, con una cartella dei modelli diversa da quella di `uv tool install`: due percorsi da non mescolare. L'utente vuole la massima semplicità per chi installa.
- **Decisione:**
  - `uv tool install` + `alaud setup` fanno tutto: `setup` chiede se aggiungere la dettatura e, su macOS, se creare `~/Applications/Alaud.app`; nessun comando nuovo;
  - `scripts/build_macos_app.py` diventa `alaud/macos_app.py`; l'app avvia l'`alaud` accanto a `sys.executable` (strumento uv o clone), percorso scritto in `Info.plist` (`AlaudExecutable`) per sapere se va ricreata;
  - un'app con un altro identificatore non viene mai sostituita; senza Xcode command line tools si continua con `alaud app`.
- **Alternative scartate:** comando `alaud macos-app` (un passo in più da spiegare); app scaricabile (.dmg): notarizzazione con account Apple a pagamento, obblighi GPL del pacchetto, PyInstaller da mettere a punto; rimandata.
- **Conseguenze:** rifare l'app cambia la firma ad hoc e macOS richiede i permessi; dopo `uv tool upgrade` l'app non va rifatta (da verificare).

## D-036 Rimozione con `alaud uninstall`. Accettata (2026-11-30, scelta dell'utente)
- **Contesto:** togliere alaud richiedeva più passi a mano, nell'ordine giusto (gli hook rimasti senza alaud falliscono a ogni prompt).
- **Decisione:** `alaud uninstall` è lo specchio di `setup` e chiede a ogni passo; tocca solo hook e Alaud.app della copia da cui è lanciato e, da un clone, non cancella file; si ferma se alaud è acceso (voce attiva) o se gli hook restano. Il pacchetto lo toglie `uv tool uninstall alaud`.
- **Alternative scartate:** solo istruzioni nel README (passi facili da sbagliare); azzerare i permessi macOS da soli (comando indicato, facoltativo).
- **Conseguenze:** modelli in una cartella scelta a mano in `[paths] models_dir` non vengono cancellati.

## D-037 Option destro + Shift destro: incolla anche. Accettata (2026-11-30, richiesta dell'utente)
- **Contesto:** D-027 aveva escluso l'incolla automatico; l'utente lo vuole come scelta esplicita, per il terminale.
- **Decisione:** `[hotkey] paste = "shift_r"` (vuoto = spento): tenuto insieme al tasto, prima o durante, il testo viene copiato e incollato nella finestra attiva; solo Option destro continua a copiare. Non si preme mai Invio: la casella del prompt è l'anteprima obbligatoria. Testo su una riga sola, perché un a capo potrebbe inviarlo. macOS: Cmd+V con Quartz (Accessibilità); Windows Ctrl+V; Linux Ctrl+Shift+V (non provati).
- **Alternative scartate:** controllare che la finestra sia un terminale (elenco da mantenere); Command destro (su Windows apre Start); incolla sempre.
- **Conseguenze:** incolla nella finestra attiva a fine trascrizione, qualunque sia; il testo resta comunque negli appunti.

## D-038 Nome del repository prima di ogni riassunto, con più progetti. Accettata (2026-11-30, richiesta dell'utente)
- **Contesto:** il nome si diceva solo al cambio (D-022), era la cartella e si confondeva con il testo.
- **Decisione:** con più di un progetto attivo (non silenziato) ogni riassunto inizia con `[summary] project` del pacchetto ("Progetto alaud."); con uno solo non si dice. Il nome è quello del remote `origin` (letto da `.git/config`, senza avviare git), altrimenti la cartella del repository, altrimenti la cartella di lavoro.
- **Conseguenze:** due cloni dello stesso repository sono lo stesso progetto (anche per il silenzio); in un worktree si usa il nome della cartella; un progetto già visto conta finché l'app resta accesa.

## D-039 Voce italiana predefinita: Kokoro nicola. Accettata (2026-11-30, richiesta dell'utente)
- **Contesto:** passando a italiano dall'icona con il solo Kokoro scaricato, la voce predefinita (Piper paola) mancava e l'app ripiegava su `say` senza avvisare.
- **Decisione:** `languages/it` usa `kokoro-multi-lang-v1_0:im_nicola` (preferita all'ascolto, D-026), nello stesso modello dell'inglese; come cambiare, installare e aggiungere voci è nel README ("Voices").
- **Alternative scartate:** scelta automatica di una voce scaricata e download dal menu (più codice; l'utente preferisce la documentazione).
- **Conseguenze:** chi installa solo l'italiano scarica ~350 MB invece di ~65 MB; paola e riccardo restano facoltative.
