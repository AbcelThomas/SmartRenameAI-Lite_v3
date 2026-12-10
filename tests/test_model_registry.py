# pyright: reportOptionalMemberAccess=false, reportArgumentType=false
import json
import unittest
from unittest import mock

from engines import ollama_client
from intelligence.model_registry import (
    DEFAULT_VISION_TAG, MODELS, describe_models, find_model, missing_models, settings_for, supports_vision,
)


def no_probe(tag):  # Ollama unreachable: fall back to the catalogue flags
    return None


class CatalogueTests(unittest.TestCase):
    def test_exactly_the_five_requested_models(self):
        self.assertEqual(
            [m.key for m in MODELS],
            ["qwen25-coder", "qwen35-4b", "gemma4-e4b", "phi4-mini", "qwen25vl-7b"])

    def test_lookup_by_key_tag_label_and_custom(self):
        self.assertEqual(find_model("gemma4-e4b").tag, "gemma4:e4b")
        self.assertEqual(find_model("PHI4-MINI").key, "phi4-mini")
        self.assertEqual(find_model("Qwen2.5-VL 7B").tag, "qwen2.5vl:7b")
        custom = find_model("llama3.2:3b")
        self.assertEqual((custom.tag, custom.vision), ("llama3.2:3b", None))

    def test_listing_mentions_every_model(self):
        text = describe_models({"phi4-mini:latest"})
        for spec in MODELS:
            self.assertIn(spec.tag, text)


class SettingsTests(unittest.TestCase):
    def test_vision_capable_model_is_used_for_images_in_auto_mode(self):
        settings = settings_for("gemma4-e4b", probe=no_probe)
        self.assertEqual((settings.model, settings.vision_model), ("gemma4:e4b", "gemma4:e4b"))

    def test_text_only_model_falls_back_to_the_vl_model_for_images(self):
        for key in ("phi4-mini", "qwen25-coder"):
            self.assertEqual(settings_for(key, probe=no_probe).vision_model, DEFAULT_VISION_TAG)

    def test_images_can_be_skipped_or_pinned(self):
        self.assertEqual(settings_for("phi4-mini", "off", probe=no_probe).vision_model, "")
        self.assertEqual(settings_for("phi4-mini", "qwen35-4b", probe=no_probe).vision_model, "qwen3.5:4b")

    def test_ollama_capabilities_override_the_catalogue(self):
        spec = find_model("qwen35-4b")
        self.assertFalse(supports_vision(spec, probe=lambda tag: {"completion"}))
        self.assertTrue(supports_vision(find_model("phi4-mini"), probe=lambda tag: {"completion", "vision"}))

    def test_code_model_is_resolved(self):
        self.assertEqual(settings_for("phi4-mini", code_model="qwen25-coder", probe=no_probe).code_model,
                         "qwen2.5-coder:3b")

    def test_missing_models_only_reported_when_ollama_is_reachable(self):
        settings = settings_for("gemma4-e4b", probe=no_probe)
        self.assertEqual(missing_models(settings, None), [])
        self.assertEqual(missing_models(settings, {"phi4-mini:latest"}), ["gemma4:e4b"])
        self.assertEqual(missing_models(settings_for("phi4-mini", probe=no_probe), {"phi4-mini:latest"}), [])


class OllamaClientTests(unittest.TestCase):
    def _response(self, payload):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(payload).encode()
        return response

    def test_is_installed_handles_latest_suffix(self):
        installed = {"phi4-mini:latest", "qwen2.5vl:7b"}
        self.assertTrue(ollama_client.is_installed("phi4-mini", installed))
        self.assertTrue(ollama_client.is_installed("qwen2.5vl:7b", installed))
        self.assertFalse(ollama_client.is_installed("gemma4:e4b", installed))
        self.assertIsNone(ollama_client.is_installed("gemma4:e4b", None))

    def test_list_installed_and_unreachable(self):
        with mock.patch("urllib.request.urlopen", return_value=self._response({"models": [{"name": "a:1"}]})):
            self.assertEqual(ollama_client.list_installed(), {"a:1"})
        with mock.patch("urllib.request.urlopen", side_effect=OSError("down")):
            self.assertIsNone(ollama_client.list_installed())
            self.assertIsNone(ollama_client.fetch_capabilities("x"))

    def test_chat_requests_disable_thinking(self):
        sent = {}

        def fake_urlopen(request, timeout=0):
            sent.update(json.loads(request.data))
            return self._response({"message": {"content": "{\"summary\": \"ok\"}"}})

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            result = ollama_client.chat_json("gemma4:e4b", "sys", "hi")
        self.assertIs(sent["think"], False)
        self.assertEqual(result, {"summary": "ok"})


if __name__ == "__main__":
    unittest.main()
