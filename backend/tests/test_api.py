import json

import pytest
from fastapi.testclient import TestClient

from app.agent.tools import REGISTRY
from app.api.main import build_models, create_app
from app.config import PROJECT_ROOT, Settings

from .fakes import ScriptedModel, reply

KB_DIR = PROJECT_ROOT / "knowledge_base"
FAKE_KEY = "test-key-not-real"
BIRTH = {"local_datetime": "1967-03-08T17:40:00", "timezone": "Asia/Kolkata", "latitude": 26.3, "longitude": 73.0667}
PARTNER = {
    "local_datetime": "1970-01-01T06:00:00",
    "timezone": "Asia/Kolkata",
    "latitude": 28.6139,
    "longitude": 77.209,
}
ASK = [{"role": "user", "content": "What does the fifth house signify?"}]


def settings(**overrides):
    if not (KB_DIR / "manifest.json").exists():
        pytest.skip("knowledge_base not built")
    return Settings(_env_file=None, groq_api_key=FAKE_KEY, gemini_api_key=FAKE_KEY, knowledge_dir=KB_DIR, **overrides)


def client(models, **overrides):
    return TestClient(create_app(settings(**overrides), models))


def events(response):
    return [json.loads(line) for line in response.text.splitlines() if line]


def test_index_serves_the_chat_page():
    r = client({"groq": ScriptedModel(reply("hi"))}).get("/")
    assert r.status_code == 200 and "Jyotish Agent" in r.text


def test_health_lists_configured_providers_and_never_the_keys():
    r = client({"groq": ScriptedModel(reply("hi"))}).get("/api/health")
    body = r.json()
    assert list(body["providers"]) == ["groq"] and len(body["tools"]) == 11 and body["knowledge_items"] > 0
    assert FAKE_KEY not in r.text


def test_chat_streams_ndjson_events_ending_with_the_answer():
    model = ScriptedModel(reply(None, ("search_knowledge", {"query": "fifth house"})), reply("Children and learning."))
    c = client({"groq": model})
    r = c.post("/api/chat", json={"messages": ASK})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    evs = events(r)
    assert evs[-1]["type"] == "answer" and evs[-1]["text"] == "Children and learning."
    assert any(e["type"] == "tool" and e["name"] == "search_knowledge" for e in evs)
    assert c.get("/api/health").json()["usage_since_start"]["groq"]["answers"] == 1


def test_gemini_never_receives_birth_details_by_default():
    gemini = ScriptedModel(reply("should not run"))
    r = client({"groq": ScriptedModel(reply("x")), "gemini": gemini}).post(
        "/api/chat", json={"messages": ASK, "provider": "gemini", "birth": BIRTH}
    )
    assert r.status_code == 400 and gemini.calls == []


def test_gemini_is_offered_only_the_knowledge_tool_by_default():
    gemini = ScriptedModel(reply("General answer."))
    r = client({"groq": ScriptedModel(reply("x")), "gemini": gemini}).post(
        "/api/chat", json={"messages": ASK, "provider": "gemini"}
    )
    assert r.status_code == 200
    assert [t["function"]["name"] for t in gemini.calls[0][1]] == ["search_knowledge"]


def test_gemini_gets_birth_and_partner_details_and_every_tool_when_the_user_allows_it():
    gemini = ScriptedModel(reply("Your chart is in the tool results."))
    body = {"messages": ASK, "provider": "gemini", "birth": BIRTH, "partner": PARTNER, "user_role": "groom"}
    r = client({"gemini": gemini}, gemini_receives_personal_data=True).post("/api/chat", json=body)
    assert r.status_code == 200
    messages, tools = gemini.calls[0]
    assert len(tools) == len(REGISTRY)
    assert "A birth profile is selected" in messages[1]["content"]
    assert "the user is the groom" in messages[1]["content"]


