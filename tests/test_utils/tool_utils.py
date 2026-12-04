# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path

from Qt import QtCore, QtGui, QtWidgets
from pxr import Gf, Sdf, Usd, UsdGeom
import opendcc.core as core
from image_utils import ImageDiffingTestCase, compare_images
from viewport_utils import project_to_viewport

VIEWPORT_SIZE = 400
DRAG_FRACTIONS = (0.25, 0.5, 0.75, 1)

TRANSLATE_SCALE_HANDLES = (
    ("X", "XY", (245, 200), (275, 200)),
    ("Y", "XY", (200, 155), (200, 125)),
    ("Z", "YZ", (155, 200), (125, 200)),
    ("XY", "XY", (230, 170), (250, 150)),
    ("XZ", "XZ", (230, 230), (250, 250)),
    ("YZ", "YZ", (170, 170), (150, 150)),
    ("XYZ", "XY", (200, 200), (220, 180)),
)

ROTATE_HANDLES = (
    ("X", "YZ", (242, 242), (260, 200)),
    ("Y", "XZ", (242, 242), (260, 200)),
    ("Z", "XY", (242, 242), (260, 200)),
    ("VIEW", "XY", (249, 151), (269, 200)),
    ("XYZ", "XY", (242, 158), (260, 200)),
)


