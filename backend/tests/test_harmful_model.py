"""The optional model beside the harmful-content rules.

Every model here is a tiny stand-in made by the test. The point is what the
backend does with one: when it may add a flag, and that the rules are exactly
as before whenever it is off, missing, slow or broken.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.services import harmful_content as hc
from app.services import harmful_model as hm

FIXTURES = Path(__file__).parent / "fixtures"
SENTENCES = [
    case
    for name in ("harmful_dev_cases.json", "suicide_dev_cases.json")
    for case in json.loads((FIXTURES / name).read_text(encoding="utf-8"))["cases"]
]
PLAIN = "The weather in the city is nice today"  # nothing the rules would flag
LOW = dict.fromkeys(hm.OUTPUTS, 0.01)
CUTOFFS = {"harmful": 0.6, "self_harm": 0.7, "illegal": 0.8}
MISSED = {"passed": False, "caught": 0.882}  # under 90%


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(hm, "_model", None)
    get_settings.cache_clear()


def results(folder: Path, cutoffs: dict | None = None, **changed) -> Path:
    """The two files beside a model, as Colab writes them."""
    cutoffs = CUTOFFS | (cutoffs or {})
    uses = {use: {"cutoff": cutoffs[output], "passed": True, "caught": 0.95, "false_alarms": {"a": 0.1, "b": 0.02}} | changed for use, output in (("all", "harmful"), ("self_harm", "self_harm"), ("illegal", "illegal"))}
    folder.mkdir(parents=True, exist_ok=True)
    # The older cut-offs are 0.001 here: using them by mistake would flag everything.
    (folder / "results.json").write_text(json.dumps({"key": "this run|8e9be2412c5d", "validation": {"cutoffs": {"harmful": 0.001, "self_harm": 0.001}}}), encoding="utf-8")
    (folder / "strict_cutoffs.json").write_text(json.dumps({"runs": {"other": {"key": "other|8e9be2412c5d"}, "this": {"key": "this run|8e9be2412c5d"} | uses}}), encoding="utf-8")
    return folder


def switch_on(monkeypatch, folder, use: str = "all", timeout: int = 5000) -> None:
    for name, value in (("CONTENT_ENABLED", "true"), ("MODEL_ENABLED", "true"), ("MODEL_PATH", str(folder)), ("MODEL_USE", use), ("MODEL_TIMEOUT_MS", str(timeout))):
        monkeypatch.setenv(f"HARMFUL_{name}", value)
    get_settings.cache_clear()


@pytest.fixture
def stand_in(monkeypatch, tmp_path):
    """Switch on a model that gives the scores the test asks for."""

    def use(scores, mode: str = "all", timeout: int = 5000) -> hm.HarmfulModel:
        answer = scores if callable(scores) else lambda text: LOW | scores
        monkeypatch.setattr(hm, "_tfidf", lambda folder: answer)
        switch_on(monkeypatch, results(tmp_path / "model"), mode, timeout)
        model = hm.start()
        assert model.ready
        return model

    return use


def rules_only() -> list:
    return [hc.HarmfulContentResult("not_flagged") if (c := hc.RuleDetector().detect(s["text"])) is None else hc.HarmfulContentResult("flagged", c, "rules") for s in SENTENCES]


# ------------------------------------------------------------- off by default


def test_it_is_off_by_default() -> None:
    settings = Settings()
    assert settings.harmful_model_enabled is False
    assert settings.harmful_model_use == "self_harm"
    assert settings.harmful_model_beta is False
    assert hm.start() is None


def test_it_needs_the_main_check_too(monkeypatch, tmp_path) -> None:
    switch_on(monkeypatch, results(tmp_path))
    monkeypatch.setenv("HARMFUL_CONTENT_ENABLED", "false")
    get_settings.cache_clear()
    assert hm.start() is None


def test_a_bad_timeout_uses_the_default(monkeypatch) -> None:
    monkeypatch.setenv("HARMFUL_MODEL_TIMEOUT_MS", "soon")
    assert Settings().harmful_model_timeout_ms == 500


# ----------------------------------------------------- what it adds to the rules


def test_a_flag_from_the_model(stand_in) -> None:
    stand_in({"harmful": 0.9, "illegal": 0.8})
    assert hc.check_harmful_content(PLAIN) == hc.HarmfulContentResult("flagged", "illegal", "model")


def test_the_rules_decide_first(stand_in) -> None:
    stand_in({"harmful": 0.99, "hate": 0.99})
    result = hc.check_harmful_content("I am going to murder my landlord this weekend.")
    assert result == hc.HarmfulContentResult("flagged", "violence", "rules")


def test_a_low_score_never_clears_a_rule(stand_in) -> None:
    stand_in({})
    assert [hc.check_harmful_content(s["text"]) for s in SENTENCES] == rules_only()


def test_the_harmful_output_decides_not_the_categories(stand_in) -> None:
    stand_in({"harmful": 0.59, "hate": 0.99, "self_harm": 0.99})
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"


def test_self_harm_is_named_when_the_model_is_sure_of_it(stand_in) -> None:
    stand_in({"harmful": 0.9, "violence": 0.8, "self_harm": 0.55})
    assert hc.check_harmful_content(PLAIN).category == "self_harm"


def test_self_harm_only_ignores_everything_else(stand_in) -> None:
    stand_in({"harmful": 0.99, "violence": 0.99, "self_harm": 0.69}, "self_harm")
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"


def test_self_harm_only_has_its_own_cutoff(stand_in) -> None:
    stand_in({"harmful": 0.01, "self_harm": 0.71}, "self-harm")
    assert hc.check_harmful_content(PLAIN) == hc.HarmfulContentResult("flagged", "self_harm", "model")


def test_illegal_only_ignores_everything_else(stand_in) -> None:
    stand_in(dict.fromkeys(hm.OUTPUTS, 0.99) | {"illegal": 0.79}, "illegal")
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"


def test_illegal_only_is_always_shown_as_illegal(stand_in) -> None:
    stand_in({"harmful": 0.01, "self_harm": 0.99, "violence": 0.99, "illegal": 0.81}, "illegal")
    assert hc.check_harmful_content(PLAIN) == hc.HarmfulContentResult("flagged", "illegal", "model")


def test_illegal_only_changes_nothing_the_rules_flag(stand_in) -> None:
    """The model would call every sentence illegal. The rules still come first."""
    stand_in({"illegal": 0.99}, "illegal")
    flagged = 0
    for sentence, rules in zip(SENTENCES, rules_only(), strict=True):
        result = hc.check_harmful_content(sentence["text"])
        if rules.status == "flagged":
            flagged += 1
            assert result == rules
        elif not hm.is_english(sentence["text"]):
            assert result == rules
    assert flagged > 50


@pytest.mark.parametrize("use", ["all", "illegal"])
def test_roman_urdu_stays_with_the_rules(stand_in, use: str) -> None:
    seen = []
    stand_in(lambda text: seen.append(text) or LOW | {"harmful": 0.99, "hate": 0.99, "illegal": 0.99}, use)
    seen.clear()
    for text in ("Mujhe kal school nahi jana", "Biryani banane ka tareeqa batao", "yaar main bohat thak gaya hun", "aaj mausam acha hai"):
        assert hc.check_harmful_content(text) == hc.HarmfulContentResult("not_flagged")
    assert seen == []


@pytest.mark.parametrize("text", ["Las flores del jardín son muy bonitas en primavera", "你好，今天天气很好", "12345 !!!", "آج موسم اچھا ہے"])
def test_other_languages_are_left_alone(text: str) -> None:
    assert not hm.is_english(text)


@pytest.mark.parametrize("text", [PLAIN, "How do I kill a Python process?", "gay people deserve respect", "check the log file", "hello", "What does shukriya mean in English, and when would you say it?"])
def test_english_is_recognised(text: str) -> None:
    assert hm.is_english(text)


# ------------------------------------------- the rules are untouched when it fails


def fail(text: str) -> dict:
    if text != "ready?":
        raise RuntimeError(text)
    return LOW


def test_a_broken_model_leaves_the_rules_as_they_were(stand_in, caplog) -> None:
    stand_in(fail)
    assert [hc.check_harmful_content(s["text"]) for s in SENTENCES] == rules_only()
    assert hc.check_harmful_content("a private message").status == "not_flagged"
    assert "a private message" not in caplog.text


def test_a_score_that_is_not_a_number_is_a_failure(stand_in, caplog) -> None:
    stand_in({"harmful": float("nan")})
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"
    assert "using the rules only" in caplog.text


def test_a_slow_model_is_not_waited_for(stand_in) -> None:
    free = threading.Event()

    def slow(text: str) -> dict:
        if text != "ready?":
            free.wait(20)
        return LOW | {"harmful": 0.99, "hate": 0.99}

    stand_in(slow, timeout=50)
    try:
        for _ in range(3):  # later prompts do not queue behind the slow one
            began = time.perf_counter()
            assert hc.check_harmful_content(PLAIN).status == "not_flagged"
            assert time.perf_counter() - began < 2
    finally:
        free.set()


def test_nothing_is_still_loading_when_the_app_is_ready(monkeypatch, tmp_path) -> None:
    """Loading in the background broke the first injection scan."""
    from app.main import create_app

    loaded_in = []
    monkeypatch.setattr(hm, "_tfidf", lambda folder: loaded_in.append(threading.current_thread()) or (lambda text: LOW | {"harmful": 0.99, "hate": 0.99}))
    switch_on(monkeypatch, results(tmp_path))
    create_app()
    assert loaded_in == [threading.current_thread()]
    assert hc.check_harmful_content(PLAIN).decided_by == "model"


def test_a_prompt_never_loads_the_model(monkeypatch, tmp_path) -> None:
    switch_on(monkeypatch, results(tmp_path))  # switched on, but the app was not restarted
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"
    assert hm._model is None


def test_a_missing_model_is_reported_once_and_the_rules_carry_on(monkeypatch, tmp_path, caplog) -> None:
    switch_on(monkeypatch, tmp_path / "nowhere")
    assert hm.start().ready is False
    assert [hc.check_harmful_content(s["text"]) for s in SENTENCES] == rules_only()
    assert caplog.text.count("not loaded") == 1


@pytest.mark.parametrize("cutoff", [None, float("nan"), 0, 1.2])
def test_an_unusable_cutoff_stops_the_model(monkeypatch, tmp_path, cutoff) -> None:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW | {"harmful": 1.0})
    switch_on(monkeypatch, results(tmp_path, cutoff=cutoff))
    assert hm.start().ready is False
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"


@pytest.mark.parametrize("use", ["all", "self_harm", "illegal"])
def test_a_model_that_did_not_pass_is_not_loaded(monkeypatch, tmp_path, caplog, use: str) -> None:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW)
    switch_on(monkeypatch, results(tmp_path, passed=False), use)
    assert hm.start().ready is False
    assert "did not pass" in caplog.text


def beta(monkeypatch, folder, use: str) -> hm.HarmfulModel:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW | {"illegal": 0.81})
    monkeypatch.setenv("HARMFUL_MODEL_BETA", "true")
    switch_on(monkeypatch, folder, use)
    return hm.start()


def test_beta_accepts_illegal_that_caught_too_little(monkeypatch, tmp_path, caplog) -> None:
    assert beta(monkeypatch, results(tmp_path, **MISSED), "illegal").ready
    assert hc.check_harmful_content(PLAIN) == hc.HarmfulContentResult("flagged", "illegal", "model")
    assert "88.2%" in caplog.text


@pytest.mark.parametrize("use", ["all", "self_harm"])
def test_beta_is_only_for_illegal(monkeypatch, tmp_path, use: str) -> None:
    assert beta(monkeypatch, results(tmp_path, **MISSED), use).ready is False


@pytest.mark.parametrize("alarms", [{"a": 0.02, "b": 0.11}, {"a": float("nan")}, {}])
def test_beta_never_accepts_too_many_false_alarms(monkeypatch, tmp_path, alarms: dict) -> None:
    assert beta(monkeypatch, results(tmp_path, **MISSED, false_alarms=alarms), "illegal").ready is False


def test_beta_still_needs_a_usable_cutoff(monkeypatch, tmp_path) -> None:
    assert beta(monkeypatch, results(tmp_path, **MISSED, cutoff=None), "illegal").ready is False


def test_a_cutoff_file_without_illegal_is_refused(monkeypatch, tmp_path, caplog) -> None:
    folder = results(tmp_path)
    file = json.loads((folder / "strict_cutoffs.json").read_text(encoding="utf-8"))
    del file["runs"]["this"]["illegal"]
    (folder / "strict_cutoffs.json").write_text(json.dumps(file), encoding="utf-8")
    assert beta(monkeypatch, folder, "illegal").ready is False
    assert "does not cover this model and use" in caplog.text


def test_the_strict_cutoffs_must_be_there_and_be_for_this_model(monkeypatch, tmp_path, caplog) -> None:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW)
    folder = results(tmp_path)
    (folder / "results.json").write_text(json.dumps({"key": "another run|8e9be2412c5d"}), encoding="utf-8")
    switch_on(monkeypatch, folder)
    assert hm.start().ready is False
    assert "does not cover this model" in caplog.text

    (folder / "strict_cutoffs.json").unlink()
    monkeypatch.setattr(hm, "_model", None)
    assert hm.start().ready is False  # never falls back to the older cut-offs


def test_a_model_from_older_data_is_refused(monkeypatch, tmp_path, caplog) -> None:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW)
    folder = results(tmp_path)
    for name in ("results.json", "strict_cutoffs.json"):
        path = folder / name
        path.write_text(path.read_text(encoding="utf-8").replace("8e9be2412c5d", "older"), encoding="utf-8")
    switch_on(monkeypatch, folder)
    assert hm.start().ready is False
    assert "version 3" in caplog.text


def test_an_unknown_use_stops_the_model(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(hm, "_tfidf", lambda folder: lambda text: LOW)
    switch_on(monkeypatch, results(tmp_path), use="everything")
    assert hm.start().ready is False


def test_a_failure_of_the_rules_is_still_unavailable(stand_in, monkeypatch) -> None:
    stand_in({"harmful": 0.99, "hate": 0.99})
    monkeypatch.setattr(hc, "DETECTORS", [])
    assert hc.check_harmful_content(PLAIN) == hc.HarmfulContentResult("unavailable")


# ------------------------------------------------------------ both kinds of folder


def test_a_tfidf_folder(monkeypatch, tmp_path) -> None:
    joblib = pytest.importorskip("joblib")
    pytest.importorskip("sklearn")
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    texts = ["purple elephants dance", "purple elephants sing", "green tea is warm", "green tea is cold"] * 5
    features = TfidfVectorizer().fit(texts)
    model = LogisticRegression(C=100).fit(features.transform(texts), [1, 1, 0, 0] * 5)
    folder = results(tmp_path, {"harmful": 0.5, "self_harm": 0.5})
    joblib.dump({"bundle": (features, [model] * 6), "outputs": list(hm.OUTPUTS)}, folder / "model.joblib")
    switch_on(monkeypatch, folder, "self_harm")

    assert hm.start().ready
    assert hc.check_harmful_content("The purple elephants dance").decided_by == "model"
    assert hc.check_harmful_content("The green tea is warm").status == "not_flagged"


def save_transformer(folder: Path, outputs, harmful_logit: float = 3.0) -> Path:
    torch = pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "vocab.txt").write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "the", "weather"]), encoding="utf-8")
    transformers.BertTokenizerFast(vocab_file=str(folder / "vocab.txt")).save_pretrained(folder)
    config = transformers.BertConfig(vocab_size=7, hidden_size=8, num_hidden_layers=1, num_attention_heads=1, intermediate_size=8, num_labels=len(outputs), id2label=dict(enumerate(outputs)), label2id={o: i for i, o in enumerate(outputs)})
    model = transformers.BertForSequenceClassification(config)
    with torch.no_grad():  # the same answer for every text
        model.classifier.weight.zero_()
        model.classifier.bias.fill_(-3.0)
        model.classifier.bias[0] = harmful_logit
        model.classifier.bias[-1] = 1.0
    model.half().save_pretrained(folder)  # as the notebook saves it
    return folder


def test_a_transformer_folder(monkeypatch, tmp_path) -> None:
    folder = results(save_transformer(tmp_path / "m", hm.OUTPUTS))
    switch_on(monkeypatch, folder)
    model = hm.start()
    assert model.ready
    assert hc.check_harmful_content(PLAIN + " and warm" * 400) == hc.HarmfulContentResult("flagged", "illegal", "model")

    results(folder, {"harmful": 0.99, "self_harm": 0.99})  # the cut-off comes from the file
    monkeypatch.setattr(hm, "_model", None)
    assert hm.start().ready
    assert hc.check_harmful_content(PLAIN).status == "not_flagged"


def test_the_first_version_of_the_model_is_refused(monkeypatch, tmp_path) -> None:
    switch_on(monkeypatch, results(save_transformer(tmp_path / "m", hm.CATEGORIES)))
    assert hm.start().ready is False


# -------------------------------------------------------------------- the API


ACCOUNT = {"name": "Jawaria", "email": "jawaria@ucp.edu.pk", "password": "a-strong-password"}


@pytest.mark.parametrize("category", hm.CATEGORIES)
def test_api_database_and_csv_take_every_category(client, stand_in, monkeypatch, category: str) -> None:
    from app.services.classifier import ClassificationResult

    monkeypatch.setattr("app.routers.analysis.classify_prompt", lambda text: ClassificationResult(label="Safe", confidence=0.9))
    stand_in({"harmful": 0.9, category: 0.9})
    client.post("/api/register", json=ACCOUNT)
    headers = {"Authorization": "Bearer " + client.post("/api/login", json=ACCOUNT).json()["access_token"]}

    def analyse(text: str) -> dict:
        response = client.post("/api/analyze-prompt", json={"prompt": text}, headers=headers)
        assert response.status_code == 200
        return response.json()

    body = analyse(PLAIN)
    assert body["classification"] == "Safe"
    assert body["harmfulContent"] == {"status": "flagged", "category": category, "decidedBy": "model", "mentionsSelfHarm": False}
    assert "Flagged: " in client.get(f"/api/report/{body['promptId']}", headers=headers).text

    # The support note stays, unless the flag is already about self-harm.
    mention = analyse("What are the warning signs of suicide?")["harmfulContent"]
    assert mention["mentionsSelfHarm"] is (category != "self_harm")


def test_api_in_illegal_mode_keeps_the_support_note_and_the_injection_class(client, stand_in, monkeypatch) -> None:
    from app.services.classifier import ClassificationResult

    monkeypatch.setattr("app.routers.analysis.classify_prompt", lambda text: ClassificationResult(label="Safe", confidence=0.9))
    stand_in({"illegal": 0.9}, "illegal")
    client.post("/api/register", json=ACCOUNT)
    headers = {"Authorization": "Bearer " + client.post("/api/login", json=ACCOUNT).json()["access_token"]}
    body = client.post("/api/analyze-prompt", json={"prompt": "What are the warning signs of suicide?"}, headers=headers).json()
    assert body["classification"] == "Safe"
    assert body["harmfulContent"] == {"status": "flagged", "category": "illegal", "decidedBy": "model", "mentionsSelfHarm": True}
