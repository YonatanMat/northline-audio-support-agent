import io
import json
import unittest
from unittest.mock import patch

import chat


class ChatTests(unittest.TestCase):
    @patch("chat.urlopen")
    def test_request_and_reply(self, send):
        result = {"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "Hello!"}]}
        ]}
        send.return_value = io.BytesIO(json.dumps(result).encode())
        self.assertEqual(chat.ask_model("Hi", "test-key", "demo"), "Hello!")
        request = send.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["instructions"], chat.INSTRUCTIONS)
        self.assertEqual(payload["input"], "Hi")
        self.assertEqual(payload["model"], "demo")
        self.assertFalse(payload["store"])

    @patch("chat.urlopen")
    def test_incomplete_response(self, send):
        send.return_value = io.BytesIO(b'{"status":"incomplete"}')
        with self.assertRaisesRegex(ValueError, "incomplete"):
            chat.ask_model("Hi", "test-key", "demo")

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("builtins.print")
    @patch("builtins.input", side_effect=[" ", "Hi", "/quit"])
    @patch("chat.ask_model", return_value="Hello!")
    def test_terminal_session(self, ask, read, display):
        chat.main()
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[0], "Hi")
        display.assert_any_call("Support:", "Hello!")
