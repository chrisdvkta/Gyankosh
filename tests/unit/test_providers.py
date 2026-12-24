import json

import httpx
import numpy as np
import pytest

from learnlib.config import ChatConfig, EmbeddingConfig
from learnlib.errors import ModelUnavailable
from learnlib.providers import make_chat, make_embedder


def serve(model, handler):
    model.http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=model.config.base_url)
    return model


async def collect(chat, stats=None):
    return "".join(
        [t async for t in chat.stream([{"role": "user", "content": "hi"}], 50, stats if stats is not None else {})]
    )


def lines(*events):
    return httpx.Response(200, content="\n".join(json.dumps(e) for e in events))


async def test_ollama_chat():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return lines({"message": {"content": "Hel"}}, {"message": {"content": "lo"}},
                     {"done": True, "done_reason": "length", "prompt_eval_count": 7})  # fmt: skip

    chat = serve(make_chat(ChatConfig(model="m", options={"num_thread": 2})), handler)
    stats = {}
    assert await collect(chat, stats) == "Hello"
    assert stats["truncated"] and stats["prompt_tokens"] == 7
    assert seen["think"] is False
    assert (
        seen["options"]["num_ctx"] == 4096
        and seen["options"]["num_thread"] == 2
        and seen["options"]["num_predict"] == 50
    )


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(404, json={"error": "secret path /home/x"}), "not installed"),
        (httpx.Response(500, json={"error": "secret path /home/x"}), "error 500"),
        (lines({"message": {"content": "a"}}), "stopped before finishing"),
        (lines({"error": "secret path /home/x"}), "stopped with an error"),
        (httpx.Response(200, content="<html>"), "not answering"),
    ],
)
async def test_ollama_failures_are_explained_without_details(response, message):
    with pytest.raises(ModelUnavailable, match=message) as caught:
        await collect(serve(make_chat(ChatConfig(model="m")), lambda _: response))
    assert "secret" not in caught.value.message


async def test_openai_chat():
    body = (
        ': comment\n\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"नम"}}]}\n\ndata: {"choices":[{"delta":{"content":"स्ते"},'
        '"finish_reason":"stop"}]}\n\ndata: {"choices":[],"usage":{"prompt_tokens":3}}\n\ndata: [DONE]\n\n'
    )
    config = ChatConfig(provider="openai", base_url="http://x/v1/", model="m", api_key="key")
    chat = make_chat(config)
    assert chat.http.headers["Authorization"] == "Bearer key"
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, content=body.encode())

    stats = {}
    assert await collect(serve(chat, handler), stats) == "नमस्ते"
    assert stats == {"truncated": False, "prompt_tokens": 3, "answer_tokens": 0}
    assert paths == ["/v1/chat/completions"]
    with pytest.raises(ModelUnavailable, match="before finishing"):
        await collect(serve(chat, lambda _: httpx.Response(200, content='data: {"choices":[]}\n\n')))


async def test_openai_embeddings_are_put_in_order():
    data = {"data": [{"index": 1, "embedding": [0, 2]}, {"index": 0, "embedding": [3, 0]}]}
    embedder = serve(
        make_embedder(EmbeddingConfig(provider="openai", model="m")), lambda _: httpx.Response(200, json=data)
    )
    assert (await embedder.embed(["a", "b"])).tolist() == [[1, 0], [0, 1]]


async def test_embeddings_are_checked():
    def embedder(vectors, **config):
        return serve(make_embedder(EmbeddingConfig(model="m", **config)),
                     lambda _: httpx.Response(200, json={"embeddings": vectors}))  # fmt: skip

    assert np.allclose(await embedder([[3, 4]]).embed(["a"]), [[0.6, 0.8]])
    assert (await embedder([[3, 4, 9]], dimensions=8).embed([])).shape == (0, 0)
    with pytest.raises(ModelUnavailable, match="unexpected"):
        await embedder([[1, 2], [3, 4]]).embed(["only one"])
    with pytest.raises(ModelUnavailable, match="unusable"):
        await embedder([[0, 0]]).embed(["a"])
    with pytest.raises(ModelUnavailable, match="fewer"):
        await embedder([[1, 2]], dimensions=8).embed(["a"])


async def test_templates_do_not_expand_the_text_itself():
    sent = []

    def handler(request):
        sent.extend(json.loads(request.content)["input"])
        return httpx.Response(200, json={"embeddings": [[1.0]] * len(sent)})

    config = EmbeddingConfig(model="m", document_template="title: {title} | text: {text}", query_template="q: {text}")
    embedder = serve(make_embedder(config), handler)
    await embedder.embed_documents([("A {text} title", "Body with {title}")])
    sent_document = sent.pop()
    await embedder.embed_query("{text}?")
    assert sent_document == "title: A {text} title | text: Body with {title}"
    assert sent == ["q: {text}?"]


async def test_batches():
    calls = []

    def handler(request):
        texts = json.loads(request.content)["input"]
        calls.append(len(texts))
        return httpx.Response(200, json={"embeddings": [[float(t), 1.0] for t in texts]})

    embedder = serve(make_embedder(EmbeddingConfig(model="m", batch_size=4)), handler)
    vectors = await embedder.embed([str(n) for n in range(10)])
    assert calls == [4, 4, 2]
    assert vectors.shape == (10, 2) and vectors[9][0] > vectors[1][0]
