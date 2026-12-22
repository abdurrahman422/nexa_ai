"""On-device profile fields shared by setup and Settings."""

from PyQt6.QtWidgets import QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from memory.config_manager import save_user_profile


class ProfileFields(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit(config.get("profile_name") or config.get("user_name", ""))
        self.preferred_name = QLineEdit(config.get("user_name", ""))
        self.address = QLineEdit(config.get("profile_address", ""))
        for field, label, hint, limit in (
            (self.name, "Your name", "Abdur Rahman", 80),
            (self.preferred_name, "Call me", "Uses your name if left blank", 80),
            (self.address, "Address (optional)", "City or address, stored on this computer", 180),
        ):
            field.setAccessibleName(label)
            field.setPlaceholderText(hint)
            field.setMaxLength(limit)
            form.addRow(label, field)

    def values(self):
        return tuple(field.text().strip() for field in (self.name, self.preferred_name, self.address))


class ProfilePanel(QWidget):
    def __init__(self, config, on_saved, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.fields = ProfileFields(config, self)
        layout.addWidget(self.fields)
        self.status = QLabel("Your address stays on this computer.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        save = QPushButton("Save profile")
        layout.addWidget(save)

        def apply():
            try:
                save_user_profile(*self.fields.values())
            except OSError:
                self.status.setText("Could not save your profile. Try again.")
                return
            self.status.setText("Profile saved.")
            on_saved()

        save.clicked.connect(apply)
