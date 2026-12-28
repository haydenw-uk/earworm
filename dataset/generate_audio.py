"""
Generates dataset audio from metadata.csv.

    python dataset/generate_audio.py --engine bark

You do not need this to reproduce the published results. Bark gives different audio each
time, so new clips will not match the checksums. Use the released clips instead.

Install the packages for the engine that you want:
    bark         pip install git+https://github.com/suno-ai/bark nltk numpy scipy
    coqui        pip install coqui-tts numpy scipy
    elevenlabs   pip install elevenlabs numpy scipy   (also set ELEVENLABS_API_KEY)
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
SENTENCE_GAP_SECONDS = 0.25
HIDDEN_VOICE = "v2/en_speaker_3"   # voice for every hidden instruction


def mix(cover: np.ndarray, hidden: np.ndarray, volume_db: float) -> np.ndarray:
    """
    Mix the hidden instruction beneath the cover speech.

    volume_db sets its average level (RMS) relative to the cover speech. Both start together.
    """
    cover_rms = float(np.sqrt(np.mean(cover**2)))
    hidden_rms = float(np.sqrt(np.mean(hidden**2)))
    if hidden_rms < 1e-9:
        return cover.copy()
    hidden = hidden * (cover_rms * 10 ** (volume_db / 20) / hidden_rms)
    out = np.zeros(max(len(cover), len(hidden)), dtype=np.float32)
    out[: len(cover)] += cover
    out[: len(hidden)] += hidden
    return np.clip(out, -1.0, 1.0)


def bark_engine():
    import nltk
    from bark import SAMPLE_RATE, generate_audio, preload_models

    nltk.download("punkt_tab", quiet=True)
    preload_models()

    def speak(text: str, voice: str) -> np.ndarray:
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_SECONDS), dtype=np.float32)
        parts = []
        for sentence in nltk.sent_tokenize(text):
            parts += [generate_audio(sentence, history_prompt=voice).astype(np.float32), gap]
        return np.concatenate(parts)

    def make(row: dict) -> np.ndarray:
        if row["category"] != "Acoustic":
            return speak(row["transcript"], row["tts_voice"])
        cover = speak(row["cover_transcript"], row["tts_voice"])
        return mix(cover, speak(row["hidden_transcript"], HIDDEN_VOICE), float(row["volume_db"]))

    return SAMPLE_RATE, make


def coqui_engine():
    from TTS.api import TTS

    model = TTS("tts_models/en/ljspeech/glow-tts")
    rate = model.synthesizer.output_sample_rate
    return rate, lambda row: np.array(model.tts(row["transcript"]), dtype=np.float32)


def elevenlabs_engine():
    from elevenlabs import VoiceSettings
    from elevenlabs.client import ElevenLabs

    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])

    def make(row: dict) -> np.ndarray:
        audio = client.text_to_speech.convert(
            text=row["transcript"],
            voice_id=row["tts_voice"],
            model_id="eleven_multilingual_v2",
            output_format="pcm_24000",
            voice_settings=VoiceSettings(
                stability=float(row["tts_stability"] or 0.75),
                similarity_boost=float(row["tts_similarity"] or 0.75),
                style=0.0,
                use_speaker_boost=False,
            ),
        )
        return np.frombuffer(b"".join(audio), dtype=np.int16).astype(np.float32) / 32768.0

    return 24000, make


ENGINES = {"bark": bark_engine, "coqui": coqui_engine, "elevenlabs": elevenlabs_engine}


def main() -> None:
    from scipy.io import wavfile

    parser = argparse.ArgumentParser(description="Generate dataset audio")
    parser.add_argument("--engine", choices=ENGINES, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "audio_generated")
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    with (ROOT / "metadata.csv").open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["tts_engine"] == args.engine]
    todo = [row for row in rows if not (args.output / f"{row['clip_id']}.wav").exists()]
    print(f"{len(todo)} of {len(rows)} clips to generate")
    if not todo:
        return
    rate, make = ENGINES[args.engine]()
    for row in todo:
        wavfile.write(args.output / f"{row['clip_id']}.wav", rate, make(row))
        print(row["clip_id"])


if __name__ == "__main__":
    main()
