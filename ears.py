"""Mr. Bones's ears: listen for the wake word, then hear a question.

Wake word:  small Vosk model (fast, always listening)
Questions:  Vosk listens to tell when you stop talking, then
            Whisper base.en turns what you said into text (more accurate).
"""
import collections
import json
import queue
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from vosk import Model, KaldiRecognizer, SetLogLevel

# ---- Ear settings ----
SAMPLE_RATE = 16000       # Vosk and Whisper both want 16,000 samples per second
MIC_NAME = "respeaker"    # part of the mic's name to look for (not case sensitive)
MIC_CHANNEL = 0           # reSpeaker channel 0 = the cleaned-up voice channel
WAKE_WORD = "mister bones"
WAIT_FOR_QUESTION = 8     # seconds to wait for someone to start talking after waking
MAX_QUESTION = 15         # seconds before we stop listening, even mid-sentence
PRE_ROLL_CHUNKS = 6       # keep 1.5 seconds before speech starts, so the first word isn't cut off

# ---- Whisper settings ----
USE_WHISPER = True        # set to False to go back to Vosk-only questions
WHISPER_MODEL = "base.en"
# Words you say a lot that Whisper might not guess on its own. Add to this anytime.
NAME_HINT = (
    "Mr. Bones, Pink Floyd, Led Zeppelin, Buffalo Bills, "
    "Lander, Wyoming, SomaFM, skeleton, graveyard, schedule, today."
)

MODEL_PATH = Path(__file__).parent / "models" / "vosk-model-small-en-us-0.15"

SetLogLevel(-1)           # hide Vosk's chatty log messages
print("Ears: loading Vosk model...")
model = Model(str(MODEL_PATH))

whisper = None
if USE_WHISPER:
    try:
        from faster_whisper import WhisperModel
        print(f"Ears: loading Whisper {WHISPER_MODEL} (takes a few seconds)...")
        whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", cpu_threads=4)
    except Exception as error:
        # Safety net: if Whisper won't load, keep working with Vosk only
        print(f"Ears: Whisper didn't load ({error}), using Vosk for questions")
        whisper = None

audio_queue = queue.Queue()


def _find_mic():
    """Find the reSpeaker by name. Returns (device number, channel count).
    Falls back to the default mic if the reSpeaker isn't plugged in."""
    for i, dev in enumerate(sd.query_devices()):
        if MIC_NAME in dev["name"].lower() and dev["max_input_channels"] > 0:
            print(f"Ears: using {dev['name']}")
            return i, dev["max_input_channels"]
    print("Ears: reSpeaker not found, using the default mic")
    return None, 1


MIC_DEVICE, MIC_CHANNELS = _find_mic()
if MIC_CHANNEL >= MIC_CHANNELS:   # default mic may only have 1 channel
    MIC_CHANNEL = 0


def _mic_callback(indata, frames, time_info, status):
    """sounddevice calls this every time a chunk of mic audio is ready.
    indata has one column per channel - keep only the clean voice channel."""
    audio_queue.put(indata[:, MIC_CHANNEL].tobytes())


stream = sd.InputStream(
    samplerate=SAMPLE_RATE,
    blocksize=4000,       # 4000 samples = a quarter second per chunk
    device=MIC_DEVICE,
    dtype="int16",
    channels=MIC_CHANNELS,
    callback=_mic_callback,
)


def _clear_old_audio():
    """Throw away any audio left over from before we started listening."""
    while not audio_queue.empty():
        audio_queue.get_nowait()


def _whisper_text(audio):
    """Turn recorded audio into text with Whisper. Returns '' if it fails."""
    try:
        # Whisper wants numbers between -1 and 1, not 16-bit integers
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768
        segments, _ = whisper.transcribe(
            samples,
            language="en",
            beam_size=1,
            temperature=0,            # no slow retries when it's unsure
            initial_prompt=NAME_HINT,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as error:
        print(f"Ears: Whisper had a problem ({error})")
        return ""


def wait_for_wake_word():
    """Block until someone says 'Hey Mr. Bones'."""
    # A grammar tells Vosk to ONLY listen for these phrases.
    # "[unk]" means "anything else," so random talk doesn't get forced into a match.
    grammar = json.dumps(["hey mister bones", "mister bones", "[unk]"])
    recognizer = KaldiRecognizer(model, SAMPLE_RATE, grammar)

    _clear_old_audio()
    stream.start()
    try:
        while True:
            data = audio_queue.get()
            if recognizer.AcceptWaveform(data):
                text = json.loads(recognizer.Result())["text"]
            else:
                text = json.loads(recognizer.PartialResult())["partial"]
            if WAKE_WORD in text:
                return
    finally:
        stream.stop()


def listen_for_question():
    """Listen for one sentence and return it as text ('' if nobody spoke)."""
    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    heard_something = False
    vosk_text = ""
    pre_roll = collections.deque(maxlen=PRE_ROLL_CHUNKS)  # audio just before speech starts
    question_audio = []                                   # audio of the question itself
    start = time.time()

    _clear_old_audio()
    stream.start()
    time.sleep(0.3)        # let the mic settle
    _clear_old_audio()     # toss anything it caught while starting up

    try:
        while True:
            try:
                data = audio_queue.get(timeout=1)
            except queue.Empty:
                continue

            # Save the audio so Whisper can hear it afterward
            if heard_something:
                question_audio.append(data)
            else:
                pre_roll.append(data)

            if recognizer.AcceptWaveform(data):
                # Vosk decided the person finished talking (they paused)
                text = json.loads(recognizer.Result())["text"]
                if text:
                    if not heard_something:
                        question_audio = list(pre_roll)
                    vosk_text = text
                    break
            elif json.loads(recognizer.PartialResult())["partial"]:
                if not heard_something:
                    heard_something = True
                    question_audio = list(pre_roll)   # includes this chunk

            elapsed = time.time() - start
            if not heard_something and elapsed > WAIT_FOR_QUESTION:
                return ""
            if elapsed > MAX_QUESTION:
                vosk_text = json.loads(recognizer.FinalResult())["text"]
                break
    finally:
        stream.stop()

    if whisper is None or not question_audio:
        return vosk_text

    whisper_start = time.time()
    text = _whisper_text(b"".join(question_audio))
    print(f"Ears: Vosk heard '{vosk_text}' | "
          f"Whisper heard '{text}' ({time.time() - whisper_start:.1f}s)")
    return text or vosk_text
