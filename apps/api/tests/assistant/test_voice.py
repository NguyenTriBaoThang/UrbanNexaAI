import sys
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from app.core.config import settings
from app.services.assistant import voice
from app.services.m3.vn_nlu import extract_vietnamese_slots
from tests.assistant.conftest import events_of
from tests.helpers import bearer_for, make_user
from tests.trip.conftest import reply

URL = "/api/assistant/transcribe"
PCM = {"Content-Type": "application/octet-stream"}


@pytest.mark.parametrize("language", ["vi", "en"])
def test_local_audio_is_only_transcribed(client, monkeypatch, language):
    pcm = b"\x00\x01" * 4000

    monkeypatch.setattr(settings, "voice_mode", "accurate")
    monkeypatch.setattr(voice, "installed", lambda _: True)
    mode = "accurate" if language == "vi" else "whisper"

    def recognize(data, locale, selected):
        assert selected == mode
        assert data == pcm and locale == language
        return "Tôi trễ 30 phút" if locale == "vi" else "I am 30 minutes late"

    monkeypatch.setattr(voice, "transcribe", recognize)
    response = client.post(URL, params={"language": language}, content=pcm, headers=PCM)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-speech-model"] == voice.MODELS[mode]
    assert response.json() == {"text": recognize(pcm, language, mode)}


