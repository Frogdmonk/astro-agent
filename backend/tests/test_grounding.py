from app.knowledge.build.grounding import excerpt, ground, to_seconds
from app.knowledge.build.source import Segment, Transcript


def _transcript(*texts: str, language: str = "en") -> Transcript:
    return Transcript("vid", language, tuple(Segment(i * 10.0, 10.0, t) for i, t in enumerate(texts)))


def test_to_seconds_accepts_hms_and_ms():
    assert to_seconds("00:01:06") == 66
    assert to_seconds("01:06") == 66


def test_strong_agreement_when_words_appear_near_timestamp():
    t = _transcript("jupiter placed in the ninth house gives fortune", "unrelated words here")
    g = ground("Jupiter in ninth house gives fortune", t, "00:00:00")
    assert g.label == "strong"
    assert g.score == 1.0


def test_weak_when_text_absent_near_timestamp():
    t = _transcript(*["filler talk"] * 30, "saturn retrograde aspect")  # mention is ~5 min away
    g = ground("Saturn retrograde aspect", t, "00:00:00")
    assert g.label == "weak"


def test_devanagari_transcripts_are_unscored_not_failed():
    t = _transcript("हर्षा विपरीत राजयोगा इज़ फॉर्म्ड", language="hi")
    assert ground("Harsha Vipreet Rajyoga is formed", t, "00:00:00").label == "unscored_devanagari"


def test_missing_transcript_and_out_of_range_timestamp():
    assert ground("x", None, "00:00:01").label == "no_transcript"
    assert ground("words", _transcript("words"), "01:00:00").label == "timestamp_out_of_range"


def test_excerpt_is_verbatim_window():
    t = _transcript("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta")
    assert excerpt(t, "00:00:20", before=10, after=20) == "beta gamma delta epsilon"
