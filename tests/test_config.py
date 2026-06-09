from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from paper_research.config import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    load_client,
    resolve_api_key,
    resolve_backend_url,
    resolve_model_backend,
    resolve_model_name,
)


class ConfigTests(unittest.TestCase):
    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_prefers_explicit_argument(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OPENAI_MODEL": "env-model", "TRITON_MODEL": "legacy-model"}, clear=True):
            self.assertEqual(resolve_model_name("explicit-model"), "explicit-model")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_prefers_openai_model_env(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OPENAI_MODEL": "openai-model", "TRITON_MODEL": "legacy-model"}, clear=True):
            self.assertEqual(resolve_model_name(), "openai-model")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_falls_back_to_triton_model_env(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"TRITON_MODEL": "legacy-model"}, clear=True):
            self.assertEqual(resolve_model_name(), "legacy-model")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_backend_prefers_explicit_argument(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"MODEL_BACKEND": "openai"}, clear=True):
            self.assertEqual(resolve_model_backend("ollama"), "ollama")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_backend_detects_ollama_env(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OLLAMA_MODEL": "qwen3.5:2b"}, clear=True):
            self.assertEqual(resolve_model_backend(), "ollama")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_uses_ollama_default_when_backend_is_ollama(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {"MODEL_BACKEND": "ollama"},
            clear=True,
        ):
            self.assertEqual(resolve_model_name(), DEFAULT_OLLAMA_MODEL)

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_prefers_backend_argument_over_env(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {"MODEL_BACKEND": "openai", "OLLAMA_MODEL": "qwen3.5:2b"},
            clear=True,
        ):
            self.assertEqual(resolve_model_name(backend="ollama"), "qwen3.5:2b")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_model_name_uses_default_when_env_missing(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_model_name(), DEFAULT_MODEL)

    @patch("paper_research.config.load_dotenv")
    def test_resolve_backend_url_prefers_explicit_argument(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OPENAI_BASE_URL": "https://example.com/v1"}, clear=True):
            self.assertEqual(resolve_backend_url("https://cli.example/v1"), "https://cli.example/v1")

    @patch("paper_research.config.load_dotenv")
    def test_resolve_api_key_prefers_explicit_argument(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OPENAI_API_KEY": "env-key"}, clear=True):
            self.assertEqual(resolve_api_key("cli-key"), "cli-key")

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_prefers_openai_env_names(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "openai-key",
                "OPENAI_BASE_URL": "https://example.com/v1",
                "TRITON_API_KEY": "legacy-key",
                "TRITON_BASE_URL": "https://legacy.example/v1",
            },
            clear=True,
        ):
            load_client()

        async_openai.assert_called_once_with(
            base_url="https://example.com/v1",
            api_key="openai-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_falls_back_to_triton_env_names(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {
                "TRITON_API_KEY": "legacy-key",
                "TRITON_BASE_URL": "https://legacy.example/v1",
            },
            clear=True,
        ):
            load_client()

        async_openai.assert_called_once_with(
            base_url="https://legacy.example/v1",
            api_key="legacy-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_uses_default_base_url(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(os.environ, {"OPENAI_API_KEY": "openai-key"}, clear=True):
            load_client()

        async_openai.assert_called_once_with(
            base_url=DEFAULT_BASE_URL,
            api_key="openai-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_uses_ollama_defaults_when_backend_is_ollama(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {"MODEL_BACKEND": "ollama", "OLLAMA_MODEL": "qwen3.5:2b"},
            clear=True,
        ):
            load_client()

        async_openai.assert_called_once_with(
            base_url=DEFAULT_OLLAMA_BASE_URL,
            api_key="ollama",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_prefers_explicit_ollama_env_names(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {
                "MODEL_BACKEND": "ollama",
                "OLLAMA_API_KEY": "ollama-key",
                "OLLAMA_BASE_URL": "http://127.0.0.1:11434/v1",
                "OLLAMA_MODEL": "qwen3.5:2b",
            },
            clear=True,
        ):
            load_client()

        async_openai.assert_called_once_with(
            base_url="http://127.0.0.1:11434/v1",
            api_key="ollama-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_prefers_explicit_backend_url_and_api_key(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {
                "MODEL_BACKEND": "openai",
                "OPENAI_API_KEY": "env-key",
                "OPENAI_BASE_URL": "https://env.example/v1",
            },
            clear=True,
        ):
            load_client(backend="openai", backend_url="https://cli.example/v1", api_key="cli-key")

        async_openai.assert_called_once_with(
            base_url="https://cli.example/v1",
            api_key="cli-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_prefers_explicit_ollama_backend_url_and_api_key(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {
                "MODEL_BACKEND": "ollama",
                "OLLAMA_API_KEY": "env-ollama-key",
                "OLLAMA_BASE_URL": "http://env.example:11434/v1",
            },
            clear=True,
        ):
            load_client(backend="ollama", backend_url="http://cli.example:11434/v1", api_key="cli-ollama-key")

        async_openai.assert_called_once_with(
            base_url="http://cli.example:11434/v1",
            api_key="cli-ollama-key",
        )

    @patch("paper_research.config.AsyncOpenAI")
    @patch("paper_research.config.load_dotenv")
    def test_load_client_prefers_backend_argument_over_env(self, load_dotenv, async_openai) -> None:
        del load_dotenv
        with patch.dict(
            os.environ,
            {"MODEL_BACKEND": "openai"},
            clear=True,
        ):
            load_client(backend="ollama")

        async_openai.assert_called_once_with(
            base_url=DEFAULT_OLLAMA_BASE_URL,
            api_key="ollama",
        )

    @patch("paper_research.config.load_dotenv")
    def test_load_client_requires_any_supported_api_key(self, load_dotenv) -> None:
        del load_dotenv
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY or TRITON_API_KEY"):
                load_client()


if __name__ == "__main__":
    unittest.main()