def test_switch_local_models_independently_of_chat(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "integration_secrets_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "voice_mode", "accurate")
    monkeypatch.setattr(voice, "installed", lambda _: True)
    monkeypatch.setattr(voice, "transcribe", lambda pcm, language, mode: mode)
    admin = "/api/admin/integrations"
    assert client.put(admin + "/voice", json={"values": {"mode": "fast"}}).status_code in (401, 403)
    auth = bearer_for(make_user(db_session, "admin"))
    before = {item["service"]: item for item in client.get(admin, headers=auth).json()}
    assert before["voice"]["active_provider"] == "accurate"
    assert before["voice"]["status"] == "active"
    assert client.put(admin + "/voice", headers=auth, json={"values": {"mode": "../other"}}).status_code == 422
    for mode in ("fast", "accurate"):
        saved = client.put(admin + "/voice", headers=auth, json={"values": {"mode": mode.upper()}})
        assert saved.status_code == 200
        after = {item["service"]: item for item in saved.json()}
        assert after["voice"]["active_provider"] == mode
        assert after["ai"] == before["ai"]
        for lang, expected in (("vi", mode), ("en", "whisper")):
            heard = client.post(URL, params={"language": lang}, content=bytes(6400), headers=PCM)
            assert heard.json() == {"text": expected}
    monkeypatch.setattr(voice, "installed", lambda mode: mode == "whisper")
    missing = {item["service"]: item for item in client.get(admin, headers=auth).json()}
    assert missing["voice"]["status"] == "inactive"
    assert client.put(admin + "/voice", headers=auth, json={"values": {"mode": "fast"}}).status_code == 422
    fallback = client.post(URL + "?language=vi", content=bytes(6400), headers=PCM)
    assert fallback.headers["x-speech-model"] == "whisper-base"


@pytest.mark.parametrize(("spoken", "expected"), [
    ("hai ngày, ba triệu cho hai người.", "2 ngày, 3 triệu cho 2 người."),
    ("ba triệu rưỡi", "3,5 triệu"),
    ("hai triệu năm trăm nghìn đồng", "2500000 đồng"),
    ("một trăm hai mươi lăm ngàn", "125 ngàn"),
    ("trễ ba mươi phút", "trễ 30 phút"),
    ("lớp gốm lúc mười giờ sáng", "lớp gốm lúc 10 giờ sáng"),
    ("tám giờ rưỡi", "8:30"),
    ("thứ hai ngày mai", "thứ hai ngày mai"),
    ("một phẩy hai triệu", "một phẩy hai triệu"),
    ("không đến quận ba", "không đến quận ba"),
    ("không xác nhận", "không xác nhận"),
])
def test_spoken_quantities(spoken, expected):
    assert voice.format_vi_quantities(spoken) == expected


def test_spoken_budget_keeps_group_and_per_person_distinct():
    group = extract_vietnamese_slots(voice.format_vi_quantities("ngân sách ba triệu cho hai người"))
    assert group.budget_vnd == 3_000_000 and group.group_size == 2
    assert not group.budget_per_person_value
    solo = extract_vietnamese_slots(voice.format_vi_quantities("một triệu rưỡi mỗi người"))
    assert solo.budget_per_person_value == 1_500_000


@pytest.mark.parametrize(("size", "locale", "headers", "status"), [
    (6400, "fr", PCM, 422), (6398, "vi", PCM, 422), (6401, "vi", PCM, 422),
    (6400, "vi", {"Content-Type": "audio/mp3"}, 415), (voice.MAX_AUDIO + 2, "en", PCM, 413),
])
def test_invalid_recordings_rejected(client, size, locale, headers, status):
    assert client.post(URL, params={"language": locale}, content=bytes(size), headers=headers).status_code == status


def test_voice_optional_and_busy(client, monkeypatch):
    def unavailable(*_):
        raise ImportError("private details")

    monkeypatch.setattr(voice, "transcribe", unavailable)
    response = client.post(URL + "?language=vi", content=bytes(6400), headers=PCM)
    assert response.status_code == 503
    assert "private details" not in response.text
    with voice._capacity:
        assert client.post(URL + "?language=en", content=bytes(6400), headers=PCM).status_code == 429


def test_speech_is_bounded_local_audio(client, monkeypatch):
    monkeypatch.setattr(voice, "speak_vi", lambda text, style: f"{style}/{text}".encode())
    url = "/api/assistant/speech"
    for value in ("", "  ", "[[abc]]", "a" * 421):
        assert client.post(url, json={"text": value}).status_code == 422
    response = client.post(url, json={"text": "Mình đi nhé"})
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == "gentle/Mình đi nhé".encode()
    assert client.post(url, json={"text": "Xin chào", "voice": "classic"}).content == "classic/Xin chào".encode()
    assert client.post(url, json={"text": "Xin chào", "voice": "../model"}).status_code == 422


def test_gentle_voice_uses_new_model_when_installed_and_preserves_original(tmp_path, monkeypatch):
    calls = []

    def speaker(model):
        def synthesize_wav(text, output, syn_config):
            calls.append((model, syn_config))
            output.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            output.writeframes(bytes(64))

        return SimpleNamespace(synthesize_wav=synthesize_wav)

    monkeypatch.setitem(sys.modules, "piper_tts", SimpleNamespace(SynthesisConfig=SimpleNamespace))
    monkeypatch.setattr(voice, "DIRECTORY", tmp_path)
    monkeypatch.setattr(voice, "_speaker", speaker)
    (tmp_path / voice.GENTLE_MODEL).touch()
    assert voice.speak_vi("Xin chào").startswith(b"RIFF")
    assert calls[-1][0] == voice.VI_MODEL
    (tmp_path / (voice.GENTLE_MODEL + ".json")).touch()
    voice.speak_vi("Xin chào")
    model, config = calls[-1]
    assert model == voice.GENTLE_MODEL
    assert config.length_scale > 1 and 0 < config.volume < 1 and config.sentence_silence > 0
    voice.speak_vi("Xin chào", "classic")
    assert calls[-1] == (voice.VI_MODEL, None)


def test_transcript_uses_the_same_cloud_chat_contract(client, pool, ai, monkeypatch):
    text = "Tìm quán cà phê ở quận 1"
    monkeypatch.setattr(voice, "transcribe", lambda *_: text)
    gemini = ai(reply(("tim_cho", {"vai": ["ca_phe"]})))
    heard = client.post(URL + "?language=vi", content=bytes(6400), headers=PCM)
    assert not gemini.calls
    events = events_of(client.post("/api/assistant/messages", json={"message": heard.json()["text"], "language": "vi"}))
    assert any(event["type"] == "places" and event["places"] for event in events)
    assert gemini.calls[0]["model"].startswith("gemini")
    assert all(isinstance(line["content"], str) for line in gemini.calls[0]["messages"])
