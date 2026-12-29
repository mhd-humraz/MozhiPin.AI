"""Produce three reproducible synthetic fixtures. No participant data."""

import ctypes as C
import wave
from pathlib import Path

import espeakng_loader as engine

out = Path(__file__).parent / "data" / "synthetic"
out.mkdir(exist_ok=True, parents=True)
lib = engine.load_library()
lib.espeak_Synth.argtypes = [
    C.c_char_p,
    C.c_size_t,
    C.c_uint,
    C.c_int,
    C.c_uint,
    C.c_uint,
    C.c_void_p,
    C.c_void_p,
]
rate = lib.espeak_Initialize(2, 0, engine.get_data_path().encode(), 0)
assert rate > 0
pcm = bytearray()


@C.CFUNCTYPE(C.c_int, C.POINTER(C.c_short), C.c_int, C.c_void_p)
def receive(samples, count, events):
    if count:
        pcm.extend(C.string_at(samples, count * 2))
    return 0


lib.espeak_SetSynthCallback(receive)
en = (
    "en",
    "The database assignment is due next Monday. Please submit your report before class.",
)
ml = ("ml", "അടുത്ത തിങ്കളാഴ്ച ക്ലാസ്സിൽ വരണം. നിങ്ങളുടെ പുസ്തകം കൊണ്ടുവരണം.")
for name, parts in {
    "en": [en],
    "ml": [ml],
    "mixed": [
        ("ml", "അടുത്ത തിങ്കളാഴ്ച"),
        ("en", "please submit the database assignment"),
        ("ml", "ക്ലാസ്സിൽ വരണം"),
    ],
}.items():
    pcm.clear()
    for voice, text in parts:
        assert lib.espeak_SetVoiceByName(voice.encode()) == 0
        data = text.encode()
        assert lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, 0, 0) == 0
    with wave.open(str(out / (name + ".wav")), "wb") as file:
        file.setparams((1, 2, rate, 0, "NONE", "NONE"))
        file.writeframes(pcm)
    print(name, len(pcm) / 2 / rate)
