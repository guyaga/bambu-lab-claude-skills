<p align="center">
  <img src="assets/cover.png" alt="Bambu Lab Claude Skills" width="100%">
</p>

<h1 align="center">Bambu Lab Claude Skills</h1>

<p align="center">
  A pack of three <a href="https://docs.claude.com/en/docs/claude-code/skills">Claude Code Skills</a> that take you from
  <em>"I want a thing"</em> to <em>plastic on the build plate</em> — without leaving the terminal.
</p>

<p align="center">
  <b>Made for the <a href="https://www.yuv.ai">YUV.ai</a> community.</b>
</p>

---

## What's in the pack

| Skill | What it does |
|---|---|
| **`bambu-studio-ai`** | Full Bambu Lab printer control + automation. Search or generate a model → analyze it → colorize → preview → open Bambu Studio → slice → print → monitor the job. Supports all 10 Bambu printers (A1 Mini, A1, P1S, P2S, X1C, X1E, H2C, H2S, H2D, X2D), both LAN and Cloud mode. |
| **`logo-to-keychain`** | Logo, wordmark, or flat cartoon → a **print-ready multi-colour keychain**. Outputs a watertight `.stl` plus a Bambu Studio `.3mf` with every colour pre-assigned to an AMS filament. Uses direct geometric extrusion (not AI mesh generation), so flat designs print clean and sharp. |
| **`meshy-3d-print`** | Image → 3D model via the [Meshy](https://www.meshy.ai) API. Handles remeshing and retexturing, exports STL/OBJ/GLB. Best for organic / sculptural objects like figurines and characters. |

They compose. A typical run looks like:

```
"make me a keychain from this logo and print it"
        ↓
logo-to-keychain  →  .3mf with 4 colours assigned
        ↓
bambu-studio-ai   →  slice, send over LAN, monitor to completion
```

```
"generate a small dragon figurine and print it"
        ↓
meshy-3d-print    →  image-to-3D mesh
        ↓
bambu-studio-ai   →  analyze, orient, supports, slice, print
```

---

## Install

Clone into your Claude Code skills directory:

```bash
# macOS / Linux
git clone https://github.com/guyaga/bambu-lab-claude-skills.git /tmp/blcs
cp -r /tmp/blcs/skills/* ~/.claude/skills/

# Windows (PowerShell)
git clone https://github.com/guyaga/bambu-lab-claude-skills.git $env:TEMP\blcs
Copy-Item -Recurse $env:TEMP\blcs\skills\* $env:USERPROFILE\.claude\skills\
```

Then restart Claude Code and check they registered:

```
/skills
```

You can also drop any single skill folder in on its own — they don't depend on each other.

### Python dependencies (`bambu-studio-ai`)

```bash
pip install -r skills/bambu-studio-ai/requirements.txt
```

### Configure your printer

```bash
cp skills/bambu-studio-ai/config/config.example.json skills/bambu-studio-ai/config.json
cp skills/bambu-studio-ai/config/.secrets.example.json skills/bambu-studio-ai/.secrets.json
```

Fill in your printer model, LAN IP, serial, and access code. Both files are gitignored — **never commit them**.

For LAN mode you need **Developer Mode** enabled on the printer:
`Settings → General → LAN Only Mode / Developer Mode`. On an X1C this is also what allows a job to be sent over MQTT without touching the touchscreen.

### API keys

`meshy-3d-print` needs a Meshy key. Export it rather than pasting it into the skill file:

```bash
export MESHY_API_KEY=msy_your_key_here
```

---

## Platform notes

`bambu-studio-ai` was written macOS-first. The pure-Python parts — `analyze.py`, `generate.py`, `colorize`, `search.py`, `slice.py`, `preview.py`, `monitor.py` — run fine anywhere. What's macOS-specific:

- Launching Bambu Studio via `open -a`
- Homebrew cask installs
- `osascript` notifications

On **Windows**, the local backend needs a small patch to point at the Bambu Studio `.exe` path and to use a Windows notification path instead of `osascript`. On **Linux**, point it at the AppImage. Everything else — MQTT send, FTP upload, status polling — is cross-platform.

---

## Safety

3D printers are hot, motorized machines. These skills can slice and send jobs autonomously, which means an agent can start a print you're not standing next to. Keep `print_mode: manual` in your config until you trust a workflow end to end, and don't leave an unattended printer running on a bed you haven't checked.

---

## Credits

- **`bambu-studio-ai`** — created by [TieGaier](https://github.com/TieGaier), MIT licensed. See `skills/bambu-studio-ai/LICENSE`.
- **`logo-to-keychain`**, **`meshy-3d-print`** — by [Guy Aga](https://github.com/guyaga).
- Bambu Lab, Bambu Studio, and AMS are trademarks of Shenzhen Tuozhu / Bambu Lab. This is an unofficial, community-built toolkit and is not affiliated with or endorsed by Bambu Lab.

Packaged for the **[YUV.ai](https://www.yuv.ai)** community. Go print something.