def test_gemini_may_run_chart_tools_when_the_user_allows_it():
    gemini = ScriptedModel(reply(None, ("calculate_kundli", {})), reply("Done."))
    c = client({"gemini": gemini}, gemini_receives_personal_data=True)
    evs = events(c.post("/api/chat", json={"messages": ASK, "provider": "gemini", "birth": BIRTH}))
    tool = next(e for e in evs if e["type"] == "tool")
    assert tool["name"] == "calculate_kundli" and tool["ok"]


def test_health_reports_which_providers_may_see_personal_data():
    models = {"groq": ScriptedModel(reply("x")), "gemini": ScriptedModel(reply("x"))}
    default = client(models).get("/api/health").json()["providers"]
    allowed = client(models, gemini_receives_personal_data=True).get("/api/health").json()["providers"]
    assert (default["groq"]["personal_data"], default["gemini"]["personal_data"]) == (True, False)
    assert allowed["gemini"]["personal_data"] is True


def test_groq_answers_stay_within_its_per_minute_token_budget():
    def costly(text, *calls):
        r = reply(text, *calls)
        return type(r)(r.content, r.tool_calls, r.model, {"prompt_tokens": 2000, "total_tokens": 2100})

    groq = ScriptedModel(costly(None, ("search_knowledge", {"query": "fifth house"})), costly("Answer."))
    r = client({"groq": groq}, groq_tokens_per_answer=4000).post("/api/chat", json={"messages": ASK})
    assert events(r)[-1]["type"] == "answer" and groq.calls[1][1] == []


def test_unconfigured_provider_is_a_clear_400():
    r = client({"groq": ScriptedModel(reply("x"))}).post("/api/chat", json={"messages": ASK, "provider": "gemini"})
    assert r.status_code == 400 and "not configured" in r.json()["detail"]


@pytest.mark.parametrize(
    "birth",
    [
        {**BIRTH, "timezone": "Mars/Olympus"},
        {**BIRTH, "local_datetime": "2021-03-14T02:30:00", "timezone": "America/New_York"},  # DST gap
        {**BIRTH, "latitude": 123.0},
    ],
)
def test_invalid_birth_details_are_rejected_before_any_model_call(birth):
    model = ScriptedModel(reply("x"))
    r = client({"groq": model}).post("/api/chat", json={"messages": ASK, "birth": birth})
    assert r.status_code == 422 and model.calls == []


def test_last_message_must_come_from_the_user():
    msgs = [*ASK, {"role": "assistant", "content": "an answer"}]
    r = client({"groq": ScriptedModel(reply("x"))}).post("/api/chat", json={"messages": msgs})
    assert r.status_code == 422


def test_a_long_earlier_answer_is_clipped_not_rejected():
    """A full reading is far longer than one user message may be; the follow-up must still work."""
    long_answer = "Conclusion. " * 1500  # 18,000 characters
    model = ScriptedModel(reply("ok"))
    msgs = [*ASK, {"role": "assistant", "content": long_answer}, {"role": "user", "content": "and wealth?"}]
    r = client({"groq": model}).post("/api/chat", json={"messages": msgs})
    assert r.status_code == 200
    sent = [m for msgs_sent, _tools in model.calls for m in msgs_sent if m["role"] == "assistant"]
    assert sent and all(len(m["content"]) <= 3100 for m in sent)


def test_a_too_long_user_message_is_still_rejected():
    msgs = [{"role": "user", "content": "x" * 4001}]
    assert client({"groq": ScriptedModel(reply("x"))}).post("/api/chat", json={"messages": msgs}).status_code == 422


def test_rate_limit_protects_the_free_tier():
    c = client({"groq": ScriptedModel(reply("ok"))}, chat_requests_per_minute=1)
    assert c.post("/api/chat", json={"messages": ASK}).status_code == 200
    assert c.post("/api/chat", json={"messages": ASK}).status_code == 429


def test_unexpected_failure_ends_the_stream_with_a_visible_error():
    r = client({"groq": ScriptedModel(RuntimeError("bug"))}).post("/api/chat", json={"messages": ASK})
    evs = events(r)
    assert evs[-1] == {"type": "error", "kind": "internal", "message": "internal error; see the server log"}
    assert "bug" not in r.text


