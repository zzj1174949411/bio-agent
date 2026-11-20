"""Batching must preserve the established E5 pooling and window semantics."""

from types import SimpleNamespace

import pytest

from bioagent.knowledge.embedding import LocalE5

torch = pytest.importorskip("torch")


class Tokenizer:
    pad_token_id = 1

    def encode(self, text, **kwargs):
        return [3 + ord(char) % 97 for char in text]

    def build_inputs_with_special_tokens(self, tokens):
        return [0, *tokens, 2]


class Model:
    def __init__(self):
        self.batches = []

    def __call__(self, input_ids, attention_mask):
        assert not torch.is_grad_enabled()
        self.batches.append(input_ids.shape[0])
        values = input_ids.float()
        # Padded positions deliberately have nonzero states. Each valid token
        # also sees its sequence's masked context, as attention would.
        context = (values * attention_mask).sum(1, keepdim=True) / attention_mask.sum(
            1, keepdim=True
        )
        hidden = torch.stack(
            (values + 1, values.square() / 100 + context, context.expand_as(values)), dim=-1
        )
        return SimpleNamespace(last_hidden_state=hidden)


def runtime():
    value = LocalE5.__new__(LocalE5)
    value.torch = torch
    value.tokenizer = Tokenizer()
    value.model = Model()
    return value


def serial_reference(value, texts, query):
    output = []
    prefix = value.tokenizer.encode("query: " if query else "passage: ")
    for text in texts:
        tokens = value.tokenizer.encode(text)
        vectors = []
        for start in range(0, max(1, len(tokens)), 480):
            ids = torch.tensor([
                value.tokenizer.build_inputs_with_special_tokens(prefix + tokens[start:start + 480])
            ])
            with torch.inference_mode():
                states = value.model(ids, torch.ones_like(ids)).last_hidden_state
                vectors.append(torch.nn.functional.normalize(states.mean(1)[0], dim=0))
        output.append(torch.nn.functional.normalize(torch.stack(vectors).mean(0), dim=0))
    return torch.stack(output)


@pytest.mark.parametrize("query", [False, True])
def test_short_texts_use_bounded_real_batches(query):
    value = runtime()
    texts = ["A method. " * (i + 1) for i in range(17)]
    actual = torch.tensor(value.encode(texts, query=query))
    assert value.model.batches == [8, 8, 1]
    expected = serial_reference(runtime(), texts, query)
    torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)


@pytest.mark.parametrize("query", [False, True])
def test_padding_empty_text_and_long_windows_preserve_order_and_pooling(query):
    texts = ["", "x" * 481, "different text " * 350, "短句。", "Z" * 480, "tail"]
    value = runtime()
    actual = torch.tensor(value.encode(texts, query=query))
    expected = serial_reference(runtime(), texts, query)
    torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)
    torch.testing.assert_close(actual.norm(dim=1), torch.ones(len(texts)))
    assert max(value.model.batches) <= 8
    windows = sum(max(1, (len(text) + 479) // 480) for text in texts)
    assert len(value.model.batches) == (windows + 7) // 8


def test_empty_input_never_calls_model():
    value = runtime()
    assert value.encode([]) == []
    assert value.model.batches == []


def test_query_and_passage_prefixes_remain_distinct():
    value = runtime()
    assert value.encode(["question"], query=True) != value.encode(["question"])
