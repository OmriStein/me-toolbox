"""Main window of the me_toolbox desktop GUI (PySide6).

Layout follows the chosen mockup (option 4): analysis tree | sketch | properties,
with a results strip at the bottom. Only the helical compression spring is wired so far.
"""
import io
from contextlib import redirect_stdout

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QLabel, QMainWindow, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from me_toolbox.springs import HelicalCompressionSpring

END_TYPES = ['plain', 'plain and ground', 'squared or closed', 'squared and ground']


class SpringSketch(QWidget):
    """Simple side view of a compression spring, scaled to its free length and diameter."""

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(260)
        self.L0, self.d, self.D = 60.0, 2.5, 25.0

    def set_geometry(self, L0, d, D):
        self.L0, self.d, self.D = L0, d, D
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if self.L0 <= 0 or self.D <= 0:
            return
        s = min(w * 0.45 / self.D, h * 0.85 / self.L0)  # pixels per mm
        top, x_mid, amp = (h - self.L0 * s) / 2, w / 2, self.D * s / 2
        turns = 8
        pts = [QPointF(x_mid + amp * (1 if i % 2 == 0 else -1), top + self.L0 * s * i / (2 * turns))
               for i in range(2 * turns + 1)]
        p.setPen(QPen(QColor("#f59e0b"), max(1.0, self.d * s)))
        p.drawPolyline(pts)
        p.setPen(QColor("#8a94a3"))
        p.drawText(int(x_mid + amp + 8), int(top + self.L0 * s / 2), f"D = {self.D:g} mm")
        p.drawText(int(x_mid + amp + 8), int(top + self.L0 * s / 2 + 18), f"L0 = {self.L0:.1f} mm")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("me_toolbox")
        self.resize(1200, 700)

        # Left: analysis tree (only the compression spring exists so far)
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setFixedWidth(220)
        springs = QTreeWidgetItem(tree, ["Springs"])
        springs.setExpanded(True)
        QTreeWidgetItem(springs, ["Helical compression"])
        tree.setCurrentItem(springs.child(0))

        # Right: properties form
        self.inputs = {}
        form = QFormLayout()
        spec = [  # key, label, default, min, max, decimals, unit
            ("d", "Wire diameter d", 2.5, 0.1, 50, 2, " mm"),
            ("D", "Mean diameter D", 25.0, 1, 500, 2, " mm"),
            ("k", "Spring rate k", 3.1, 0.01, 1000, 3, " N/mm"),
            ("Fmax", "Max load Fmax", 120.0, 0.01, 100000, 2, " N"),
            ("Fmin", "Min load Fmin", 40.0, 0.01, 100000, 2, " N"),
            ("Sut", "Ultimate strength Sut", 2180.0, 1, 10000, 1, " MPa"),
            ("Ssy_pct", "Shear yield (% of Sut)", 45.0, 1, 100, 1, " %"),
            ("G", "Shear modulus G", 79300.0, 1, 300000, 0, " MPa"),
            ("E", "Elastic modulus E", 203000.0, 1, 300000, 0, " MPa"),
            ("rel", "Reliability", 90.0, 50, 99.99, 2, " %"),
        ]
        for key, label, value, lo, hi, dec, unit in spec:
            box = QDoubleSpinBox()
            box.setRange(lo, hi)
            box.setDecimals(dec)
            box.setValue(value)
            box.setSuffix(unit)
            box.valueChanged.connect(self.solve)
            form.addRow(label, box)
            self.inputs[key] = box
        self.end = QComboBox()
        self.end.addItems(END_TYPES)
        self.end.setCurrentText('squared and ground')
        self.end.currentTextChanged.connect(self.solve)
        form.addRow("End type", self.end)

        # Centre: sketch
        self.sketch = SpringSketch()

        # Bottom: results strip
        self.results = {}
        grid = QGridLayout()
        for col, key in enumerate(["k", "C", "Na", "Ls", "L0", "tau_max", "nf static",
                                   "nf fatigue"]):
            grid.addWidget(QLabel(key), 0, col)
            value = QLabel("-")
            value.setStyleSheet("font-size: 16px; font-weight: 600;")
            grid.addWidget(value, 1, col)
            self.results[key] = value
        self.status = QLabel("")
        self.status.setWordWrap(True)

        middle = QHBoxLayout()
        middle.addWidget(self.sketch, 1)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.addLayout(form)
        side_layout.addStretch()
        side.setFixedWidth(340)
        middle.addWidget(side)

        body = QVBoxLayout()
        body.addLayout(middle, 1)
        body.addWidget(self.status)
        body.addLayout(grid)

        root = QWidget()
        outer = QHBoxLayout(root)
        outer.addWidget(tree)
        outer.addLayout(body, 1)
        self.setCentralWidget(root)

        self.solve()

    def solve(self):
        v = {key: box.value() for key, box in self.inputs.items()}
        try:
            spring = HelicalCompressionSpring(
                max_force=v['Fmax'], wire_diameter=v['d'], spring_diameter=v['D'],
                ultimate_tensile_strength=v['Sut'], shear_yield_percent=v['Ssy_pct'],
                shear_modulus=v['G'], elastic_modulus=v['E'],
                end_type=self.end.currentText(), spring_rate=v['k'])
            notes = io.StringIO()
            with redirect_stdout(notes):  # check_design prints its warnings
                ok = spring.check_design()
            try:
                nf = float(spring.fatigue_analysis(v['Fmax'], v['Fmin'], v['rel'])[0])
                nf_fatigue = f"{nf:.2f}"
            except Exception as err:  # the fatigue tables are loaded from Windows-style paths
                nf, nf_fatigue = None, f"n/a ({type(err).__name__})"
            self.results["k"].setText(f"{spring.spring_rate:.2f}")
            self.results["C"].setText(f"{spring.spring_index:.2f}")
            self.results["Na"].setText(f"{spring.active_coils:.2f}")
            self.results["Ls"].setText(f"{spring.solid_length:.2f} mm")
            self.results["L0"].setText(f"{spring.free_length:.2f} mm")
            self.results["tau_max"].setText(f"{spring.max_shear_stress:.1f} MPa")
            self.results["nf static"].setText(f"{spring.static_analysis():.2f}")
            self.results["nf fatigue"].setText(nf_fatigue)
            self.sketch.set_geometry(spring.free_length, v['d'], v['D'])
            message = "Design checks: PASS" if ok else "Design checks: see notes"
            if nf is not None and nf < 1:
                message += " | fatigue nf < 1: the spring fails under cyclic load"
            self.status.setStyleSheet("")
            self.status.setText(message + ("\n" + notes.getvalue().strip()
                                           if notes.getvalue() else ""))
        except Exception as err:  # bad input (e.g. unsupported end type or zero values)
            self.status.setStyleSheet("color: #b91c1c;")
            self.status.setText(f"Error: {err}")