def quiet_client():
    """A client whose model is never asked anything: for routes that do not involve the agent."""
    return client({"groq": ScriptedModel(reply("x"))})


def test_timezone_of_a_pin_on_land():
    r = quiet_client().post("/api/timezone", json={"latitude": 26.3, "longitude": 73.0667})
    assert r.status_code == 200 and r.json() == {"timezone": "Asia/Kolkata"}


def test_timezone_of_open_water_is_null():
    r = quiet_client().post("/api/timezone", json={"latitude": 0, "longitude": -30})
    assert r.status_code == 200 and r.json() == {"timezone": None}


@pytest.mark.parametrize(
    "point", [{"latitude": 123, "longitude": 10}, {"latitude": 10, "longitude": 190}, {"latitude": 10}]
)
def test_timezone_rejects_impossible_or_incomplete_coordinates(point):
    assert quiet_client().post("/api/timezone", json=point).status_code == 422


def test_coordinates_are_not_accepted_in_the_url():
    # A birthplace is personal data: it travels in the request body, so it stays out of URLs and access logs.
    r = quiet_client().get("/api/timezone", params={"latitude": 26.3, "longitude": 73.0667})
    assert r.status_code == 405


MAP_ASSETS = [
    ("/static/map-picker.js", "javascript"),
    ("/static/map-picker.css", "text/css"),
    ("/static/vendor/leaflet/leaflet.js", "javascript"),
    ("/static/vendor/leaflet/leaflet.css", "text/css"),
    ("/static/vendor/leaflet/images/marker-icon.png", "image/png"),
]


@pytest.mark.parametrize(("path", "content_type"), MAP_ASSETS)
def test_map_assets_are_served_with_types_a_browser_will_use(path, content_type):
    r = quiet_client().get(path)
    assert r.status_code == 200 and content_type in r.headers["content-type"]


@pytest.mark.parametrize(
    "path", ["/static/%2e%2e/config.py", "/static/..%2fconfig.py", "/static/%2e%2e/%2e%2e/pyproject.toml"]
)
def test_static_route_cannot_read_outside_its_folder(path):
    r = quiet_client().get(path)
    assert r.status_code == 404 and "BaseSettings" not in r.text and "[project]" not in r.text


def test_index_offers_the_map_picker():
    page = quiet_client().get("/").text
    assert "/static/vendor/leaflet/leaflet.js" in page and "/static/map-picker.js" in page
    assert "Pick the spot on a map" in page


PAGE_MODULES = ["app.js", "chat.js", "evidence.js", "markdown.js", "profile-sheet.js", "profiles.js"]


def test_index_loads_the_page_as_a_module():
    page = quiet_client().get("/").text
    assert '<script type="module" src="/static/js/app.js">' in page and "/static/app.css" in page


@pytest.mark.parametrize("name", PAGE_MODULES)
def test_page_modules_are_served_as_javascript(name):
    r = quiet_client().get(f"/static/js/{name}")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]


@pytest.mark.parametrize("path", ["/", "/static/js/app.js", "/static/app.css"])
def test_page_and_assets_are_revalidated_so_an_edit_is_never_masked_by_the_cache(path):
    assert quiet_client().get(path).headers.get("cache-control") == "no-cache"


def quick_client():
    return client({"groq": ScriptedModel(reply("hi"))})


def test_local_time_check_reports_the_offset_in_force_on_that_date():
    r = quick_client().post(
        "/api/local-time", json={"local_datetime": "1967-03-08T17:40:00", "timezone": "Asia/Kolkata"}
    )
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "offsets": ["+05:30"]}


