# ⚙️ MARK LV (55)
### The Ultimate Cross-Platform Personal AI Assistant — By FatihMakes

> 📺 **[Watch the full setup video on YouTube](https://www.youtube.com/@FatihMakes)**

A real-time voice AI that can hear, see, speak, and control your computer — on any OS. Supports Windows, macOS, and Linux. Built on the Gemini Live API for native audio streaming, delivering zero subscriptions and total digital autonomy.

---

## ✨ Overview

Mark LIV gave the assistant a face. **Mark LV gives it a screen — and the stamina to keep working when a model goes down.**

Say "play the new Dune trailer" and the video appears **where the avatar was**, in the HUD itself, muted until you ask for sound. A YouTube link, a local file, a direct URL or just a description to search for: they all land in the same place, and JARVIS tells you it is coming *before* the picture arrives instead of going quiet for five seconds.

Underneath, every Gemini call in the app now goes through **one ladder of nine models**, ordered by measured response time rather than guesswork. When a model hits its quota, times out or disappears, the next rung takes the call and the dead one is put on a cooldown so nobody pays for it twice. Before this release, sixteen files named their own model, twenty-six times, with **no timeout at all** — one unwell alias could hang a request forever.

The release also draws a line through the bundled skill list. **Everything JARVIS ships with now drives the computer** — applications, files, the browser, the desktop, the screen. Five skills that served one hobby or one trade left the list, which is a thousand tokens the model no longer reads on every connection, and five fewer wrong tools for it to reach for.

It's not just an assistant — it's an extension of your digital life.

---

## 🚀 Capabilities

### Core Features
| Feature | Description |
|---|---|
| 🧑‍🎤 Holographic Avatar | An animated human head in the HUD — real facial geometry, lit and drawn in software, no GPU or extra packages |
| 👄 Real Lip-Sync | ~50 mouth shapes a second from the audio's formants **and** the transcript — closures, spreads and rounds, not a volume meter |
| 🌍 Language-Free Mouth | Articulation is derived by Unicode reduction, so Latin, Cyrillic and Greek scripts all work from one rule set — and scripts that hide pronunciation fall back cleanly |
| 🙂 Facial Acting | Brows track the phrase, gaze saccades between fixations, natural blinking, a small nod on stressed syllables |
| 😐 Face as Status | Looks away while thinking, meets your eyes while listening, lids fall while asleep, glances down at new content |
| 🎚️ Push-to-Talk | Hold **Ctrl+Space** and the mic opens — closed the rest of the time. Truly global on Windows, window-scoped elsewhere |
| 🔇 Self-Echo Guard | Never answers its own last sentence: the tail of its own voice is recognised and dropped without muting you |
| 🪪 Runtime Self-Knowledge | Name, OS, abilities **and limits** are generated from the live system each session — rename it or add a plugin and it knows |
| 🎙️ Wake Word | Local **"Hey Jarvis"** detection — sleeps until called, auto-sleeps after 2 min of silence, and never streams audio while asleep |
| ⚡ Instant Acknowledgment | Speaks a short, context-aware reply in **your language** the instant a longer task starts — no more silent waiting |
| 🚀 Faster Live Engine | Runs on **Gemini 3.1 Flash Live** — roughly 2× faster time-to-first-word than the previous model |
| 🧩 Self-Describing Skills | Every bundled skill declares its own `TOOL` dict + handler and is auto-discovered at launch — adding one is a single file |
| 🧠 Recallable Memory | No size limit and nothing silently forgotten — the prompt carries what fits, the rest is looked up on demand from a local search |
| 🕸️ Graphe mémoire | Every fact JARVIS stored and every conversation as blocks you link by hand — click a conversation to carry it on, **＋ NOUVELLE** to save this one and start another |
| ↩️ Undo | Take back what the assistant did — files it moved, renamed, created or wrote, and settings it changed |
| ⚠️ Real Confirmation | Shutdown, restart and WiFi wait for a button **you** press — the model cannot confirm its own irreversible actions |
| 🎧 Audio Device Picker | Choose the microphone and speakers by name, filtered to the short list your OS shows — and measured, so every entry actually works |
| 🔗 Session Continuity | A dropped connection, a voice change or a device change no longer wipes the conversation |
| 🧩 Plugin System | Drop a single `.py` file into `plugins/` — JARVIS learns a new skill on next launch |
| 📺 Video on the HUD | Plays YouTube, a local file or any video URL **where the avatar sits** — starts muted, sound on request |
| 🪜 Model Ladder | Nine Gemini models in one measured order — a quota, a timeout or an outage steps to the next rung instead of failing |
| 🎙️ Real-time Voice | Ultra-low latency conversation in any language via Gemini Live API |
| 🎨 Live Theming | Recolour the entire HUD from a hue wheel or hex — the avatar retints with it |
| 〰️ Reactive HUD | Waveform pulses to real audio — your mic while listening, JARVIS while speaking |
| 🎙️ Voice Picker | Choose from 5 native Gemini voices and switch live from the UI — no restart |
| ♾️ Unlimited Sessions | Sliding-window context compression — one conversation can last for hours |
| 🖥️ System Control | Launch apps, adjust volume/brightness, WiFi, shortcuts, power — all by voice |
| 🧩 Autonomous Tasks | High-level planning for complex multi-step goals via agent mode |
| 👁️ Visual Awareness | Screen capture and webcam vision piped into your main Gemini session, labelled by source |
| 🧠 Persistent Memory | Deeply remembers projects, preferences, and personal context across sessions |
| ⌨️ Hybrid Input | Seamlessly switch between keyboard typing and voice commands |
| 🌅 Morning Briefing | On first boot: greets you, reads the time, recaps yesterday, and fetches live news |
| 🔔 Proactive 2.0 | Time-aware, context-aware check-ins — knows the time of day, your projects, and what you've been discussing |
| 🗓️ Session Memory | Summarises each conversation and mentions it naturally next morning — consumed after use, never repeats |
| 👁️‍🗨️ Background Monitoring | User-configured topic watching — checks for new headlines once a day and alerts naturally |
| 📊 Hardware Monitoring | Continuous CPU, RAM, GPU and temperature telemetry with localized voice alerts |
| 🌤️ Weather Report | Live weather data for your city, personalized from memory |
| 🗺️ Dynamic Content Panel | Scrollable display layer beneath the HUD that renders web results, news, and search data |
| 🔍 Multi-Mode Web Search | `news` / `research` / `price` / `compare` / `search` — Gemini Grounded first, DDG fallback |
| ⏰ Smart Reminders | OS-native scheduled notifications (Windows Task Scheduler / macOS LaunchAgent / Linux systemd) |
| 📂 File Processor | Read, summarize, and answer questions about local files |
| 🌐 Browser Control | Open URLs, navigate tabs, and interact with the browser by voice |
| 📨 Send Message | Compose and send messages through WhatsApp, Telegram, and more |
| 🖱️ Desktop Control | Taskbar, window management, and desktop-level operations |
| 🧑‍💻 Silent Language Memory | Detects spoken language on first use — all future sessions adapt automatically |
| 📱 Mobile app | Pair your phone with a QR code and install JARVIS on its home screen — it opens only while JARVIS runs on the PC |
| ⚡ Auto-Start on Boot | Registers with the OS startup system (registry / LaunchAgent / .desktop) |
| 📋 Clipboard Intelligence | Copy any text → floating panel with Translate / Summarise / Explain / Fix |
| 🪪 Assistant Customization | Change the assistant name, your name, voice, and colour from the UI — takes effect immediately |

---

## 🆕 What's New in Mark LV

One new dependency for the whole release — `yt-dlp`, and only to turn a YouTube page into something Qt can play.

### The display

#### 📺 Video where the face is
The HUD already had a surface that takes the centre of the screen and gives it back: the camera. Video shares that same stack, so the avatar, the live camera and a video can never be on screen at once — and a video always lands exactly where you are already looking.

It accepts **a local file, a direct media URL, a YouTube link, or just a description** ("play the new Dune trailer") and searches for it. It **starts muted every time**, because a soundtrack talking over the assistant is the one way this feature could make JARVIS worse rather than better. You turn the sound on by asking, or from the button in the video header.

**It answers before it opens.** Resolving what to play takes seconds nothing can remove — measured at 2.0s for a link and 3.3s for a spoken phrase, plus buffering. Restricting yt-dlp to a lighter client was tried and made it worse: the fast clients came back with zero usable formats. So the seconds stay, and what changed is where you spend them — listening to JARVIS say it is coming, instead of watching nothing happen. Say "stop" during those seconds and the video is cancelled before it ever reaches the screen.

#### 🔀 Two streams, one picture
The first version asked YouTube for a format carrying both picture and sound and got *"Requested format is not available"*. That was not a bad selector; it was a wrong assumption. Checked against three videos — including the oldest upload on the site — **every one offered zero combined formats.** Picture and sound are separate streams now.

So there are two players running together, with a timer that corrects any drift over 300 ms. And the audio track is chosen on **language first, bitrate second** — because YouTube auto-dubs a great many videos and ships every dub at the *same* bitrate as the original: measured on one video, English at 129.483 and Arabic, Bangla, German, Spanish, French, Hindi and Indonesian all at 129.482. Sorting on bitrate alone came down to a thousandth of a kilobit, so the same video would play in Arabic one time and English the next for no reason you could see. It now reads YouTube's own original-track marker first.

#### 🔇 It stopped hearing the film
The microphone is open while a video plays, so the moment you turn the sound on, JARVIS starts answering the film. The mic now mutes itself when the video's sound goes on and unmutes when it goes off — and it says so in the activity log rather than going deaf silently.

#### 🎛 Two drawers instead of one
⚙ **SETUP** holds the things you set once — remote control, desktop shortcut, auto-start and customisation. 🎛 **CONTROLS** holds the switches you flick daily — fullscreen, morning brief, wake word, sleep, push-to-talk, HUD style. Only one is open at a time, and each sits under its own header button.

The panel used to stutter when it opened, and the obvious explanation — too many buttons — was wrong. Measured, the **first** wake-word state check took **2.104 seconds**, because it imported `openwakeword` on the UI thread the moment the drawer was built. That import now happens off-thread at boot, and the drawer opens instantly whether it has six buttons or sixteen.

> The drawer also used to vanish *behind* the video. `QVideoWidget` creates a native child window, and no Qt overlay can be drawn on top of one. The video is now a `QGraphicsVideoItem` inside a graphics view — same picture, and the interface stays where it belongs.

### Staying up

#### 🪜 Every Gemini model, in one ladder
Every one-shot Gemini call in the app now goes through `core/gemini.py`. Before this, **sixteen files named their own model — twenty-six times — and not one of them set a timeout.** When a single alias went unwell, the call did not fail; it hung.

The ladder is nine models deep, ordered by **measurement rather than guesswork**:

| Model | Measured | Model | Measured |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 0.56s | `gemini-2.5-flash` | 0.67s |
| `gemini-3.1-flash-lite` | 0.60s | `gemini-2.5-flash-lite` | 0.74s |
| `gemini-flash-lite-latest` | 0.60s | `gemini-3.5-flash` | 1.13s |
| `gemini-3-flash-preview` | 504 after 14.7s | `gemini-3.6-flash` | 504 after 12.0s |
| `gemini-flash-latest` | 503 UNAVAILABLE | | |

The three that fail were **not deleted** — a model that is unwell today is a real rung tomorrow. They sit at the bottom, and a **cooldown** decides how long a failure is believed:

| What happened | Rested for | Why |
|---|---|---|
| Quota exhausted (429) | 5 minutes | Quotas refill |
| No answer (503 / 504 / DEADLINE_EXCEEDED) | 30 minutes | An outage outlasts a retry |
| Not found, or no access (404) | 6 hours | Your key does not have it, and won't in a minute |

That middle row is where the time was going. Only quota and 404 used to be cooled, so the 14-second wait on a dead model was paid **on every single call**. Measured after the fix: first call 13.15s, second 1.98s, third 1.16s — **11.2 seconds saved on every call from then on.**

**The Live model is deliberately not on this ladder.** Live models are not drop-in replacements for one another; they accept different config fields, and the same API key also exposes transcribe-live, live-translate and robotics-streaming models that will happily connect and then not behave like an assistant. So Live has exactly **two** rungs — the current model, and the one this project used before it — and it steps only on quota or loss of access. Never on a network blip or a bad key, which would otherwise walk the whole list into the same wall.

### The shape

#### 🧩 Everything bundled drives the computer
The bundled skill list had grown to seventeen, and some of it was nobody's business but its author's. **Not everyone updates games; everyone opens applications.**

Mark LV trims it to **twelve**, and every one of them does the same kind of thing: drive this machine. Applications, the browser, files, the desktop, the screen, the clock, the weather, the display. The rule is written into the project tree, so the next skill lands in the right folder without anyone having to ask.

This is not only tidiness. Every bundled skill is declared to the model on **every** connection, whether you ever use it or not. The declarations sent at startup dropped from **16,827 characters to 12,907** — roughly a thousand tokens off every session, and five fewer wrong tools for the model to reach for.

### 🩹 Fixes
* An unanswering model was retried on **every call**, at 12–15 seconds a time, because only quota and 404 failures were ever cooled down. 503/504 now rest for 30 minutes — **11.2 seconds saved per call**.
* One-shot Gemini calls had **no timeout anywhere**, in any of the sixteen files that made them. Every call now carries a deadline of at least 10 seconds.
* YouTube playback failed outright with *"Requested format is not available"* — it was asking for a combined stream that no longer exists.
* Videos played in a **random language**, because YouTube's auto-dubs carry the same bitrate as the original track.
* The settings drawer **stuttered on first open** — a 2.1-second `openwakeword` import on the UI thread, not the button count it looked like.
* The settings drawer opened **underneath the video**, because `QVideoWidget` creates a native window.
* JARVIS **answered the video's soundtrack.** The microphone now follows the video's sound.
* Qt's multimedia backend printed an ffmpeg banner to the console on every play, containing the **signed streaming URL with the viewer's IP address in it**. Silenced at startup.
* **Every launch paid 201 ms for a plugin nobody had asked to use.** Discovery executes every file in `plugins/`, and `youtube_video` imported `requests` and `youtube_transcript_api` at module scope. Deferring one of them would have saved nothing — the transcript library imports `requests` itself. Both are now checked with `find_spec`, which answers "is it installed?" without executing anything, and loaded on first use: **plugin discovery 211 ms → 39 ms**.
* A plugin that needed a file from a **newer Mark** was rejected with *"pip install core"*. The loader could not tell this project's own packages from a third-party one, so it told people to install a same-named stranger from an index — wrong, and a supply-chain hazard dressed up as a fix. First-party names now say the app is behind the plugin and that there is nothing to install.

> Built on the Mark LI–LIV foundation: the **🧑‍🎤 Holographic Avatar**, **👄 Lip-Sync**, **🎚️ Push-to-Talk**, **🔇 Self-Echo Guard**, **🧩 Plugin System**, **♾️ Unlimited Sessions**, **🎨 Live Theming** and **🎙️ Wake Word** are all still here.

---

## 🔄 The Foundation Update — in every Mark from LII

These four landed across **Mark LII, LIII, LIV and LV at the same time**, after each of those releases had already shipped. They are not what any one of those versions originally introduced; they are the floor all of them now stand on, so moving up a Mark never costs you something the one below it had.

No new dependencies. No bundled asset files. No hardcoded language, and nothing that assumes one operating system.

### 🧠 A memory that actually remembers

The store was capped at **2,200 characters — the whole memory, not per entry** — because all of it was pasted into the system prompt on every connect, so growing the memory grew every request. When it filled, the oldest entries were deleted and one line was printed to a console nobody reads. An assistant advertised as remembering "projects, preferences and personal context" was in practice a two-page notepad that quietly forgot your sister's name after a few weeks.

Storage and prompt budget are now separate problems:

* **Nothing is deleted.** The cap is a runaway guard normal use never approaches, and if it is ever hit it says so in the activity log instead of on stdout.
* **The prompt carries a core, not a dump.** Identity in full, then the most recently updated facts, budgeted — measured at **971 characters on a memory holding 62 stored facts.** That is *smaller* than the old whole-store cap, so sessions now connect with fewer tokens than before.
* **The rest is fetched on demand.** A `recall_memory` tool searches the full store locally — no network, no second model, well under a millisecond.

The part that is easy to get wrong: **a model cannot look something up if it doesn't know the thing exists.** So the prompt also carries an **index of the keys** it had no room for. Without it, "who is Ayşe?" gets "I don't know" while `ayse_sister` sits on disk unread. That index interleaves categories rather than sorting by recency — sorted like the core, a memory with forty preferences pushed the one entry the index existed for off the end.

**MENU → MEMORY** shows every stored fact, when it was learned, and a ✕ to forget it. Everything stays in `memory/long_term.json` on your machine.

### ↩️ Undo — it can take back what it did

JARVIS moves files, renames them, writes to them and changes your settings. None of that had a way back; if it misheard you, the only remedy was to fix it by hand.

Say **"undo"** — in any language — and it reverses its own last action:

| | |
|---|---|
| **Files** | move · rename · create · copy · write · delete · organize desktop |
| **Settings** | volume · brightness · dark mode |

Three things it deliberately does *not* do:

* **It does not guess.** Settings undo reads the current value *before* changing it. Where a platform won't report that value, nothing is registered — an undo that restores a guess is worse than no undo.
* **It does not hoard.** Undoing a write means keeping the old contents in memory, so files over 1 MB are excluded and it says so rather than holding a 200 MB log for the session.
* **It does not delete your files to undo a copy.** The reverse of a copy is removing the copy; the reverse of "create a folder" is removing it *only while it's still empty*.

`organize_desktop` gets special treatment — one command that moves dozens of files, which made it the least reversible thing the assistant could do. It journals every move and puts all of them back in one go, cleaning up the folders it created if they're still empty.

**Undo costs nothing at runtime.** It appends a closure to a list; nothing in it runs unless you ask.

### ⚠️ A confirmation the model can't forge

The old gate read like this:

```python
if action in _DANGEROUS_ACTIONS:            # {"restart", "shutdown"}
    confirmed = str(params.get("confirmed", "")).lower()
```

`confirmed` is a **tool parameter, which means the model fills it in.** Nothing stopped it sending `confirmed=yes` on the first call and nothing checked that a human was ever involved. It was a convention, not a gate. And its coverage was two actions — so `toggle_wifi`, which cuts the assistant's own connection to the Live API and therefore *cannot be asked to undo itself*, went through with no gate at all.

The token is now issued by the interface. Shutdown, restart and WiFi put a banner on the HUD and **return immediately**; the action runs only if you press CONFIRM. Nothing blocks — JARVIS keeps talking while the banner is up — so this is **cheaper than the old gate**, which burned two tool round trips on every power command.

> The split between the two mechanisms is about reversibility, not about how alarming a word sounds. Anything undoable is done at once; only the genuinely irreversible asks. An assistant that checks with you before turning the volume down is one you stop talking to.

### 🎧 It finally asks which microphone

Both audio streams opened with no device argument at all, so they always took whatever the OS called "default" — and on Windows that *moves on its own* the moment you plug a headset in. "JARVIS can't hear me" almost always meant "JARVIS is listening to the webcam".

**MENU → AUDIO DEVICES** lets you pick the microphone and the speakers by name. Two things matter more than the dropdown:

**The list is short.** `query_devices()` returns one entry per *device × host API*, not per device — measured on an ordinary Windows machine, **41 entries for what the sound settings show as 4 microphones and 4 speakers.** The same microphone appears four times, under MME, DirectSound, WASAPI and WDM-KS, with nothing to say which is which. That is not a choice, it's a quiz. The picker takes one host API per direction, drops the "Sound Mapper" and "Primary Sound Driver" pseudo-devices that just mean "default", and deduplicates. **41 → 8.**

**Every entry has been measured, not assumed.** The obvious approach is to pick the host API with the nicest names — WASAPI on Windows, which in shared mode **doesn't resample**, so with 16 kHz in and 24 kHz out against 48 kHz hardware every open failed. Adding a rate check and moving to DirectSound passes that test on both sides, and PortAudio's DirectSound **output is a silent sink**: the stream opens, every write returns success in ~0 ms, and not one sample reaches the speakers.

| | write(2.0 s) took | |
|---|---|---|
| MME | **2.02 s** | consumed in real time |
| DirectSound | **0.00 s** | swallowed instantly |

No capability flag reports that. So the app measures it — once per host API per direction, on a background thread at startup, using silence. Two consequences worth stating plainly:

* **Each direction picks its own host API.** On Windows this lands on DirectSound for the microphone and MME for the speakers — a split no amount of reasoning would have produced.
* **The probe runs in the mode the app actually ships.** DirectSound input passes a callback stream and fails a blocking read; probing the wrong mode rejected a microphone that works perfectly.

Your choice is stored **by name, not by index** — indices shift whenever something is plugged in. If the saved device is gone, it falls back to the system default and says so in the log rather than failing to start.

### 🔗 It stops forgetting the conversation when the connection drops

`session_resumption` was switched on in the config and the handle the server sent back was **never read** — so every reconnect started an empty session. A dropped packet, or simply changing the voice, wiped the conversation. "Unlimited sessions" leaked through exactly this hole.

The handle is captured and replayed now. A network blip, or switching your microphone, keeps the conversation intact.

It is held in memory only, deliberately: writing it to disk would make a fresh launch continue yesterday's chat, which sounds appealing but breaks the session-summary flow — a conversation that never ends never produces a summary, and the "yesterday we talked about…" line in the morning briefing silently disappears. Changing the **voice** also starts clean on purpose, since resuming restores the server's session state and would likely bring the old voice back with it.

### 🩹 Fixes that came with it

* **The assistant could die on a log line.** Status lines carry emoji and arrows (`📤 file_controller → Moved: a.txt → Documents/`). On a non-UTF-8 console — cp1254 on a Turkish Windows, cp1251 on a Russian one, cp932 on a Japanese one — printing one raises `UnicodeEncodeError`, and because that print sits *after* the tool's own `try/except`, it escaped into the receive loop and took the session down.
* **Every computer command paid for two model round trips.** `computer_settings` made an *entire second Gemini call, inside the tool*, purely to translate the request into one of its own action names — because the declaration only said "The action to perform", so the model rarely filled it in. When that second call failed, the fallback was `description.lower().replace(" ", "_")`, which turns the Turkish for "turn it down" into `sesi_kis` and straight into "Unknown action". The declaration now names all 56 actions and the rest is spelling tolerance handled locally by `difflib` in microseconds. When nothing matches it suggests real action names instead of dead-ending.
* An unresolvable saved audio device, or one the driver refuses to open, falls back to the system default and says so — on both the microphone and the speakers.
* A rejected session-resumption handle is dropped after one attempt, so an expired handle can never be replayed on every retry and prevent the reconnect it exists to protect.



---

## 🗺️ Mark Roadmap

| Mark | Focus |
|---|---|
| **XLIX** | Auto-start · clipboard intelligence · assistant customization |
| **L** | Session memory · background monitoring · proactive 2.0 · instant vision |
| **LI** | Plugin system · affective dialog · proactive audio · unlimited sessions |
| **LII** | Voice picker · live theming · reactive HUD · recallable memory · undo · real confirmation · audio device picker · session continuity |
| **LIII** | Wake word · Gemini 3.1 Flash Live · instant acknowledgment · self-describing action/plugin architecture |
| **LIV** | Holographic avatar · viseme lip-sync · facial acting · face-as-status · push-to-talk · self-echo guard · runtime self-knowledge & limits |
| **LV** | Video on the HUD · model ladder with measured fallback · split settings drawers · trimmed bundled skill list |
| *shared* | The last five above also shipped to LIII, LIV and LV at the same time — moving up a Mark never loses them |
| **LVI+** | Interrupt by voice · conversation history · Telegram remote · full file access · security camera · Obsidian |

---

## ⚡ Quick Start

```bash
git clone https://github.com/FatihMakes/Mark-LV.git
cd Mark-LV
python setup.py        # creates .venv, installs deps for YOUR OS + the browser automation engine
./run.sh                # macOS / Linux — use run.bat on Windows
```

`setup.py` creates a project-local virtual environment (`.venv`) and installs into that rather than your system Python — on Debian/Ubuntu and other PEP 668 distros, pip refuses to touch the system interpreter directly, and a venv is the right place for a desktop app's dependencies on every OS regardless. It only ever installs what your operating system needs — the Windows-only libraries are skipped automatically on macOS and Linux, and vice-versa — and it checks your Python version up front, so a wrong interpreter fails with a sentence instead of a wall of pip output. `run.sh` / `run.bat` just launch `main.py` with that venv's interpreter; prefer to do it by hand? `.venv/bin/python main.py` (or `.venv\Scripts\python.exe main.py` on Windows) works too.

> ⚠️ **Installation Note:** If you hit a `ModuleNotFoundError` for an OS-specific package, install it into the venv with `.venv/bin/pip install <module_name>` (Windows: `.venv\Scripts\pip.exe install <module_name>`). The optional **wake word** engine is *not* installed here — grab it in one click from **MENU → WAKE WORD** inside the app.

---

## 🕰️ The interface

A command centre: navy glass cards edged in cyan light round the assistant's core.

* **The core** — the assistant, drawn as a holographic globe over a projector ring. The globe and its satellites turn faster while a task runs, the ring round it moves with the real voice, and the line under it says what it is doing (listening, speaking, working, muted). A task in progress shows underneath, with **STOP · ESC** while there is something to stop.
* **The Earth** — the globe carries the world's coastlines. Ask for the weather somewhere (« Météo à Tokyo ») and that town lights up with its name while the globe turns to bring it in front (1.2 s), then holds still for 20 s. A news search lights the first town its result names — only a capitalised name of a town of 100 000 inhabitants or more, matched exactly, so « Paris Hilton » or « Mars » light nothing. For a town with a namesake abroad, the one in your computer's country comes first (« Brest » is in Brittany for a French system). Everything is local: Natural Earth's public-domain coastlines and 4 215 towns ship in `config/geo/` (226 KB), nothing is downloaded and no token is spent. With **RÉDUIRE LES ANIMATIONS** the globe jumps instead of turning.
* **The navigation column** — Command Center, **DIRECTION PROJET**, **ÉCOUTE LE COURS**, Memory, **GRAPHE MÉMOIRE**, **LABORATOIRE**, **ÉDITEUR**, **JOURNAL**, AI Engine (Claude), Plugins, Audio Devices, Customise, Remote Control; under them the voice card (meter, microphone, **F4**) and **FOCUS MODE**, which puts the cards away and leaves the core and the conversation.
* **The cards** — *AI Core overview* (engine, memory, voice, wake word, tasks, system), *Active agents* (the tools running now, then the specialists of `skill_spaces/` on standby), *Mission timeline* (the session's tasks and how they went), *Quick commands* (new project, briefing, `/compact`, remote control), *System monitor* (CPU, RAM, disk), *Memory insights* (one star per memory field, today's tokens) and *LLM status* (Gemini, Claude, gateway, images). Every figure is read from the machine or the configuration; nothing is invented.
* **The conversation** — what you said and what it answered, with system lines kept small. One bar to write: **+** attaches a file (or drop it anywhere on the window), the microphone mutes and unmutes (**F4**), the arrow sends.
* **The bars** — on top the status, the date and the time, full screen and the settings gear (wake word, push-to-talk, morning brief, auto-start, desktop shortcut, plugin settings); at the bottom the system, uptime and network, **TALK TO JARVIS** (the microphone) and **BRIEFING**, the start-up briefing on demand.
* **Live subtitles** — what you say and what Jarvis answers appear word by word at the foot of the core (you in grey, Jarvis in white, two lines at most), and fade 4 s after the sentence ends; an interrupted answer (**Échap**, STOP) clears them. **SOUS-TITRES** in the settings gear cycles *normal → grand* (for a demo in front of a jury) *→ off*; the choice is kept.
* **Response style** — the **STYLE · …** pill next to the status: *Standard*, *Concis*, *Pédagogue*, *Prof de révision* (quizzes you only on a course it was given) or *Formel (soutenance)*. Click it or pick one in **Customise** (there is no voice command for it: a voice tool would cost more tokens at every session than the styles themselves). The change applies to the next answer without cutting the session, and is kept for the next ones. Each style is one short instruction added to the session (under 50 tokens).
* **Transitions** — pages slide in and fade (180 ms), the dashboard's cards light up one after another when you come back to it. **Customise → RÉDUIRE LES ANIMATIONS** makes every change instant.

On a narrow window the navigation column keeps its icons only and the lower cards make room for the core; on a short one the voice card goes (the microphone is still on **TALK TO JARVIS** and in the command bar). The theme is dark by default. For the daylight version, add `"ui_theme": "light"` to `config/api_keys.json` and restart; the phone page follows the same setting. The accent colour is chosen in **Customise** (**DEFAULT** brings back the cyan).

---

## 📱 Mode mobile — JARVIS on your phone

**Remote Control** shows a QR code. Scan it with the phone (same Wi-Fi as the PC): the phone is paired and opens the remote — the same command centre as the desktop, made for a phone: the core with the assistant's state and the PC's CPU, RAM and uptime, the conversation, **TALK TO JARVIS** (the phone's microphone, live), files to the PC, **WAKE** when it sleeps.

**Install it as an app, once:**

1. The page asks the phone to trust the PC first: **Télécharger le certificat**, then install it — Android: *Paramètres → Sécurité → Chiffrement et identifiants → Installer un certificat → Certificat CA*; iPhone: *Réglages → Général → VPN et gestion de l'appareil*, then *Informations → Réglages des certificats*. It is a certificate authority JARVIS made on this PC, **limited to private network addresses** (it cannot vouch for any website), and its fingerprint is shown on the PC under the QR code.
2. Reopen the page: Chrome offers **Installer** (iPhone: *Partager → Sur l'écran d'accueil*, then type a key from **NEW KEY** — the installed app has its own storage).

The app **only runs while JARVIS runs on the PC**: nothing of the app is kept on the phone, only a *PC hors ligne* screen that reopens it by itself once the PC answers. A paired phone reconnects alone after the PC restarts; **FORGET PHONES** in Remote Control unpairs them all at once (and cuts their open sessions), *Oublier ce téléphone* in the app's menu unpairs that one. The app lives at the PC's address: if the PC gets a new IP on the network, scan the QR code again (a fixed IP for the PC in the router avoids it).

---

## 🕸️ Graphe mémoire — what Jarvis remembers, linked by hand

**GRAPHE MÉMOIRE** in the navigation column (or **Graph ›** on the *Memory insights* card, or the *Graphe mémoire* tile) shows everything Jarvis remembers as blocks — it replaces the old MEMORY panel:

* **every fact Jarvis saved** (purple strip: the date, the field, the fact's name and what it says), read straight from `long_term.json`;
* **every saved conversation** (accent strip: the date and time, a short title, the summary).

It is live: the page checks both files every second, so a fact Jarvis saves in the middle of a conversation, or a conversation that is saved, appears by itself with a message (« Nouveau souvenir : … »). You link the blocks yourself:

* **Link** — every block has a point ● in the middle of each side. Drag from one onto another block and the two are linked; a message says who is now linked to whom. A block takes any number of links, and several blocks can be linked to the same one (the message then lists everything that block is linked to). The same pair is never linked twice.
* **Unlink** — hover or click a link, then the ✕ in its middle (or **Suppr**); or ✕ beside a name in the panel.
* **The panel** — click a block: its title (edit it, **Enter**), its summary, **RELIÉ À** with every block it is linked to (a click goes there), and **SUPPRIMER CE SOUVENIR** (two clicks). Hovering a block that has links lights it up with them and fades the rest.
* **Move around** — drag a block to place it, drag the background to move, the wheel to zoom; **TOUT VOIR** fits everything, **RÉORGANISER** brings linked blocks together.
* **Search** — the field at the top left (**Ctrl+F**) finds the facts, the titles, the summaries and the exact sentences of every conversation, capitals and accents ignored (« memoire » finds « Mémoire »). Titles first, then summaries, then sentences, newest first. A click on a fact or a conversation selects its block; a click on a sentence reopens that conversation and scrolls the *Conversation* card to it, the words found lit. Everything is searched on the PC: no model, no token. **Échap** clears it.
* **Groups** — right-click the background: **Nouveau groupe ici**; or **Maj + drag** a lasso round blocks, then right-click: **Grouper la sélection**. A group is a named, coloured frame behind its blocks: drag its title bar to move it with everything in it, its bottom-right corner to resize it, **▾** to fold it into one block (the links of its blocks then end on it), **▸** to open it again. Double-click its title to rename it; right-click it for its colour (the theme's own six) or to delete it — the blocks stay. A block dropped into a frame joins the group; dropped outside, it leaves. **RÉORGANISER** tidies each group inside its frame and puts the other blocks clear of the frames. `recall_memory` mentions a memory's group to Jarvis.
* **Suggested links** — **SUGGESTIONS : OUI** shows, dashed in violet, up to three links per block between memories that talk about the same things (the words they share are in the tooltip). Hover a block, or select it: its suggestions show **✓** (link them) and **✕** (never suggest this pair again, even after a restart). Nothing is ever linked by itself, and Jarvis follows only the links you accepted. Computed on the PC from the titles, summaries and facts (TF-IDF): no model, no token. The threshold is `"graph_suggest_min"` in `config/api_keys.json` (0.22 by default; higher = fewer).
* **MES DONNÉES** — see [Your Data](#-your-data).

Renaming a fact renames its key in `long_term.json` too (its links follow); deleting a fact here makes Jarvis forget it.

**Conversations.** One conversation is one block, with a title, a summary and every turn (spoken or typed). It is saved when you press **＋ NOUVELLE** in the *Conversation* card (the card empties and a fresh session starts), when you reopen another one, when a session ends, and when you close the window — as soon as you have said something. **Click a conversation block** and it becomes the conversation going on: the *Conversation* card shows what was said in it, Jarvis gets its summary and latest turns and carries on from there, and the block reads **EN COURS**; what you say next is saved into that same block (its title stays yours). A conversation saved before the turns were kept shows its summary only. Dragging a block moves it without reopening it.

Before this page, a session summary lived only until the next briefing consumed it; the graph keeps it. The summaries already in `long_term.json` are copied in the first time.

The links are not only drawn: `recall_memory` returns, with each fact and each past conversation it finds, what you linked to it. Ask about one subject and Jarvis gets the related memories too.

The facts stay in `memory/long_term.json`; the conversations, the links and where each block sits are in `memory/memory_graph.json`, written at every change; what was said in each conversation is in `memory/conversations/<id>.json`, deleted with its block.

---

## 🧪 Laboratoire — try code without touching your system

**LABORATOIRE** in the navigation column holds environments of their own: install packages, write and run scripts, compare two solutions — and the computer itself is left as it was.

**A lab in a few clicks** — **+ NOUVEAU LABO**, then a ready-made template or your own choices. Each template brings its language, its packages and its files (written for Jarvis, in `actions/lab_templates/`); a second click on it removes it:

| Template | What you get | Starts with |
|---|---|---|
| **Flask** | a small notes API and its home page (`flask>=3`) | ▶ LANCER LE SERVEUR (`app.py`) |
| **FastAPI** | a notes API, its interactive docs on `/docs` (`fastapi`, `uvicorn`) | ▶ LANCER LE SERVEUR (`app.py`) |
| **React + Vite** | a React page served by Vite, reloaded when you edit `src/App.jsx` (`vite@8`, `react@19`) | ▶ LANCER LE SERVEUR (`serve.mjs`) |
| **API Express** | a JSON notes API (`express@5`) | ▶ LANCER LE SERVEUR (`server.js`) |
| **CLI Node** | a command-line tool, options read with Node's own `parseArgs` (no package) | ▶ EXÉCUTER `cli.js` (try `--nom Ada --fois 2`) |
| **Kata pytest** | the Roman numerals kata and its 16 tests (`pytest`) | ▶ EXÉCUTER `lancer_tests.py` |
| **Analyse pandas** | a summary of an example CSV, invented data to replace with yours (`pandas`) | ▶ EXÉCUTER `analyse.py` |

Every template installs and runs at the three isolation levels below (tested on Linux).

Your own choices:

| Choice | Options |
|---|---|
| Language | Python (pip packages), Node.js (npm packages), Shell |
| Isolation | **Conteneur Docker** — the code sees the lab's folder and nothing else; 1 GB of memory, 2 CPUs, 256 processes, no capabilities, run as you. **Bac à sable** (Linux, bubblewrap) — the system read-only, your home folder and `/run` (the Docker socket, the session bus) hidden; nothing to download. **Dossier isolé** — the packages only go in the lab (a venv, `node_modules`); the code runs as an ordinary program and could read your files. The safest level the computer offers is marked *recommandé*; one that cannot run here says why. |
| Packages | typed (`pandas, numpy==2.1, lodash@4`) or picked among suggestions |
| While scripts run | the internet cut or allowed (it is always open to install packages; a plain folder cannot cut it), and a time limit: 30 s, 1 min or 5 min |

**The bench** of a lab: its packages (✕ removes one, **+ INSTALLER** adds), its files in an editor (**+ FICHIER**, **⧉ VARIANTE** copies the file open to try another version, Ctrl+S saves — and every run saves first), **▶ EXÉCUTER** with what the script prints as it comes, **■ ARRÊTER**, **⇄ COMPARER** — tick two versions or more, 1, 3 or 5 runs each: success, median time, min–max, peak memory and whether they printed the same thing, in a table with one sentence of verdict and three charts (mean time with its min–max, each version's time along the lab's history, peak memory) — and the history (a click shows a run's output again). **RÉINSTALLER** rebuilds the environment, **SUPPRIMER** (two clicks) deletes the lab and its folder. The charts are drawn from `runs.jsonl` only: a version without a figure has no bar.

**The server of a web template** — **▶ LANCER LE SERVEUR** starts it and shows its address, `http://127.0.0.1:<port>/`, with **OUVRIR ↗** to open it in the browser; **■ ARRÊTER LE SERVEUR** (or closing Jarvis) stops it. It answers on this computer only, never from the network:

| Isolation | How the server is reached |
|---|---|
| Conteneur Docker, Bac à sable | The lab stays cut from the network. Its server listens on a socket file in the lab (`.serve/http.sock`) and Jarvis forwards `127.0.0.1:<port>` to it. |
| Dossier isolé | The server listens on `127.0.0.1:<port>` itself; its way out to the internet is not cut. |

On macOS and Windows, Docker Desktop cannot pass the socket file out of its virtual machine: a web template is served there from a **Dossier isolé** lab (Jarvis says so). A file of your own listening elsewhere (`0.0.0.0`) is not covered by this: the templates listen where Jarvis tells them (`LAB_SOCKET`, or `LAB_HOST` and `LAB_PORT`).

**By voice** — the `lab` tool does the same: *« Crée un labo Python avec pandas »*, *« Crée un labo FastAPI »*, *« Lance son serveur »*, *« Arrête »*, *« Écris un script qui… et lance-le »*, *« Compare les deux versions »*, *« Qu'est-ce qu'il y a dans mes labos ? »*. Creating, installing, running, comparing and starting a server finish in the background, and the page shows them as they happen (a lab Jarvis creates is announced on the page). Deleting a lab by voice asks for **CONFIRM** on screen.

In a container the time is measured inside it, so a container's second to start does not weigh on a comparison. The first Docker lab of a language downloads its official image once (`python:3.12-slim`, `node:22-slim`, `debian:stable-slim`); it stays on the computer (`docker image rm` removes it).

**Peak memory** — in a container, the `memory.peak` of its cgroup; in the sandbox and a folder, the largest resident size of the code, read by a small Python launcher, whose own ~10 MB are in the figure. The two ways do not count alike, so compare versions within one lab. A run stopped or out of time has no figure, nor does Windows.

Each lab is a folder of `Documents/JARVIS/labs/` — `lab.json` (what it is, its template), its scripts, its environment, and `runs.jsonl` (every run, install, comparison and server, with its time, its peak memory and the end of its output).

---

## ⌨️ Éditeur — a small code editor, with Claude beside it

**ÉDITEUR** in the navigation column opens a folder the way a code editor does: the files on the left, the code in tabs, a terminal underneath and Claude on the right. **PLEIN CADRE** gives it the whole width.

* **Files** — the folder as a tree (right-click: new file, new folder, rename, move to the trash, copy the path); **Ctrl+P** opens any file of the folder by typing part of its name, **Ctrl+Maj+F** searches every file (text or regular expression, case, whole word; a click on a result goes to the line). Pictures open as pictures.
* **The code** — colours for Python, JavaScript/TypeScript, HTML, CSS, JSON, Markdown, shell, SQL, C/C++, Java, Go, Rust, PHP, YAML and more; line numbers, the current line, matching brackets, indent kept on **Enter**, **Tab**/**Maj+Tab** on a selection, **Ctrl+/** to comment, **Alt+↑ ↓** to move lines, **Ctrl+F** / **Ctrl+H** find and replace, **Ctrl+G** go to a line, **Alt+Z** wrap long lines, **Ctrl+molette** zoom. A file keeps its encoding and its line endings. A file changed on disk by something else is reloaded if you had not touched it; if you had, a banner asks which to keep.
* **The terminal** — real shells, in tabs (**＋** opens one): your `$SHELL` (PowerShell on Windows) in a pseudo-terminal, so interactive programs work as in any terminal — `python`, `npm init`, `git commit` without `-m` (the editor opens in it), `vim`, `ssh`, colours included. The project's own `.venv` comes first on the `PATH` — never Jarvis's. **Ctrl+Maj+C / V** copy and paste, **Maj+Page↑** or the wheel goes back through the last 3,000 lines, **INTERROMPRE** sends Ctrl+C. **F5** runs the file open in a free shell (Python, Node, shell, …; an HTML or Markdown file opens in the browser). Without `ptyprocess`/`pywinpty` and `pyte` installed, it falls back to one command at a time.
* **Problems** — mistakes are underlined in waves as you type, with a dot in the margin; hover one to read it. The counter in the status bar (**✕ errors ⚠ warnings**) opens **PROBLÈMES**, the list for every open file — a click goes to the line. The checking is done by a *language server* when you have one: **pyright** (or basedpyright, pylsp) for Python, **TypeScript 7**'s own server (or typescript-language-server with an older TypeScript) for JavaScript and TypeScript, looked for in the project and in your own tools. Without one, Python still gets a quick check (syntax and names defined nowhere, e.g. `pritn`; `ruff` if it is installed) and **INSTALLER** types the install command in the terminal for you to read and run (`npm install -g pyright`) — into your tools, never into Jarvis. A server starts with the first file of its language and stops with the folder. Measured on a typo: underlined in 0.4 s with the quick check, 0.7 s with pyright.
* **Git** — the branch icon above the files (**Ctrl+Maj+G**) turns the page into a visual Git client for the open folder (see below).
* **Nothing lost** — the folder, the open files, the panels and their sizes come back on the next start; a file you had not saved when the app closed comes back too, still marked unsaved.

**The GIT mode.** On the left, the local branches (● the one you are on), the remote ones, the tags and the stashes: a click shows the commit, a **double-click** puts you on the branch (a remote one gets a local branch that follows it), **right-click** for merge, rebase, new branch, delete, and **drag a branch onto another** to merge or rebase them. In the centre, the **commit graph** of every branch — one colour per lane, the branches and tags on their commits — and under it the **diff** of what you clicked, inline or **CÔTE À CÔTE**. On the right, the changed files, **not staged** and **staged**: a double-click moves a file across, and from a file's diff **INDEXER LE BLOC** stages only the block under the cursor (exactly what `git add -p` does). Write the message — or **✦ RÉDIGER AVEC CLAUDE** writes it from what is staged, in the language of your recent commits, and says what it cost; **RELIRE** asks Claude to look over the change first (offered, never imposed) — then **VALIDER**. The toolbar: **FETCH**, **PULL**, **PUSH** (with ↑ ↓ counts), **BRANCHE**, **STASH**, **POP** and **↶ ANNULER**, which undoes the last commit (its changes stay staged), branch change or branch deletion made here — so does saying « annule ».

* **When a merge or a rebase stops on conflicts**, a banner says so and the files are listed: one opens in three panes — *la nôtre*, *la leur*, and the result to edit — with **PRENDRE LA NÔTRE / LA LEUR**, **✦ PROPOSER** (Claude's resolution, shown as a diff you apply or not), **MARQUER RÉSOLU**, then **CONTINUER** or **ABANDONNER…**.
* **Nothing destructive without asking**: abandoning changes (new files go to the trash), deleting a branch (twice when it is not merged), a forced push (`--force-with-lease`, only offered after a push was refused), dropping a stash and abandoning a merge or a rebase all go through a red confirmation bar first.
* **It is your own `git`**, with your configuration, credentials and SSH keys — no new dependency. Jarvis never types a password: a push that would ask for one stops at once with an explanation (use a credential helper, an SSH key in the agent, or the terminal below). Every operation is written in the **Journal**.
* Measured: the graph of Jarvis's repository appears about 0.2 s after the click; on a 20,000-commit test repository the first 500 commits and their lanes take 0.23 s, the next ones load as you scroll.

**Claude, and only Claude.** This page never goes through Gemini, the free gateway or the *AI Engine* setting: what it asks, it asks Claude (Opus, Sonnet or Haiku, chosen on the panel). Three modes:

| Mode | What Claude gets | What comes back |
|---|---|---|
| **DEMANDER** (**Ctrl+L**) | your question, the file open (with line numbers) and the selection | an answer; each code block can be copied or inserted at the cursor |
| **MODIFIER** (**Ctrl+K** on a selection) | the request and the file | the change as *search / replace* blocks, shown as a diff — nothing is written until **✓ APPLIQUER** (and **Ctrl+Z** undoes it in one step) |
| **TÂCHE** | the request, the folder, the file open | an agent that reads, writes and runs tests in the folder (20 min at most), its steps shown as they come, then the list of files it changed (a click opens one) |

Every answer says what it cost (tokens in, out, from cache). By voice, the `editor` tool opens a file or a folder and hands a request to the panel — *« Ouvre main.py dans l'éditeur »*, *« Dans l'éditeur, ajoute la gestion d'erreur à cette fonction »*; Jarvis does not write the code itself.

**What keeps it cheap:**

* a file up to 48,000 characters (~12 k tokens) is sent whole; a longer one is sent as its outline (classes, functions, headings, with their lines) plus 120 lines either side of the selection or the cursor;
* the selection is not sent a second time when the whole file already is; line numbers are sent only to answer questions (a modification is matched on the text);
* a modification comes back as the lines that change, not the whole file; if one block does not match, it is retried once with what failed;
* a task gets only the tools it needs (read, write, edit, search, run) — measured on 2026-12-09, **~3,900 tokens fewer on every turn of the agent** (11.8 k → 7.9 k);
* a task can run `npm run …`, `npm test`, `pytest`, `git status/diff/log` without asking; in a folder without a `.venv`, installing Python packages is refused, so nothing lands in Jarvis's own environment.

The voice prompt got lighter at the same time: the list of capabilities sent with every conversation now names the tools instead of repeating their descriptions, which the model already receives with the tools — **4,850 characters (~1,100 tokens) fewer per session.**

---

## 📜 Journal — everything Jarvis did on this computer

**Journal** in the navigation column lists every action Jarvis took: each voice tool it ran, each step of an agent (Bash, Write, Edit…), each command sent from the phone. Every line says **who asked** — *Voix*, *Écrit* (typed), *Téléphone*, *Agent* or *Fenêtre* (a message the window sent by itself) — what it touched, how long it took and whether it worked.

* **The frise** — the period on one lane per source, one tick per action, red when it failed. Click a tick to open it.
* **Filters** — today, 7 days, 30 days or everything; one source; one type (files, commands, settings, messages, search, memory, projects and agents); failures only; and a search over tools, arguments and results.
* **The detail** — the arguments, the first 300 characters of the result, the agent job it belonged to.
* **↶ ANNULER CETTE ACTION** — only on the action at the top of the undo stack: it does exactly what saying « annule » does. The stack unwinds in order and starts empty at each launch, so older lines say why they can no longer be undone.
* **EXPORTER…** — the lines on screen, as CSV (opens in a spreadsheet) or JSON.
* **Garder…** — how long lines are kept: 30 days, **90 days** (default), 6 months or a year (`"journal_days"` in `config/api_keys.json`). Older lines are removed at each launch.

**No secret is written.** A field named like a password, key or token is masked whatever it holds; a value shaped like one (`sk-…`, a long hex or base64 string, `password: …`, `--token=…`, `user:pass@` in a URL, `Bearer …`) is masked wherever it appears; message bodies are cut to 80 characters. What a fact says stays in the memory: `save_memory` is journaled with its category and key only. Limit: a password the model types into a window with `computer_control` looks like any other text and is cut, not masked.

It costs no token: one line appended to `memory/journal/<YYYY-MM>.jsonl` per action, nothing sent anywhere, no voice tool. The journal is in the **MES DONNÉES** export and erased by **TOUT EFFACER**.

---

## ✦ Claude — the brain behind the voice

Gemini Live keeps the voice: it hears you, speaks, and picks the tool. **Everything that needs thinking goes to Claude**, through your own Claude subscription (Pro or Max) via [Claude Code](https://claude.com/claude-code) — no Anthropic API key, nothing billed per token.

**Connect it**

1. Install Claude Code (or the Claude Code extension for VS Code — its bundled `claude` is found automatically).
2. In a terminal: `claude setup-token`, sign in, copy the token it prints.
3. In the app: **MENU → CLAUDE**, paste the token, **SAVE & TEST**. Leave the field empty to use the login Claude Code already has on this machine.

**What Claude does**

| | |
|---|---|
| Every one-shot text call | Screen and image reading, file summaries, code, charts from a description, session summaries — Claude first, the Gemini ladder only if Claude is unavailable (not installed, signed out, over its usage limit). Grounded web search stays on Gemini: 2–5 s there against 20 s through Claude. |
| `ask_claude` | Questions that need real thought are answered by Claude; long answers go on the display. In *task* mode Claude Code works as an agent in the background (files, code, web, skills). |
| `manage_skills` | Finds a skill among the installed ones and the public catalogue ([anthropics/skills](https://github.com/anthropics/skills)), installs it, or has Claude **write a new one** from your description. Skills live in `workspace/.claude/skills/` — or, with `space`, in one of the IT skill spaces below. |
| `agents` | A **team of IT specialists**: a lead plans, one agent per domain (security, network, DevOps, cloud, data…) works with its own skills — two at a time —, a reviewer checks. See *Agents* below. |
| `create_document` | A PDF (printed by Chromium from Claude's HTML) or a slide deck designed by Claude Opus as an agent: it picks an art direction for the subject (never the look of the last decks, or the `style` the user asked for), builds the slides as a web page, checks and fixes them in Chromium, then `core/html_deck.py` converts the page to PowerPoint (design as each slide's background, words as editable text boxes). Each deck also ships as a self-contained web presentation (`.html`) and, unless `motion` is false, a motion-design MP4 made by a second agent. Saved in `Documents/JARVIS/documents` and `Videos/JARVIS/motion`. |
| `create_motion_video` | Motion design: Claude writes the animation, it is rendered frame by frame on a virtual clock and encoded to H.264, Claude reviews four frames and fixes what it sees. Plays on the HUD; saved in `Videos/JARVIS/motion` with its HTML. |

Switch back to Gemini for everything with **MENU → CLAUDE → GEMINI ONLY**.

---

## 🪙 Free gateway — fewer Claude tokens

Most one-shot calls are small and frequent: a phone ringing, a button to find, a line to classify. Each one used to be a `claude -p` run counted against your subscription's usage limit — the same limit documents and projects need. A self-hosted gateway pools the **free tiers of dozens of providers** (Groq, Cerebras, Mistral, OpenRouter's free models…) behind one OpenAI-compatible endpoint and fails over between them by itself. JARVIS speaks to either of these:

| Gateway | Start it | URL to paste |
|---|---|---|
| [OmniRoute](https://github.com/diegosouzapw/OmniRoute) | `npm install -g omniroute && omniroute` | `http://localhost:20128/v1` |
| [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) | `curl -fsSL https://freellmapi.co/install.sh \| bash` (Docker) | `http://localhost:3001/v1` |

Add your provider keys on the gateway's dashboard, copy the gateway's own key, then **MENU → CLAUDE → FREE GATEWAY**: URL, key, **SAVE & TEST**.

| Call | Order |
|---|---|
| FAST (default for the gateway) | gateway → Claude → Gemini ladder |
| SMART | Claude → Gemini ladder → gateway (tick *SMART CALLS FIRST* to lead with the gateway) |
| Grounded search | Gemini only — grounding metadata exists nowhere else |

A gateway that is down, out of quota or refusing the key is rested (2 to 30 minutes) instead of being retried on every call, and a reply cut off by a provider's output cap is never used. Images stay off the gateway unless `"gateway_vision": true`. Prompt compression (OmniRoute's RTK/Caveman engines, FreeLLMAPI's pipeline) is set on the gateway's dashboard; `"gateway_compression"` sends a per-request override. Model names, kind and extra headers can be overridden in `config/api_keys.json` (`gateway_model_fast`, `gateway_model_smart`, `gateway_kind`, `gateway_headers`) — see `core/gateway.py`.

The same panel shows **today's tokens per engine** (Claude, Claude tasks, gateway, Gemini), counted in `config/usage.json`, so a saving is a number rather than a feeling.

---

## 🏗️ Projects

*"Crée un projet : une appli de budget pour étudiants"* — *"Continue le projet budget"* — *"Où en est mon clone de Calendly ?"*

`ask_claude`'s task mode forgets the job when it ends. A **project** is a codebase that grows over days, so each one gets a folder in `Documents/JARVIS/projects/<name>/`, a state file, and a method: the **[Replica](https://github.com/Jakeschincariol/replica-skill)** skills (MIT, vendored in `skill_packs/replica/`), where each step reads what the previous one wrote in `replica/`.

| Kind | Steps |
|---|---|
| Clone of an existing app (`clone_of`) | recon → architect → design → build → backend → test → diff → entrepreneur → brand → launch |
| Your own idea (`description`) | spec → architect → design → build → backend → test → diff |

`spec` turns your description into the recon map and feature matrix Replica expects, so the whole pack works on original projects too. `deploy` never runs on its own: asked for by name, it stops at the checklist of what only you can do.

Built to spend as little as it can:

- **One step per request** by default (`steps` up to 3). You decide when the next hour of Opus is worth it.
- **Every step is a fresh session.** What carries over is `replica/*.md` and a short, prompt-cached `CLAUDE.md` brief — not a transcript replayed on every turn.
- **Only architect, build, backend and free-form changes get the agent model** (Opus by default); research, specs, tests and scoring run on Sonnet. Override with `project_models` / `project_model_light`.
- **The pack lives in each project's `.claude/skills/`**, not in `workspace/`, so ordinary `ask_claude` tasks never pay for eleven skill descriptions they do not use.

`status` shows each step, the feature-parity score (`parity.py`: features done, must-haves done) and the Claude tokens the project has used. Projects need Claude (they are hidden in *Gemini only* mode).

---

## 🧭 Scrum — project management, drawn

*"Crée un espace Scrum pour notre projet Ydays : un assistant vocal pour étudiants"* — *"Fais-moi la matrice RACI"* — *"Montre le SWOT"* — *"Montre la matrice de chaleur"* — *"Fais-moi le cahier des charges"* — *"Exporte le cahier des charges en Word"* — *"Exporte le dossier en PDF"*

The other half of a project: the deliverables a project-management course or a client asks for. Each workspace is a folder in `Documents/JARVIS/scrum/<name>/`, built step by step by the skills in `skill_packs/scrum/`:

| Step | Deliverables |
|---|---|
| `cadrage` | Bête à cornes (APTE) · diagramme pieuvre (FP / FC with criteria, level, flexibility) · SWOT with TOWS strategies · product vision |
| `parties-prenantes` | Internal and external stakeholders on a power / interest grid · RACI matrix |
| `discovery` | Personas · discovery backlog (hypotheses, questions, experiments, spikes) |
| `cahier-des-charges` | Functional specification after NF EN 16271: context, measurable objectives, scope and exclusions, users, life-cycle situations, functional requirements tied to the pieuvre's functions, non-functional requirements (criterion · level · flexibility F0–F3), technical environment, organisation, budget, deliverables, acceptance, support, glossary, traceability matrix — as a numbered document, in PDF and Word |
| `backlog` | Product goal · epics · user stories with acceptance criteria, points, MoSCoW, plus bugs, technical items and time-boxed spikes · story map · backlog health (estimates, ready points vs velocity, 20/30/50 shape) · value / effort matrix · DoR / DoD · the **Scrum framework** page: the three artefacts and their commitments, the Scrum Team, the events checked against the Scrum Guide 2020 timeboxes |
| `sprint` | Sprint goal (why), items (what), tasks of a day or less (how) · capacity vs commitment · sprint board · burndown · Increment · Sprint Review and retrospective · velocity · product burn-up |
| `risques` | Risk register · risk matrix (probability × impact) before and after treatment · heat map with the exposure by category |
| `planning` | Gantt with phases, sprints and milestones · Scrum ceremonies |

**The agent writes data, not drawings.** Each step is a fresh Claude agent (Sonnet by default) that writes a few kilobytes of JSON in `scrum/`. `render.py` draws every deliverable locally as HTML and SVG, the same way every time, and validates the data while it is at it (exactly one *A* per RACI row, an FP links two elements, points on the Fibonacci scale, a sprint within its capacity). So:

- **show** puts a deliverable on the HUD, **open** opens the dashboard in the browser and **export** prints the whole dossier to an A4 landscape PDF, all for **zero tokens**; *"exporte le cahier des charges"* gives the specification alone, in A4 portrait PDF and in an editable Word file;
- **task** changes anything in words (*"ajoute un risque sur le planning"*, *"US-04 est terminée"*); only the JSON it touches is rewritten;
- **run** redoes one step or a single deliverable (*"refais juste le SWOT"*), **continue** goes on with the next steps (`steps` up to 8 for the whole pipeline).

**The cahier des charges is assembled, not copied.** Its own file holds what no other deliverable says; the need statement, the interaction diagram and its functions, the stakeholders, the RACI, the risks and the Gantt are drawn from their own files, so the document cannot contradict the diagrams. Every requirement points to the pieuvre function it serves and every user story to the requirement it implements; the checker flags a function nobody serves, a must-have no story implements, a requirement with no acceptance criteria, a non-functional requirement without a level, vague words (*rapide, intuitif, etc.*) and missing exclusions. Asking for it brings the whole dossier along: every step not done yet runs with it, in order — on a new project, the eight steps.

**Every step is checked by the assistant, not by the agent.** An agent runs unattended with a short Bash allowlist and some commands it writes are refused (a shell loop over the JSON files is). So after each step the assistant runs `render.py --check` itself, hands the exact errors to a short correction run (twice at most) and only marks the step done when the check passes. A step left partial does not stop the chain; the final report says which ones need another look.

Sources can be handed in at creation (`sources`: a brief, a cahier des charges in PDF, DOCX or text). Override the model with `scrum_model`, or per step with `scrum_models`, in `config/api_keys.json`. Like projects, Scrum needs Claude and is hidden in *Gemini only* mode.

---

## ◈ Direction Projet — one brief, the whole project

**DIRECTION PROJET** in the navigation column swaps the dashboard for a page of its own (the conversation stays on the right). Describe the project once — as a **free prompt**, or through a **12-question questionnaire** (type, need, users, must-haves, later, setting, team, deadline, budget, imposed stack, personal data, notes) — tick the phases, and one background job chains them:

| Phase | What runs | Where it lands |
|---|---|---|
| Dossier Scrum & cahier des charges | the 8 Scrum steps, then the cahier des charges printed to PDF and Word | `Documents/JARVIS/scrum/<name>/` |
| Modèle du domaine (DDD) | ubiquitous language → bounded contexts and context map → aggregates (`skill_packs/ddd/`), drawn from the cahier des charges and the backlog, checked by `ddd.py` | same workspace, `livrables/ddd.md` |
| Chiffrage | WBS → estimation → budget → TCO → pitch (`skill_packs/chiffrage/`), built on the backlog and the bounded contexts, every figure computed by `chiffrage.py` | same workspace, `livrables/chiffrage.md` |
| Code | the Replica pipeline for an original idea, `spec` → `diff`, started from the cahier des charges, the backlog, the domain model and the estimate copied into `docs/` | `Documents/JARVIS/projects/<name>/` |
| Présentation | the defence deck (PowerPoint + web) built on the pitch, the figures and the context map — only once the other ticked phases are complete | `Documents/JARVIS/documents/` |

**The domain model is the join between the project file and the code** (Eric Evans, *Domain-Driven Design*, 2003). The specification says what is wanted in the client's words; three Sonnet agents turn those words into the model the code is written in:

- `domaine` — the **ubiquitous language** (each term with its definition, its name in the code and the synonyms to avoid), the subdomains — the **core** that makes the product worth building, the supporting ones, the **generic** ones to buy or take open source — with an honest approach for each (a CRUD back-office stays Smart UI), the domain vision statement and the questions a domain expert should settle;
- `contextes` — the **bounded contexts**, each backlog story and requirement given to exactly one, the external systems of the cahier des charges, and the **context map** (customer-supplier, conformist, anticorruption layer, open host service, published language, shared kernel, separate ways);
- `modele` — per context: **aggregates** with their root and the invariants they protect (taken from the RG rules), entities, value objects, services, repositories for roots only, **specifications** taken from the acceptance criteria, domain events between contexts, modules.

`ddd.py` checks it all locally (a story in two contexts, a reference to an entity inside another aggregate, a repository for something that is not a root, a model name missing from the glossary or on an *avoid* list are found the same way every time) and writes `livrables/ddd.md` with the context map as a Mermaid diagram and the traceability story → context → aggregate. Then the model flows downstream: the **chiffrage** keeps each work package inside one context (bought generic subdomains become integration packages, each anticorruption layer a package, aggregates count as ILF in the function points); the **code** project gets `docs/ddd/`, and its `spec`, `architect`, `build`, `backend` and `test` steps follow it — a folder per context, one transaction per aggregate, the glossary's names in classes, tables, routes and tests; after the build, `ddd.py --code` reads the code back (model names found, words to avoid used) for **zero tokens**; the **deck** gets the core and the context map.

The questionnaire becomes the brief locally, with no model call. Each step is the same one the `scrum` and `project` tools run, with the same checks, so a project started here can be continued by voice and the other way round. The page shows how many agent runs each phase costs and on which model, follows every step live, and opens each output. **Nothing is done twice:** launching again on the same name resumes where it stopped — after the STOP button (it ends after the step in progress), Claude's usage limit, or a step left partial that the next ones build on. The brief is kept in `Documents/JARVIS/direction/<name>/brief.md`. Override the models with `ddd_model` / `ddd_models` and `chiffrage_model` / `chiffrage_models`.

---

## 🤖 Agents — a team of IT specialists

*"Monte une équipe d'agents pour sécuriser et dockeriser mon API Flask"* — *"Demande à l'agent réseau un plan d'adressage pour trois VLAN"* — *"Propose-moi d'abord le plan"* — *"Où en est la mission ?"* — *"Arrête les agents"*

`ask_claude`'s task mode is one agent doing everything with every skill in sight. The `agents` tool is a **team**: a lead splits the request into tasks, each task goes to the specialist of one IT domain, and a reviewer checks the result.

```
request ─► lead         one Claude call, no tools: the plan — tasks, each owned by one
                        specialist, with deliverables, acceptance criteria, dependencies
        ─► specialists  one fresh Claude Code agent per task, two at a time when the
                        tasks are independent, each seeing ONLY its own domain's skills
        ─► checks       the assistant checks every task itself — handoff written,
                        deliverables there — and sends what is missing back, once
        ─► reviewer     reads the handoffs and deliverables against the criteria, writes
                        REPORT.md, lists issues; each issue gets one correction run
```

| Action | |
|---|---|
| `create` | A mission: plan, specialists, review, report — in the background |
| `plan` | The plan only, on the display; `continue` starts it |
| `delegate` | One specialist does one task — no plan, no review (the space is named, or found from the request's words) |
| `continue` | Runs what is not done yet: a task left partial, failed, blocked, stopped, or interrupted by closing the app |
| `cancel` | Stops a running mission within a second or two; what is done is kept |
| `status`, `list`, `open`, `spaces` | Read a mission, the missions, its folder, the specialists |

`target` points the team at your own code: a folder, a file, or the name of one of your **projects** — never a whole tree: your home folder, Documents, the Desktop, a drive root or a system folder are refused, since the agents may change what they are given. Each mission lives in `Documents/JARVIS/agents/<name>/`: deliverables and `REPORT.md` in `work/`, what each specialist did in `handoffs/T1.md…`, the plan in `PLAN.md`.

**The specialists hand over through files, not transcripts.** A specialist starts fresh and reads only the handoffs of the tasks it builds on — a few kilobytes — where a single long agent would carry everything it ever read into every later turn.

Built to spend as little as it can:

- **The plan is one call without tools**, and a delegation skips it.
- **The lead is told every task is an agent run** and to use as few as the request allows — five at most (`agents_max_tasks`).
- **A specialist sees its own domain's skills only** — not sixteen domains of skill descriptions on every turn.
- **Specialists and the reviewer run on Sonnet** (`agents_models`, `agents_model`, `agents_review_model`); only the lead uses the smart tier.
- **Checking is the assistant's, for free.** Correction runs get the exact problems and happen once. A one-task mission is not reviewed unless asked.
- **It never locks the rest of the app out.** All missions together hold at most `claude_agent_slots − 1` agent slots (three slots by default, up from two), so documents, projects and `ask_claude` always have one.

`status` shows each task, its model, minutes and tokens, and the review. Like projects, the team needs Claude and is hidden in *Gemini only* mode.

## 🧰 Skill spaces — one per IT domain

`skill_spaces/` holds one folder per domain — **programming, web, mobile, desktop, cyber, network, infra, cloud, devops, database, data, ml, ai-agents, design, qa, architecture** — and each is the toolbox of one specialist: a `SPACE.md` (its role, the words that route work to it, its model, its shell presets) and its skills. Each space starts with one skill written for it, and four of them bring a tested tool: a secret scanner (`cyber`), a VLSM subnet planner (`network`), a WCAG contrast checker (`design`) and a CSV profiler (`data`), all standard-library Python.

Spaces grow by voice: *"crée un skill Terraform pour l'espace infra"*, *"installe un skill de pentest dans l'espace cyber"*, *"liste les skills de l'espace réseau"* — `manage_skills` with a `space`. A skill in a space is used by that specialist and paid for by no other Claude run.

A specialist's shell access is an allowlist, and a space can only add **named presets** (`git-read`, `python-dev`, `net-read`…) whose commands are defined in `core/spaces.py`: nothing in a space — or in a skill downloaded into one — can widen it. None of them deletes, deploys, pushes, applies infrastructure or scans another machine; specialists write the files and list those commands for you. Details, presets and settings: [skill_spaces/README.md](skill_spaces/README.md). `python -m core.spaces --check` validates every space.

---

## 📋 Requirements

| Requirement | Details |
| --- | --- |
| **OS** | Windows 10/11, macOS, or Linux |
| **Python** | 3.11, 3.12 or 3.13 |
| **Microphone** | Required for voice interaction (and for the "Hey Jarvis" wake word) |
| **Speakers** | Required for voice replies |
| **API Key** | Free Gemini API key (entered on first launch → `config/api_keys.json`) |
| **Claude** *(recommended)* | Claude Code signed in with a Claude Pro or Max subscription. Without it Gemini answers everything |
| **GPU** | **Not required.** The avatar is rendered in software, and so is HUD video |
| **YouTube on the HUD** | `yt-dlp`, installed by `setup.py`. Without it, local files and direct URLs still play and YouTube links open in the browser with an explanation |
| **Wake word** *(optional)* | One-click download from MENU → WAKE WORD (`openwakeword`, a few MB, fully local) |

---

## 🗂️ Project Structure

```
Mark LV/
├── main.py                   # Core loop — Gemini Live session, audio I/O, viseme extraction, tool dispatch
├── ui.py                     # PyQt6 HUD — avatar canvas, waveform, log panel, settings drawer, camera feed
├── ui_editor.py              # The ÉDITEUR page — tabs, colours, tree, terminal tabs, PROBLÈMES, Claude panel (loaded when opened)
├── ui_git.py                 # The ÉDITEUR's GIT mode — refs, commit graph, diffs, staging, conflicts (loaded when opened)
├── ui_journal.py             # The JOURNAL page — frise, filters, detail, undo, export (loaded when opened)
├── setup.py                  # OS-aware installer (skips wrong-OS dependencies, checks your Python)
├── .gitignore                # Keeps your API key, TLS key and memories out of the repository
├── plugins/
│   └── _template.py          # Copy this to write a new skill — one file, drop in, done
├── actions/                  # Bundled skills — each self-describes via a TOOL dict + handler
│                             #   Everything here drives the COMPUTER, which is what decides
│                             #   whether a new skill belongs in this folder at all.
│   ├── web_search.py         # Gemini + DDG parallel search (news, research, price, compare)
│   ├── screen_processor.py   # Screen & webcam capture for vision
│   ├── background_monitor.py # User-configured topic watching — daily DDG check
│   ├── proactive.py          # Proactive 2.0 — time/context/rotation-aware check-ins
│   ├── reminder.py           # OS-native scheduled notifications
│   ├── system_monitor.py     # CPU / RAM / GPU / temperature telemetry
│   ├── computer_settings.py  # Volume, brightness, WiFi, power (per-OS)
│   ├── computer_control.py   # Keyboard shortcuts, mouse, window management
│   ├── open_app.py           # Application launcher (per-OS name map)
│   ├── browser_control.py    # Web browser control
│   ├── file_controller.py    # File system operations
│   ├── file_processor.py     # Document reading and summarization
│   ├── send_message.py       # Messaging integration
│   ├── weather_report.py     # Live weather data
│   ├── video_player.py       # Plays video on the HUD, where the avatar normally is
│   ├── project.py            # Software projects, one folder each, built step by step with Replica
│   ├── scrum.py              # Scrum deliverables, one workspace each, drawn locally
│   ├── ddd.py                # Runs the DDD pack in a Scrum workspace; reads the code back (no voice tool)
│   ├── chiffrage.py          # Runs the chiffrage pack in a Scrum workspace (no voice tool)
│   ├── direction.py          # Direction Projet: Scrum → DDD → chiffrage → code → deck in one job
│   ├── agents.py             # The agent team, by voice: missions, delegation, status
│   ├── lab.py                # LABORATOIRE: isolated labs (Docker, bubblewrap, folder) — run, compare, serve
│   ├── lab_templates/        # The files of the lab templates (Flask, FastAPI, React + Vite…), copied into a new lab
│   ├── editor.py             # ÉDITEUR: files, search, terminal runs and shells (pseudo-terminal), and the Claude-only ask / edit / task
│   ├── lsp.py                # ÉDITEUR: diagnostics — a small Language Server Protocol client, and Python's quick check
│   ├── git_client.py         # ÉDITEUR: Git through the user's own `git` command — log, lanes, status, hunks, never a prompt
│   └── desktop.py            # Desktop and taskbar control
├── skill_packs/
│   ├── replica/              # Replica skills (MIT), copied into each project — not loaded globally
│   ├── scrum/                # Scrum skills + render.py, copied into each workspace
│   ├── ddd/                  # Domain-Driven Design skills + ddd.py: the join Scrum file → code
│   └── chiffrage/            # Estimate & costing skills + chiffrage.py, copied the same way
├── skill_spaces/             # One folder of skills per IT domain, one specialist agent each
│   └── <domain>/SPACE.md     #   the specialist's role, routing words, model, shell presets
├── memory/
│   ├── memory_manager.py     # Load/save long_term.json — sessions, monitors, identity
│   ├── memory_graph.py       # GRAPHE MÉMOIRE — facts + saved conversations as blocks, the links drawn between them
│   ├── config_manager.py     # api_keys.json access — key, OS, name, voice, colour, toggles
│   └── long_term.json        # Persistent store — created on first run
├── core/
│   ├── gemini.py             # One place for every one-shot Gemini call — model ladder, timeouts, cooldowns
│   ├── gateway.py            # Free LLM gateway (OmniRoute / FreeLLMAPI) — a rung before or after Claude
│   ├── claude.py             # Claude Code runs — one-shot calls and agents, slots, cancellation
│   ├── orchestrator.py       # The agent team — lead, specialists in parallel, checks, reviewer
│   ├── spaces.py             # Skill spaces — discovery, routing, shell presets, --check
│   ├── usage.py              # Tokens spent per engine per day (config/usage.json)
│   ├── prompt.txt            # All prompt wording — {tokens} are filled from the live system at startup
│   ├── avatar.py             # Avatar renderer — lighting, pose, expression, mouth (QPainter)
│   ├── avatar_mesh.py        # Head geometry — loads the face, generates skull/neck/rigs
│   ├── face_model.obj        # The face itself (MediaPipe canonical model, Apache-2.0, 25 KB)
│   ├── viseme.py             # Transcript → mouth shapes, fused with the audio's timing
│   ├── echo.py               # Tells your voice from the assistant's own echo; self-calibrating
│   ├── hotkey.py             # Push-to-talk chord — global on Windows, windowed fallback elsewhere
│   ├── undo.py               # One shared undo stack — actions register how to reverse themselves
│   ├── journal.py            # The action journal — one JSONL line per action, secrets masked
│   ├── geo.py                # Places on the globe — locate a town, find names in a text, coastlines
│   ├── confirm.py            # Irreversible-action gate — the token is issued by the UI, not the model
│   ├── audio_devices.py      # Microphone / speaker list — filtered, measured, resolved by name
│   ├── plugin_loader.py      # Plugin engine — discovery, validation, crash isolation
│   ├── action_loader.py      # Bundled-action engine — the built-in twin of plugin_loader
│   └── wake_word.py          # Local "Hey Jarvis" detector — own thread, offline, opt-in
└── config/
    ├── api_keys.json         # API key, name, voice, colour, toggles — created on first launch (git-ignored)
    └── certs/                # Local CA + TLS pair for the phone app — generated locally (git-ignored)
```

---

## 🙏 Third-Party Assets

| Asset | Source | Licence |
| --- | --- | --- |
| `core/face_model.obj` | [MediaPipe](https://github.com/google-ai-edge/mediapipe) canonical face model — 468 vertices of measured human face geometry | Apache License 2.0 |
| `config/fonts/CormorantGaramond-*.ttf` | [Cormorant Garamond](https://fonts.google.com/specimen/Cormorant+Garamond) — the Cormorant Project Authors | SIL Open Font License 1.1 |
| `config/fonts/Inter-*.ttf` | [Inter](https://fonts.google.com/specimen/Inter) — the Inter Project Authors | SIL Open Font License 1.1 |
| `config/fonts/Rajdhani-*.ttf` | [Rajdhani](https://fonts.google.com/specimen/Rajdhani) — Indian Type Foundry | SIL Open Font License 1.1 |
| `config/geo/coast.json`, `config/geo/places.json` | [Natural Earth](https://www.naturalearthdata.com) 1:110m coastlines and 1:10m populated places, converted by `config/geo/build_geo.py` — Made with Natural Earth | Public domain |

---

## 🔒 Your Data

Everything stays on your machine. There is no MARK server, no telemetry and no account.

| What | Where | Notes |
|---|---|---|
| Gemini API key, plugin credentials | `config/api_keys.json` | **Plaintext.** Anyone with your user account can read it. Treat it like a password file. |
| Phone app: local certificate authority + server certificate | `config/certs/` | Generated locally. The authority's private key never leaves the machine; its certificate (no secret in it) is what the phone installs. Name-constrained to private network addresses. |
| Phone app: paired phones | `config/remote_devices.json` | Hashes of the phones' tokens. **FORGET PHONES** in Remote Control empties it; a phone unused for 30 days is dropped. |
| Claude token (from `claude setup-token`) | `config/api_keys.json` | Same file, same care. Handed only to the `claude` process this app starts. |
| What the assistant remembers about you | `memory/long_term.json` | Delete a fact in **GRAPHE MÉMOIRE** (its block → SUPPRIMER CE SOUVENIR). |
| Saved conversations (summaries), the links you drew, where the blocks sit | `memory/memory_graph.json` | Delete one in **GRAPHE MÉMOIRE**; the previous file is kept once as `memory/memory_graph.backup.json`. |
| What was said in each saved conversation | `memory/conversations/` | One file per conversation, deleted with its block in **GRAPHE MÉMOIRE**. |
| What Jarvis did: tools, agent steps, phone commands | `memory/journal/` | One file per month, secrets masked. Kept 90 days by default (**JOURNAL → Garder…**). |
| Labs: their scripts, packages and run history | `Documents/JARVIS/labs/` | Outside the project folder. **SUPPRIMER** on a lab deletes its folder. |
| ÉDITEUR: the folder and files open, recent folders, the terminal's last commands | `config/editor.json` | Rewritten as you work; delete it to start afresh. |
| ÉDITEUR: code you had not saved when the app closed | `config/editor_unsaved.json` | Read and emptied at the next start, when the buffers come back. The code you send to Claude goes to Anthropic like any other Claude request. |

**MES DONNÉES** (top bar of **GRAPHE MÉMOIRE**) is the right of access and the right to erasure:

* **EXPORTER MES DONNÉES** writes `Documents/JARVIS/mes-donnees-<date>.zip`: a `LISEZ-MOI.html` that opens in any browser (the facts, every conversation with its sentences, the links), and the raw files (`long_term.json`, `memory_graph.json`, `conversations/`, the token counters, the settings). Never a secret: every setting whose name looks like a key, a token, a password or a certificate is left out.
* **TOUT EFFACER…** asks twice: a warning that offers the export first, then the word `EFFACER` typed by hand. It deletes the facts, every conversation and its sentences, the links, the action journal, the token counters — and the backups, or it would not be an erasure. Jarvis starts a new, empty conversation. Said aloud (« efface tout ce que tu sais »), it goes through the on-screen confirmation the model cannot press.
* The panel also lists where else Jarvis writes for you (course syntheses, labs, `Documents/JARVIS`, the Éditeur's state) — your documents, neither exported nor erased from there — and says plainly what it cannot erase: what was already sent to Gemini and Claude, with links to Google's and Anthropic's privacy policies.

Those inside the project folder are listed in `.gitignore`, so a fork or a pull request cannot leak them by accident. **If you have already committed `config/api_keys.json` anywhere public, revoke that key** at [aistudio.google.com](https://aistudio.google.com/app/apikey) and generate a new one — removing the file in a later commit does not remove it from the history.

Your voice is streamed to Google's Gemini Live API while a session is open, and stops when you mute or close the app. The text of requests the assistant hands to Claude — and any screenshot or file it is asked to read — goes to Anthropic through Claude Code.

---

## ⚠️ License

Personal and non-commercial use only.
Licensed under **[Creative Commons BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)**.

---

## 👤 Connect with the Creator

Engineered by a developer building a real-world JARVIS-style assistant.
⭐ **Star the repository to support the journey to Mark 100.**

| Platform | Link |
| --- | --- |
| YouTube | [@FatihMakes](https://www.youtube.com/@FatihMakes) |
| Instagram | [@fatihmakes](https://www.instagram.com/fatihmakes) |
