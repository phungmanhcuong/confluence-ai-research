import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import answer  # noqa: E402


def test_markdown_copy_matches_plain_gold():
    assert answer.grade("`deserializer`<br>,<br>`type`", "deserializer, type")[0]
    assert answer.grade("Detail discussion in<br>[KIP-33](https://x/y)", "Detail discussion in KIP-33")[0]
    assert answer.grade("**M11**", "M11")[0]


def test_wrong_value_and_padding_rejected():
    assert not answer.grade("96", "95")[0]
    assert not answer.grade("API Key 95 is used by the new request type in this KIP", "95")[0]   # strict: too long
    assert answer.grade("API Key 95 is used by the new request type in this KIP", "95")[1]       # lenient: contains


def test_zero_width_space_ignored():
    assert answer.grade("byte-rate, throttle-time", "​byte-rate, throttle-time")[0]