class ToolViewportTestCase(ImageDiffingTestCase):
    def setUp(self):
        self.image_directory = Path(self._testMethodName)
        self.image_directory.mkdir(exist_ok=True)
        self.app = core.Application.instance()
        window = self.app.get_main_window()
        if window.isVisible():
            # Shared manipulators cache the last viewport's draw matrices.
            window.hide()
            self.addCleanup(window.show)
        self.session = self.app.get_session()
        self.viewport = core.ViewportWidget()
        self.view = self.viewport.get_viewport_view()
        self.widget = self.view.get_widget()
        self.widget.setFixedSize(VIEWPORT_SIZE, VIEWPORT_SIZE)
        self.viewport.show()
        self.addCleanup(self.viewport.deleteLater)
        self.addCleanup(self.viewport.close)
        self.stage = Usd.Stage.CreateInMemory()
        self.session.set_current_stage(self.stage)
        self.addCleanup(self.session.close_stage, self.session.get_current_stage_id())
        self.addCleanup(self.app.set_current_viewport_tool, None)
        self.app.set_current_viewport_tool(None)
        self.app.clear_prim_selection()
        self.app.set_selection_mode(core.Application.SelectionMode.PRIMS)
        self.app.get_undo_stack().clear()
        self.camera = UsdGeom.Camera.Define(self.stage, "/Camera")
        self.camera.CreateProjectionAttr(UsdGeom.Tokens.orthographic)
        self.camera.CreateHorizontalApertureAttr(100)
        self.camera.CreateVerticalApertureAttr(100)
        self.camera.AddTranslateOp().Set(Gf.Vec3d(0, 0, 10))
        self.view.look_through(self.camera.GetPath())
        settings = self.app.get_settings()
        settings.set_bool("viewport.grid.enable", False)
        settings.set_bool("viewport.show_camera", False)
        settings.set_double_array("viewport.background.color", [0.15, 0.15, 0.15])
        self.capture_viewport(self.view, "initial.png")

    def set_camera_plane(self, plane, tilt=False):
        position, rotation = {
            "XY": ((0, 0, 10), (0, 0, 0)),
            "XZ": ((0, 10, 0), (-90, 0, 0)),
            "YZ": ((10, 0, 0), (0, 90, 0)),
        }[plane]
        if tilt:
            # Separate the axis ring from the coincident screen-space trackball border.
            rotation = {"XY": (15, 0, 0), "XZ": (-75, 0, 0), "YZ": (15, 90, 0)}[plane]
            matrix = Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d.XAxis(), rotation[0]))
            matrix *= Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d.YAxis(), rotation[1]))
            position = matrix.TransformDir(Gf.Vec3d(0, 0, 10))
        camera_api = UsdGeom.XformCommonAPI(self.camera)
        camera_api.SetTranslate(Gf.Vec3d(*position))
        camera_api.SetRotate(Gf.Vec3f(*rotation))
        self.view.look_through(self.camera.GetPath())
        self.capture_viewport(self.view, "camera_" + plane + ".png")

    def capture_viewport(self, view, path, ready=None, timeout=10, *, before_capture=None):
        self.widget.update()
        return super().capture_viewport(
            view, self.image_directory / path, ready, timeout, before_capture=before_capture
        )

    def mouse(
        self,
        event_type,
        position,
        button=QtCore.Qt.NoButton,
        buttons=QtCore.Qt.NoButton,
        modifiers=QtCore.Qt.NoModifier,
    ):
        point = QtCore.QPointF(*position)
        event = QtGui.QMouseEvent(event_type, point, button, buttons, modifiers)
        QtWidgets.QApplication.sendEvent(self.widget, event)

    def hover(self, position):
        self.mouse(QtCore.QEvent.MouseMove, position)
        # Handle picking reads the previous frame's GPU buffer.
        self.widget.repaint()
        self.widget.repaint()
        self.capture_viewport(self.view, "hover.png")
        self.mouse(QtCore.QEvent.MouseMove, position)
        self.widget.repaint()
        self.widget.repaint()

    def drag(self, start, end, *, hover=None):
        (self.hover if hover is None else hover)(start)
        self.mouse(
            QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton
        )
        for fraction in DRAG_FRACTIONS:
            position = tuple(a + (b - a) * fraction for a, b in zip(start, end))
            self.mouse(QtCore.QEvent.MouseMove, position, buttons=QtCore.Qt.LeftButton)
        self.mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton)
        self.capture_viewport(self.view, "drag.png")

    def activate(self, name):
        tool = core.ViewportToolContextRegistry.create_tool_context("USD", name)
        self.assertIsNotNone(tool, "Missing tool: " + name)
        self.app.set_current_viewport_tool(tool)
        self.capture_viewport(self.view, "active.png")
        return tool

    def capture_gesture_states(self, name, start, end):
        images = {}
        self.hover((20, 20))
        images["default"] = self.capture_viewport(self.view, name + "_default.png")
        self.hover(start)
        images["hover"] = self.capture_viewport(self.view, name + "_hover.png")
        self.mouse(
            QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton
        )
        try:
            for fraction in DRAG_FRACTIONS:
                position = tuple(a + (b - a) * fraction for a, b in zip(start, end))
                self.mouse(QtCore.QEvent.MouseMove, position, buttons=QtCore.Qt.LeftButton)
            images["drag"] = self.capture_viewport(self.view, name + "_drag.png")
        finally:
            self.mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton)
        self.assertGreater(compare_images(images["default"], images["hover"]).nfail, 5)
        self.assertGreater(compare_images(images["hover"], images["drag"]).nfail, 5)
        return images

    def assert_gesture_goldens(self, directory, name, max_mean_error=1e-5):
        for state in ("default", "hover", "drag"):
            filename = name + "_" + state + ".png"
            self.assert_images_close(
                directory / filename, self.image_directory / filename, max_mean_error=max_mean_error
            )

    def add_cube(self, path="/Cube", position=(0, 0, 0)):
        cube = UsdGeom.Cube.Define(self.stage, path)
        cube.CreateSizeAttr(1)
        cube.AddTranslateOp().Set(Gf.Vec3d(*position))
        point = project_to_viewport(self.view, position)
        x, y = round(point[0]), round(point[1])
        self.capture_viewport(
            self.view,
            "cube.png",
            lambda image: image.getpixel(x, y)[:3] != image.getpixel(5, 5)[:3],
        )
        return cube

    def select(self, *paths):
        self.app.set_prim_selection([Sdf.Path(path) for path in paths])

    def settings_panel(self):
        panel = core.ToolSettingsView()
        self.addCleanup(panel.deleteLater)
        self.addCleanup(panel.close)
        return panel

    def combo(self, panel, first_item):
        matches = [
            widget
            for widget in panel.findChildren(QtWidgets.QComboBox)
            if widget.itemText(0) == first_item
        ]
        self.assertEqual(len(matches), 1, "Missing or ambiguous combo: " + first_item)
        return matches[0]

    def set_combo(self, combo, index):
        combo.setCurrentIndex(index)
        combo.activated.emit(index)

    def button(self, panel, text):
        matches = [
            widget for widget in panel.findChildren(QtWidgets.QPushButton) if widget.text() == text
        ]
        self.assertEqual(len(matches), 1, "Missing or ambiguous button: " + text)
        return matches[0]
