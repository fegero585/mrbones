# Mr. Bones

A talking skeleton that runs on a Raspberry Pi 4 (hostname `ClaudeBones`). Say the wake word and he listens, sends what you said to Claude, and answers in a deep voice while his jaw moves and his eyes light up.

## Hardware

| Part | Details |
|---|---|
| Computer | Raspberry Pi 4 |
| Jaw servo | Futaba S3003, powered by a 5V 4A wall adapter (servo cable order: +, −, data) |
| Circuit | Adafruit Perma-Proto HAT (mini, no EEPROM), plugged straight onto the Pi |
| Eye LEDs | GPIO 23, through a resistor |
| Microphone | Seeed reSpeaker Lite USB 2-mic array |
| Speaker | Anker SoundCore 2 on an AUX cable from the Pi's headphone jack |
| Shutdown button | Tactile button on GPIO 3 (SCL1) and ground, using `dtoverlay=gpio-shutdown` in `/boot/firmware/config.txt`. Press it to shut down safely, and press it again to power on. |

## Files

| File | What it does |
|---|---|
| `bones.py` | The main program: wake word, Claude, voice, jaw, eyes, radio, weather, Wikipedia |
| `ears.py` | Listens on the reSpeaker with Vosk: wake word and speech-to-text |
| `prompts/` | Personalities, one `.txt` file each: `normal`, `spooky`, `apocalypse` |
| `mrbones.service` | Backup copy of the startup service (the live copy is in `~/.config/systemd/user/`) |
| `jaw_tuner.py` / `jaw_test.py` / `servo_test.py` | Tools for tuning and testing the jaw servo |
| `mic_check.py` / `ears_test.py` | Tools for testing the mic and wake word |
| `sounds/` | Sound effects (rattle) |
| `.env` | Your Claude API key. **This file is not on GitHub** (it's in `.gitignore`). |

## Setup on a fresh Pi

1. Clone the repo into `~/mrbones`, make the virtual environment, and install the packages:
   ```bash
   cd ~/mrbones
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Download the Vosk model `vosk-model-small-en-us-0.15` into `~/mrbones/models/`.
3. Download the Piper voice `en_US-ryan-medium` (`.onnx` and `.onnx.json`) into `~/mrbones/`.
4. Create `~/mrbones/.env` with one line and no quotes:
   ```
   ANTHROPIC_API_KEY=your-key-here
   ```
   Then run `chmod 600 ~/mrbones/.env`.
5. Set up start on boot (next section).

## Start on boot

Mr. Bones runs as a systemd **user** service, so he starts by himself when the Pi powers on, with no login needed.

One-time setup:
```bash
mkdir -p ~/.config/systemd/user
cp ~/mrbones/mrbones.service ~/.config/systemd/user/
sudo loginctl enable-linger $USER
systemctl --user daemon-reload
systemctl --user enable --now mrbones.service
```

What the service does:
- Waits for the sound system (PipeWire) to start.
- Waits up to about 60 seconds for Wi-Fi to reach the Claude API.
- Reads the API key from `~/mrbones/.env`.
- Runs `bones.py -p normal` with the `.venv` Python.
- Restarts him after 5 seconds if he crashes. It doesn't restart him if he quits normally.

## Everyday commands

| What you want | Command |
|---|---|
| Stop him | `systemctl --user stop mrbones` |
| Start him | `systemctl --user start mrbones` |
| Restart after editing bones.py | `systemctl --user restart mrbones` |
| Stop him starting at boot | `systemctl --user disable mrbones` |
| Turn startup back on | `systemctl --user enable mrbones` |
| Is he running? | `systemctl --user status mrbones` (press `q` to exit) |
| Watch his live output | `journalctl --user -u mrbones -f` (Ctrl+C stops watching, not him) |
| See what happened this boot | `journalctl --user -u mrbones -b --no-pager \| tail -30` |
| Connect from the laptop | `ssh fegero585@claudebones.local` |
| Shut the Pi down remotely | `sudo shutdown now` |

## Notes

- **Running him by hand for testing:** stop the service first (`systemctl --user stop mrbones`). Two copies can't share the mic and speaker. Then run:
  ```bash
  cd ~/mrbones && source .venv/bin/activate && python bones.py -p normal
  ```
  When you're done, press Ctrl+C and run `systemctl --user start mrbones`.
- **Change his startup personality:** edit `-p normal` in `~/.config/systemd/user/mrbones.service`. Then run:
  ```bash
  systemctl --user daemon-reload && systemctl --user restart mrbones
  ```
  Copy the file back into `~/mrbones/` so GitHub has the latest version.
- **Add a personality:** put a new `.txt` file in `prompts/`. The required speaking rules stay in `bones.py`.
- **Wake word:** currently "hey mister bones". To change it, edit `WAKE_WORD` and the `grammar` list in `ears.py`. The Vosk small model ignores words that aren't in its dictionary.
- **Jaw settings** are at the top of `bones.py` (`CLOSED`, `OPEN`, `JAW_TIMING`, and others). Use `jaw_tuner.py` to find new values. Stop the service first.
- **Voice settings** are at the top of `bones.py`: `PITCH`, `TEMPO`, `BASS`, `OVERDRIVE`. No reverb.
- **Radio stations** are in the `STATIONS` list in `bones.py`: SomaFM channels plus a classic rock stream.
- **Weather** comes from Open-Meteo and **facts** come from Wikipedia. Both are free and need no key.
- **API key:** if you change it, update both `~/.bashrc` and `~/mrbones/.env`. Then restart the service.

## Troubleshooting

| Problem | What to check |
|---|---|
| He doesn't talk after boot | `journalctl --user -u mrbones -b --no-pager \| tail -30` |
| API key error | `cut -c1-30 ~/mrbones/.env` should show `ANTHROPIC_API_KEY=sk-ant-…` |
| No sound | `systemctl --user status pipewire` should say running. Also check the AUX cable and the speaker's power. |
| Mic not found | Check the reSpeaker's USB cable. The service retries every 5 seconds. |
| Service won't start at boot | `loginctl show-user $USER --property=Linger` should say `Linger=yes` |
