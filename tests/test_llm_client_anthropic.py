import unittest

from backend.llm_client import AnthropicClient


class _FakeTextBlock:
    def __init__(self, text: str) -> None:
        self.type = "text"
        self.text = text


class _FakeNonTextBlock:
    def __init__(self) -> None:
        self.type = "tool_use"
        self.text = ""


class _FakeMessage:
    def __init__(self, blocks) -> None:
        self.content = blocks


class _FakeMessagesApi:
    def __init__(self, blocks) -> None:
        self._blocks = blocks

    def create(self, **kwargs):
        return _FakeMessage(self._blocks)


class _FakeAnthropicClient:
    def __init__(self, blocks) -> None:
        self.messages = _FakeMessagesApi(blocks)


class AnthropicClientTests(unittest.TestCase):
    def test_joins_multiple_text_blocks(self) -> None:
        client = AnthropicClient.__new__(AnthropicClient)
        client._model = "test-model"
        client._client = _FakeAnthropicClient([_FakeTextBlock("Line1"), _FakeTextBlock("Line2")])

        result = client.chat("system", "user")
        self.assertEqual(result, "Line1\nLine2")

    def test_raises_when_no_text_blocks(self) -> None:
        client = AnthropicClient.__new__(AnthropicClient)
        client._model = "test-model"
        client._client = _FakeAnthropicClient([_FakeNonTextBlock()])

        with self.assertRaises(ValueError):
            client.chat("system", "user")


if __name__ == "__main__":
    unittest.main()
