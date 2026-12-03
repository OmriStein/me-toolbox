"""Start the GUI with: python -m me_toolbox.gui"""
import sys

from PySide6.QtWidgets import QApplication

from me_toolbox.gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
