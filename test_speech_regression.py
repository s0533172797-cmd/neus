"""Offline regression tests: synthetic speech-band signal, no network or real uploads."""
import math
import subprocess
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch

import speech


def mock_mp3():
    # Fake syllable signal with TTS-like leading/trailing padding; no real speech.
    rate = 24000
    samples = array("h", [0] * int(.43 * rate))
    samples.extend(int(7000 * math.sin(2 * math.pi * 660 * i / rate)) for i in range(int(.42 * rate)))
    samples.extend([0] * int(.43 * rate))
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1",
         "-i", "pipe:0", "-c:a", "libmp3lame", "-f", "mp3", "pipe:1"],
        input=samples.tobytes(), check=True, capture_output=True, timeout=10,
    ).stdout


def internal_silences(path):
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 8000)
        samples = array("h", w.readframes(w.getnframes()))
    # 10ms windows; exclude start/end padding, retain actual between-burst gaps.
    frames = [samples[i:i+80] for i in range(0, len(samples), 80)]
    active = [bool(f) and sum(x*x for x in f) >= len(f)*150**2 for f in frames]
    indices = [i for i, on in enumerate(active) if on]
    gaps = []
    if len(indices) > 1:
        for a, b in zip(indices, indices[1:]):
            if b-a > 2:
                gaps.append((b-a-1)/100)
    return gaps


class SpeechRegression(unittest.TestCase):
    def make(self, text):
        mp3 = mock_mp3()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "result.wav"
            with patch.object(speech, "_fetch_speech_mp3", return_value=mp3):
                self.assertTrue(speech.generate_structured_audio(text, str(out), tmp))
            return internal_silences(out)

    def test_mid_sentence_padding_removed(self):
        text = " ".join(["שלום עולם"] * 18)
        self.assertGreater(len(speech.split_text_by_punctuation(text)), 1)
        gaps = self.make(text)
        self.assertTrue(gaps, "synthetic burst boundaries must be observable")
        print("inter-fragment silences:", gaps)
        self.assertLess(max(gaps), .15)

    def test_paragraph_pause_preserved_but_padding_removed(self):
        gaps = self.make("שלום עולם.\nזה משפט נוסף.")
        print("paragraph joint silence:", gaps)
        self.assertGreater(max(gaps), .19)
        self.assertLess(max(gaps), .45)

    def test_soft_line_break_is_not_full_paragraph_pause(self):
        gaps = self.make("שלום עולם\nזה המשך המשפט.")
        self.assertLess(max(gaps), .15)

    def test_trim_keeps_internal_pause_and_weak_edges(self):
        rate = speech.PCM_RATE
        head = array("h", [0]*int(.4*rate))
        quiet_speech = array("h", [65]*int(.1*rate))
        natural_pause = array("h", [0]*int(.22*rate))
        samples = head + quiet_speech + natural_pause + quiet_speech + head
        trimmed = speech._trim_fragment_edges(samples)
        expected = quiet_speech + natural_pause + quiet_speech
        pad = round(speech.EDGE_KEEP_SECONDS * rate)
        self.assertEqual(trimmed[pad:-pad], expected)

    def test_corrupt_fragment_aborts_without_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"result.wav"
            with patch.object(speech,"_fetch_speech_mp3",return_value=b"not-an-mp3"):
                with self.assertRaises(RuntimeError):
                    speech.generate_structured_audio("שלום עולם",str(out),tmp)
            self.assertFalse(out.exists())
            self.assertFalse((Path(tmp)/"continuous_news.wav").exists())

    def test_missing_fragment_rejected_without_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"result.wav"
            with patch.object(speech,"_render_segments",return_value=iter([mock_mp3()])):
                with self.assertRaises(RuntimeError):
                    speech.generate_structured_audio(" ".join(["שלום עולם"]*18),str(out),tmp)
            self.assertFalse(out.exists())

    def test_segmentation_preserves_words_and_fits_gtts(self):
        text = " ".join(["שלום עולם"] * 24) + ". עוד משפט"
        chunks = speech.split_text_by_punctuation(text)
        self.assertEqual(" ".join(chunks), text)
        self.assertLessEqual(max(map(len, chunks)), 100)

if __name__ == "__main__":
    unittest.main()
