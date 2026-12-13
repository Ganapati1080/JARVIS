"""Provider and model settings dialog for the JARVIS desktop UI."""

import os

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from credential_store import get_api_key, set_api_key
from MEMORIES.memory_manager import load_config, save_config
from model_catalog import DEFAULT_MODELS
from provider_manager import ProviderManager


PROVIDER_NAMES = {
    "ollama": "Ollama (local)",
    "openai": "OpenAI",
    "google": "Google Gemini",
}


class AISettingsDialog(QDialog):
    """Lets the user select a provider/model and securely save credentials."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("JARVIS · AI Settings")
        self.setMinimumWidth(480)
        self.setModal(True)

        config = load_config().get("ai", {})
        self.provider_combo = QComboBox()
        for provider_id, label in PROVIDER_NAMES.items():
            self.provider_combo.addItem(label, provider_id)

        current_provider = config.get("provider", "ollama")
        provider_index = self.provider_combo.findData(current_provider)
        self.provider_combo.setCurrentIndex(max(0, provider_index))

        self.model_combo = QComboBox()
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setObjectName("hint")

        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("Paste API key (leave blank to keep saved key)")
        self.api_key.setClearButtonEnabled(True)
        self.key_status = QLabel()
        self.key_status.setObjectName("hint")

        self.connection_status = QLabel("Connection has not been tested.")
        self.connection_status.setWordWrap(True)
        self.connection_status.setObjectName("hint")

        form = QFormLayout()
        form.addRow("Provider", self.provider_combo)
        form.addRow("Model", self.model_combo)
        form.addRow("About this model", self.description)
        form.addRow("API key", self.api_key)
        form.addRow("", self.key_status)

        self.test_button = QPushButton("TEST CONNECTION")
        self.test_button.clicked.connect(self._test_connection)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.test_button)
        layout.addWidget(self.connection_status)
        layout.addWidget(buttons)

        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        self.model_combo.currentIndexChanged.connect(self._model_changed)
        self._provider_changed()
        saved_model = config.get("model")
        if saved_model:
            index = self.model_combo.findData(saved_model)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)

        self.setStyleSheet("""
            QDialog { background: #080e18; color: #e6f3ff; }
            QLabel { color: #e6f3ff; }
            QLabel#hint { color: #91aec4; }
            QComboBox, QLineEdit {
                background: #101d2b; color: #eff9ff;
                border: 1px solid #29445a; border-radius: 8px;
                padding: 9px;
            }
            QPushButton {
                background: #15364d; color: #e9faff;
                border: 1px solid #3daed8; border-radius: 8px;
                padding: 9px 14px; font-weight: 700;
            }
        """)

    def _provider(self):
        return self.provider_combo.currentData()

    def _model(self):
        return self.model_combo.currentData()

    def _provider_changed(self):
        provider = self._provider()
        previous_model = self._model()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        models = DEFAULT_MODELS.get(provider, {})
        for model_id, details in models.items():
            self.model_combo.addItem(details["name"], model_id)
        index = self.model_combo.findData(previous_model)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        self.model_combo.blockSignals(False)

        needs_key = any(
            details.get("requires_api_key", False)
            for details in models.values()
        )
        self.api_key.setEnabled(needs_key)
        self.api_key.setPlaceholderText(
            "Paste API key (leave blank to keep saved key)" if needs_key
            else "Not required for local Ollama"
        )
        self._refresh_key_status()
        self._model_changed()

    def _model_changed(self):
        details = DEFAULT_MODELS.get(self._provider(), {}).get(self._model(), {})
        self.description.setText(details.get("description", ""))
        self.connection_status.setText("Connection has not been tested.")

    def _refresh_key_status(self):
        provider = self._provider()
        needs_key = any(
            details.get("requires_api_key", False)
            for details in DEFAULT_MODELS.get(provider, {}).values()
        )
        if not needs_key:
            self.key_status.setText("Ollama does not require an API key.")
            return
        environment_name = {
            "openai": "OPENAI_API_KEY",
            "google": "GEMINI_API_KEY",
        }.get(provider)
        environment_key = os.environ.get(environment_name) if environment_name else None
        if provider == "google":
            environment_key = environment_key or os.environ.get("GOOGLE_API_KEY")
        if environment_key:
            self.key_status.setText("An API key is available from your environment.")
            return
        try:
            saved = bool(get_api_key(provider))
            self.key_status.setText(
                "A key is saved in your system credential manager."
                if saved else
                "No saved key found. Enter an API key to use this provider."
            )
        except Exception as exc:
            self.key_status.setText(f"Secure key storage unavailable: {exc}")

    def _test_connection(self):
        provider = self._provider()
        model = self._model()
        entered_key = self.api_key.text().strip() or None
        self.test_button.setEnabled(False)
        self.connection_status.setText("Testing connection…")
        try:
            manager = ProviderManager(
                provider_name=provider,
                model=model,
                api_key=entered_key,
            )
            success, message = manager.test_connection()
            self.connection_status.setText(message)
            if not success:
                QMessageBox.warning(self, "Connection test failed", message)
        except Exception as exc:
            message = str(exc)
            self.connection_status.setText(message)
            QMessageBox.warning(self, "Connection test failed", message)
        finally:
            self.test_button.setEnabled(True)

    def _save(self):
        provider = self._provider()
        model = self._model()
        details = DEFAULT_MODELS.get(provider, {}).get(model)
        if not details:
            QMessageBox.warning(self, "Select a model", "Please select a valid model.")
            return

        entered_key = self.api_key.text().strip()
        if details.get("requires_api_key"):
            try:
                environment_name = {
                    "openai": "OPENAI_API_KEY",
                    "google": "GEMINI_API_KEY",
                }.get(provider)
                environment_key = os.environ.get(environment_name) if environment_name else None
                if provider == "google":
                    environment_key = environment_key or os.environ.get("GOOGLE_API_KEY")
                if entered_key:
                    set_api_key(provider, entered_key)
                elif not environment_key and not get_api_key(provider):
                    QMessageBox.warning(
                        self, "API key required",
                        "Enter an API key before selecting this cloud provider."
                    )
                    return
            except Exception as exc:
                QMessageBox.critical(
                    self, "Secure storage unavailable",
                    f"JARVIS could not save or retrieve this API key securely.\n\n{exc}"
                )
                return

        config = load_config()
        config.setdefault("ai", {})
        config["ai"]["provider"] = provider
        config["ai"]["model"] = model
        save_config(config)
        self.accept()
