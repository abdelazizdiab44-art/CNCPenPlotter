"""Main window: sidebar navigation, header actions and the page stack."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from ui import pages
from ui.controller import Controller
from ui.i18n import language, set_language, tr
from ui.theme import STYLE


class PenBotMainWindow(QMainWindow):
    PAGES = ["Dashboard", "Manual control", "Text writing", "Drawing area",
             "Run jobs", "Job history", "Settings", "About"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("The Outliers")
        self.resize(1360, 860)
        self.setMinimumSize(1100, 700)
        self.setStyleSheet(STYLE)
        self.c = Controller()
        self.strokes: list = []
        self.current = 0
        set_language(self.c.settings.value("language", "en"))
        self.c.changed.connect(self.refresh)
        self.c.message.connect(lambda text: self.statusBar().showMessage(tr(text), 6000))
        self.build()

    def build(self):
        """(Re)create all widgets; state lives in the controller, so nothing is lost."""
        self.setLayoutDirection(Qt.RightToLeft if language() == "ar" else Qt.LeftToRight)
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)

        sidebar = QFrame(objectName="Sidebar")
        sidebar.setFixedWidth(210)
        menu = QVBoxLayout(sidebar)
        menu.addWidget(QLabel("The Outliers", objectName="Brand"))
        self.nav = []
        for index, name in enumerate(self.PAGES):
            if name == "Settings":
                menu.addStretch()
            item = QPushButton(tr(name), objectName="Nav")
            item.setCheckable(True)
            item.setAutoExclusive(True)
            item.clicked.connect(lambda _=False, i=index: self.go(i))
            menu.addWidget(item)
            self.nav.append(item)
        layout.addWidget(sidebar)

        main = QVBoxLayout()
        main.setContentsMargins(16, 14, 16, 10)
        header = QHBoxLayout()
        self.title = QLabel(objectName="Title")
        header.addWidget(self.title, 1)
        self.lang_button = pages.button("العربية" if language() == "en" else "English", self.toggle_language)
        self.sim_button = pages.button("", self.toggle_simulation)
        self.connect_button = pages.button("", self.c.toggle_connection, "Primary")
        for widget in (self.lang_button, self.sim_button, self.connect_button,
                       pages.button("Emergency stop", self.c.emergency_stop, "Danger")):
            header.addWidget(widget)
        main.addLayout(header)

        c = self.c
        self.pages = [pages.Dashboard(c), pages.Manual(c), pages.TextPage(c), pages.Drawing(c, self.strokes),
                      pages.Jobs(c), pages.History(c), pages.SettingsPage(c), pages.About(c)]
        self.stack = QStackedWidget()
        for page in self.pages:
            area = QScrollArea(widgetResizable=True, frameShape=QFrame.NoFrame)
            area.setWidget(page)
            self.stack.addWidget(area)
        main.addWidget(self.stack, 1)
        layout.addLayout(main, 1)
        self.setCentralWidget(root)
        self.go(self.current)

    def go(self, index: int):
        self.current = index
        self.stack.setCurrentIndex(index)
        self.nav[index].setChecked(True)
        self.title.setText(tr(self.PAGES[index]))
        self.refresh()

    def refresh(self):
        c = self.c
        self.sim_button.setText(tr("Simulation: on" if c.simulation else "Simulation: off"))
        self.connect_button.setText(tr("Connecting…" if c.busy == "connecting"
                                       else "Disconnect" if c.connected else "Connect Arduino"))
        self.connect_button.setEnabled(c.busy != "connecting")
        self.pages[self.current].refresh()

    def toggle_simulation(self):
        self.c.stop()
        self.c.simulation = not self.c.simulation
        self.c.changed.emit()

    def toggle_language(self):
        set_language("ar" if language() == "en" else "en")
        self.c.settings.setValue("language", language())
        self.build()

    def closeEvent(self, event):
        self.c.stop()
        self.c.serial.disconnect()
        super().closeEvent(event)
