# SPDX-License-Identifier: Apache-2.0
import pytest


@pytest.fixture(autouse=True)
def dashboard_test_environment(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    monkeypatch.setattr("dashboard.settings.LOCKFILE_DIR", f"{tmp_path}/")

    # Keep the Celery chain and progress updates, but skip its simulated wait.
    monkeypatch.setattr("dashboard.internet_nl_dashboard.logic.domains.sleep.run", lambda: None)
