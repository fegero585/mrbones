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
| `ears.py` | Listens on the reSpeaker. Vosk hears the wake word and tells when you stop talking; Whisper turns your question into text (see **Ears** below) |
| `ears_vosk_only.py` | Backup of the old Vosk-only ears. Copy it over `ears.py` to go back |
| `prompts/` | Personalities, one `.txt` file each: `normal`, `spooky`, `apocalypse` |
| `mrbones.service` | Backup copy of the startup service (the live copy is in `~/.config/systemd/user/`) |
| `jaw_tuner.py` / `jaw_test.py` / `servo_test.py` | Tools for tuning and testing the jaw servo |
| `mic_check.py` / `ears_test.py` | Tools for testing the mic, wake word and speech-to-text |
| `sounds/` | Sound effects (rattle) |
| `.env` | Your Claude API key. **This file is not on GitHub** (it's in `.gitignore`). |

## Setup on a fresh Pi

1. Clone the repo into `~/mrbones`, make the virtual environment, and install the packages (this includes `faster-whisper`, which can take several minutes on the Pi):
   ```bash
   cd ~/mrbones
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Download the Vosk model `vosk-model-small-en-us-0.15` into `~/mrbones/models/`:
   ```bash
   mkdir -p ~/mrbones/models && cd ~/mrbones/models
   wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
   unzip vosk-model-small-en-us-0.15.zip && rm vosk-model-small-en-us-0.15.zip
   cd ~/mrbones
   ```
3. Download the Piper voice `en_US-ryan-medium` (`.onnx` and `.onnx.json`) into `~/mrbones/`.
4. Create `~/mrbones/.env` with one line and no quotes:
   ```
   ANTHROPIC_API_KEY=your-key-here
   ```
   Then run `chmod 600 ~/mrbones/.env`.
5. Set up start on boot (next section).
6. The Whisper `base.en` model (about 150 MB) downloads by itself the first time Mr. Bones runs, so the Pi needs internet that first time. It's saved in `~/.cache/huggingface/`, not in the repo.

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

He takes about **20 seconds** to get ready after starting, mostly loading Whisper. Wait for his startup line before saying the wake word.

## Ears (speech recognition)

Mr. Bones uses two speech engines:

- **Wake word:** [Vosk](https://alphacephei.com/vosk/) small model. It's fast and always listening for "Hey Mister Bones."
- **Questions:** Vosk listens to tell when you've stopped talking, then [faster-whisper](https://github.com/SYSTRAN/faster-whisper) `base.en` turns the question into text. If Whisper fails, he uses what Vosk heard.

Whisper is much more accurate with names and longer sentences, but adds about **4 seconds** on a Pi 4. In testing (12 questions), Vosk alone got 6 wrong and Whisper got 0 wrong.

Settings at the top of `ears.py`:
- `USE_WHISPER = False` goes back to Vosk only.
- `NAME_HINT` is a list of names and words Whisper should expect (Pink Floyd, Buffalo Bills, and so on). Add to it if he keeps mishearing a word.
- `WAKE_WORD` and the `grammar` list change the wake word. The Vosk small model ignores words that aren't in its dictionary.

Tips:
- **Pause for a beat after he says "Yes?"** before asking. If you start talking right away, your first word or two may get cut off.
- "Quit" on its own is hard for the mic to catch. "Go to sleep" and "back to your grave" work more reliably.
- The bigger Vosk model (`vosk-model-en-us-0.22-lgraph`) was tested and is too slow on a Pi 4 (about a third of real-time speed), so Whisper is used instead.

## Everyday commands

| What you want | Command |
|---|---|
| Stop him | `systemctl --user stop mrbones` |
| Start him | `systemctl --user start mrbones` |
| Restart after editing bones.py | `systemctl --user restart mrbones` |
| Stop him starting at boot | `systemctl --user disable mrbones` |
| Turn startup back on | `systemctl --user enable mrbones` |
| Is he running? | `systemctl --user status mrbones` (press `q` to exit) |
| Watch his live output | `sudo journalctl _SYSTEMD_USER_UNIT=mrbones.service -f` (Ctrl+C stops watching, not him) |
| Watch only what he heard | `sudo journalctl _SYSTEMD_USER_UNIT=mrbones.service -f \| grep --line-buffered "heard"` |
| What he heard earlier today | `sudo journalctl _SYSTEMD_USER_UNIT=mrbones.service --since today \| grep "heard"` |
| See what happened this boot | `sudo journalctl _SYSTEMD_USER_UNIT=mrbones.service -b --no-pager \| tail -30` |
| Connect from the laptop | `ssh fegero585@claudebones.local` |
| Shut the Pi down remotely | `sudo shutdown now` |

(`journalctl --user -u mrbones` doesn't work on this Pi. It says "No journal files were found." Use the `sudo journalctl _SYSTEMD_USER_UNIT=...` commands above.)

## Notes

- **Running him by hand for testing:** stop the service first (`systemctl --user stop mrbones`). Two copies can't share the mic and speaker. Then run:
  ```bash
  cd ~/mrbones && source .venv/bin/activate && python bones.py -p normal
  ```
  When you're done, press Ctrl+C and run `systemctl --user start mrbones`.
- **Testing just the ears:** stop the service, then run `python ears_test.py` with the `.venv` active. It shows what Vosk and Whisper each heard.
- **Change his startup personality:** edit `-p normal` in `~/.config/systemd/user/mrbones.service`. Then run:
  ```bash
  systemctl --user daemon-reload && systemctl --user restart mrbones
  ```
  Copy the file back into `~/mrbones/` so GitHub has the latest version.
- **Add a personality:** put a new `.txt` file in `prompts/`. The required speaking rules stay in `bones.py`.
- **Jaw settings** are at the top of `bones.py` (`CLOSED`, `OPEN`, `JAW_TIMING`, and others). Use `jaw_tuner.py` to find new values. Stop the service first.
- **Voice settings** are at the top of `bones.py`: `PITCH`, `TEMPO`, `BASS`, `OVERDRIVE`. No reverb.
- **Radio stations** are in the `STATIONS` list in `bones.py`: SomaFM channels plus a classic rock stream.
- **Weather** comes from Open-Meteo and **facts** come from Wikipedia. Both are free and need no key.
- **API key:** if you change it, update both `~/.bashrc` and `~/mrbones/.env`. Then restart the service.
- **USB speaker:** a USB speaker shows up as `UACDemoV1.0` in `aplay -l`. Plug it in only while the Pi is shut down; plugging it in while running caused a power dip that dropped SSH. Then set it as the default output with `wpctl set-default`.

## Troubleshooting

| Problem | What to check |
|---|---|
| He doesn't talk after boot | `sudo journalctl _SYSTEMD_USER_UNIT=mrbones.service -b --no-pager \| tail -30` |
| He doesn't answer the wake word | Wait for his startup line first (about 20 seconds). Then watch the live log while you say it. |
| API key error | `cut -c1-30 ~/mrbones/.env` should show `ANTHROPIC_API_KEY=sk-ant-…` |
| No sound | Turn the SoundCore off and on (it shuts itself off when idle), check the AUX cable, then test with `pw-play /usr/share/sounds/alsa/Front_Center.wav`. If it's still silent, reboot the Pi. |
| Sound goes to the wrong speaker | Run `wpctl status -n \| sed -n '/Sinks:/,/Sources:/p'`. The `*` should be on the `fe00b840.mailbox` line (the headphone jack). Fix it with `wpctl set-default <number>`. |
| SoundCore connects over Bluetooth instead of AUX | `bluetoothctl remove F4:2B:7D:59:49:F8`, then set the headphone jack as the default (row above). Bluetooth causes jaw sync problems. |
| He mishears words | Watch the "heard" lines (see Everyday commands). Add names he gets wrong to `NAME_HINT` in `ears.py`. |
| First word of a question is missing | Pause for a beat after "Yes?" before asking. |
| Log lines show up late | Run `systemctl --user edit mrbones`, add `[Service]` and `Environment=PYTHONUNBUFFERED=1`, save, then restart him. |
| Mic not found | Check the reSpeaker's USB cable. The service retries every 5 seconds. |
| Service won't start at boot | `loginctl show-user $USER --property=Linger` should say `Linger=yes` |
