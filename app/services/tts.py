"""
Text-to-speech via edge-tts (free, no API key, uses Microsoft Edge's voices).

Voice selection is locale-specific per the product spec: every
(language, gender) pair maps to a real native-accent voice, never one
generic multilingual voice. Add more languages by adding entries here.
"""

import uuid
import edge_tts

VOICE_MAP = {
    # en-IN voices are Microsoft's India-locale English voices — natural
    # Indian accent/pronunciation, still free via edge-tts, no API key.
    ("english", "male"): "en-IN-PrabhatNeural",
    ("english", "female"): "en-IN-NeerjaNeural",
    ("hindi", "male"): "hi-IN-MadhurNeural",
    ("hindi", "female"): "hi-IN-SwaraNeural",
    # Hinglish uses Indian Hindi voices — they handle English words with a
    # natural Indian accent, which is the effect we want (see product spec).
    ("hinglish", "male"): "hi-IN-MadhurNeural",
    ("hinglish", "female"): "hi-IN-SwaraNeural",
    ("german", "male"): "de-DE-ConradNeural",
    ("german", "female"): "de-DE-KatjaNeural",
    ("russian", "male"): "ru-RU-DmitryNeural",
    ("russian", "female"): "ru-RU-SvetlanaNeural",
}


async def generate_audio(text: str, language: str, gender: str) -> str:
    """
    Generates an mp3 file for the given text/language/gender and returns
    its local file path. Caller is responsible for cleaning it up after send.
    """
    key = (language.lower(), gender.lower())
    voice = VOICE_MAP.get(key, "en-IN-NeerjaNeural")  # safe fallback

    # edge-tts has per-request text limits in practice; keep summaries
    # reasonably sized upstream (Quick/Detailed are fine, very long Deep
    # summaries may need splitting — not handled in this first pass).
    path = f"/tmp/summary_{uuid.uuid4().hex}.mp3"
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(path)
    return path
