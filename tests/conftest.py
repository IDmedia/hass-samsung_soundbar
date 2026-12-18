"""Test configuration for Samsung Soundbar."""
from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
  """Enable custom integrations for all tests."""
  yield


@pytest.fixture
def mock_setup_entry():
  """Stop config flow tests from setting up the entry and opening real sockets."""
  with patch(
    "custom_components.samsung_soundbar.async_setup_entry", return_value=True
  ) as mock:
    yield mock
