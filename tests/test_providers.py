"""OpenAI and Anthropic vision models as OCR connectors."""

import json

import httpx
import pytest

from scuti_lens import AnthropicConnector, OpenAIConnector
from scuti_lens.errors import EngineFailed

PNG = b"\x89PNG\r\n\x1a\nrest"


def client(seen, reply):
    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=reply)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_openai_sends_the_image_and_reads_the_text():
    seen = []
    reply = {"choices": [{"finish_reason": "stop", "message": {"content": " hello\n"}}]}
    connector = OpenAIConnector("m1", "k", client=client(seen, reply))
    page = await connector.recognize(PNG)
    assert (page.text, page.confidence) == ("hello", None)
    assert str(seen[0].url) == "https://api.openai.com/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer k"
    url = json.loads(seen[0].content)["messages"][0]["content"][0]["image_url"]["url"]
    assert url.startswith("data:image/png;base64,")


async def test_anthropic_uses_its_own_headers_and_reply_shape():
    seen = []
    reply = {"stop_reason": "end_turn", "content": [{"type": "text", "text": "hello"}]}
    connector = AnthropicConnector("m1", "k", "http://proxy:1", client=client(seen, reply))
    assert (await connector.recognize(PNG)).text == "hello"
    assert str(seen[0].url) == "http://proxy:1/v1/messages"
    assert seen[0].headers["x-api-key"] == "k" and "authorization" not in seen[0].headers
    assert await connector.identity() == "http:http://proxy:1:m1"


@pytest.mark.parametrize("connector, reply", [
    (OpenAIConnector, {"choices": [{"finish_reason": "length", "message": {"content": "half"}}]}),
    (AnthropicConnector, {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "half"}]}),
])
async def test_cut_off_text_is_refused(connector, reply):
    with pytest.raises(EngineFailed):
        await connector("m1", "k", client=client([], reply)).recognize(PNG)