def test_local_time_check_flags_a_repeated_hour_and_a_gap():
    c = quick_client()
    repeated = c.post("/api/local-time", json={"local_datetime": "2021-11-07T01:30:00", "timezone": "America/New_York"})
    gap = c.post("/api/local-time", json={"local_datetime": "2021-03-14T02:30:00", "timezone": "America/New_York"})
    assert repeated.json() == {"status": "repeated", "offsets": ["-04:00", "-05:00"]}
    assert gap.json() == {"status": "gap", "offsets": []}


def test_local_time_check_rejects_an_unknown_zone_with_422():
    r = quick_client().post(
        "/api/local-time", json={"local_datetime": "2000-01-01T00:00:00", "timezone": "Nowhere/Zone"}
    )
    assert r.status_code == 422


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_a_clean_422_not_a_server_error(bad):
    body = f'{{"latitude": {bad}, "longitude": 0}}'
    r = quick_client().post("/api/timezone", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert "input" not in r.text  # the rejected value is not echoed back


def test_a_place_name_cut_inside_an_emoji_is_repaired_not_a_failure():
    # A map label truncated in the middle of a surrogate pair used to make every later chat request fail with 500.
    birth = {**BIRTH, "place_name": "Mumbai \ud83d"}
    body = json.dumps({"messages": ASK, "birth": birth})  # json.dumps escapes the lone surrogate as \ud83d
    r = quick_client().post("/api/chat", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 200


def test_invalid_text_that_cannot_be_echoed_is_still_a_clean_422():
    body = json.dumps({"local_datetime": "2000-01-01T00:00:00", "timezone": "Asia/\ud83d"})
    r = quick_client().post("/api/local-time", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_validation_errors_keep_the_location_and_message_the_page_shows():
    r = quick_client().post("/api/timezone", json={"latitude": 123, "longitude": 0})
    detail = r.json()["detail"]
    assert detail[0]["loc"] == ["body", "latitude"] and detail[0]["msg"]


def test_huggingface_is_kept_to_general_questions_unless_the_user_allows_personal_data():
    hf = ScriptedModel(reply("General answer."))
    c = client({"huggingface": hf}, hf_token=FAKE_KEY)
    assert c.post("/api/chat", json={"messages": ASK, "provider": "huggingface", "birth": BIRTH}).status_code == 400
    assert hf.calls == []
    assert c.post("/api/chat", json={"messages": ASK, "provider": "huggingface"}).status_code == 200
    assert [t["function"]["name"] for t in hf.calls[0][1]] == ["search_knowledge"]
    assert c.get("/api/health").json()["providers"]["huggingface"]["personal_data"] is False


def test_huggingface_gets_every_tool_when_the_user_allows_personal_data():
    hf = ScriptedModel(reply("Done."))
    body = {"messages": ASK, "provider": "huggingface", "birth": BIRTH}
    r = client({"huggingface": hf}, hf_token=FAKE_KEY, hf_receives_personal_data=True).post("/api/chat", json=body)
    assert r.status_code == 200 and len(hf.calls[0][1]) == len(REGISTRY)


def test_a_hugging_face_token_alone_is_enough_to_start():
    s = Settings(_env_file=None, hf_token=FAKE_KEY, knowledge_dir=KB_DIR)
    assert s.groq_api_key is None and s.hf_token is not None
    assert set(build_models(s)) == {"huggingface"}


def test_glm_is_kept_to_general_questions_unless_the_user_allows_personal_data():
    glm = ScriptedModel(reply("General answer."))
    c = client({"glm": glm}, glm_api_key=FAKE_KEY)
    r = c.post("/api/chat", json={"messages": ASK, "provider": "glm", "birth": BIRTH})
    assert r.status_code == 400 and "GLM_RECEIVES_PERSONAL_DATA" in r.text and glm.calls == []
    assert c.post("/api/chat", json={"messages": ASK, "provider": "glm"}).status_code == 200
    assert [t["function"]["name"] for t in glm.calls[0][1]] == ["search_knowledge"]
    assert set(build_models(Settings(_env_file=None, glm_api_key=FAKE_KEY, knowledge_dir=KB_DIR))) == {"glm"}
