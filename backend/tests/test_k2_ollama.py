import pytest

from groundtruth import k2
from groundtruth.checks import judge_score


@pytest.mark.ollama
def test_short_k2_09b_both_transports():
    model = k2.K2_VARIANTS["0.9b"].model
    models = k2.installed_models()
    if models is None or model not in models:
        pytest.skip("Ollama ou K2 0.9b indisponible")
    messages = [{"role": "user", "content": 'Réponds uniquement avec {"score": 4}.'}]
    for transport in ("ollama_chat", "openai_chat"):
        profile = k2.resolve_profile("target", model=model, transport=transport,
                                     think=False, options={"num_predict": 32})
        assert judge_score(k2.chat(profile, messages, json_format=True)) == 4
