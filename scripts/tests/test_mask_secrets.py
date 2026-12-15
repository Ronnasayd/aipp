"""Tests for scripts/mask-secrets."""

from pathlib import Path
import subprocess

SCRIPT = Path(__file__).parents[1] / "mask-secrets"


def _mask(text: str) -> str:
    return subprocess.run(
        [str(SCRIPT)], input=text, capture_output=True, text=True, check=True
    ).stdout


def test_masks_secrets_and_keeps_plain_text():
    aws = "AKIA" + "IOSFODNN7EXAMPLE"
    out = _mask(f'hello world\nAWS_KEY={aws}\npassword = "hunter2abcXYZ"\n')
    assert aws not in out
    assert "hunter2abcXYZ" not in out
    assert "hello world\n" in out
    assert out.count("[REDACTED]") == 2


def test_passthrough_without_secrets():
    text = "nada aqui\nlinha 2\n"
    assert _mask(text) == text


def test_masks_whole_token_when_detector_reports_only_prefix():
    token = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
    assert _mask(f"GITHUB_TOKEN={token}\n") == "GITHUB_TOKEN=[REDACTED]\n"


def test_masks_whole_pem_private_key_block():
    kind = "RSA " + "PRIVATE KEY"
    body = "MIIEpAIBAAKCAQEA1b2c3d4e5f6g7h8\nZmFrZWtleWJvZHlsaW5lMmZha2VrZXk=\n"
    pem = f"-----BEGIN {kind}-----\n{body}-----END {kind}-----"
    assert _mask(f"before\n{pem}\nafter\n") == "before\n[REDACTED]\nafter\n"


def test_masks_unquoted_high_entropy_base64_and_hex():
    b64 = "aGVsbG8gd29ybGQgdGhpcyBp" + "cyBhIHNlY3JldCBrZXk="
    hexkey = "9f86d081884c7d659a2feaa0" + "c55ad015a3bf4f1b2b0b822c"
    out = _mask(f"token: {b64}\nexport KEY={hexkey}\n")
    assert out == "token: [REDACTED]\nexport KEY=[REDACTED]\n"


def test_keeps_paths_urls_and_identifiers():
    text = (
        "/home/user/develop/personal/aipp/scripts/tests/test_mask_secrets.py\n"
        "https://github.com/someone/some-repository/issues\n"
        "mcp__plugin_context-mode_context-mode__ctx_execute\n"
        "$AI_PROJECT_ROOT_DIR/scripts/disable-mcps-default.py\n"
    )
    assert _mask(text) == text


def test_masks_short_random_keys():
    short_b64 = "kX9q" + "Lm2Vp7Rt"
    short_hex = "a3f9c2e1" + "7b4d6f80"
    out = _mask(f"key={short_b64} id {short_hex}\n")
    assert out == "key=[REDACTED] id [REDACTED]\n"


def test_keeps_camel_case_and_versioned_words():
    text = (
        "getAccessibleAtlassianResources Checkbox12 MuseScore3 deadbeefcafe\n"
        "date +%Y%m%d%H%M%S Ctrl+Shift+S Out-of-scope R8/ProGuard user@mail.com\n"
    )
    assert _mask(text) == text


def test_masks_symbol_passwords_and_lowercase_digit_keys():
    keys = [
        "93Bh*Kex04$S2" + "qbz?5LS9mrf",
        "Mf4cg%GCxFj@" + "SV1r!",
        "9m7d37jj36" + "fydmuzhhvmwo",
    ]
    out = _mask(" ".join(keys) + "\n")
    assert out == "[REDACTED] [REDACTED] [REDACTED]\n"
