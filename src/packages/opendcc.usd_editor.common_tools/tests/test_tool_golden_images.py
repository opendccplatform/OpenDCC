# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path

from Qt import QtGui
import opendcc.core as core
from common_tool_settings import MoveAxisOrientation, MoveSnapMode
from tool_utils import ToolViewportTestCase


class TestToolGoldenImages(ToolViewportTestCase):
    def setUp(self):
        previous_format = QtGui.QSurfaceFormat.defaultFormat()
        self.addCleanup(QtGui.QSurfaceFormat.setDefaultFormat, previous_format)
        surface_format = QtGui.QSurfaceFormat(previous_format)
        # Match alpha blending of the reference capture for translucent handles.
        surface_format.setAlphaBufferSize(8)
        QtGui.QSurfaceFormat.setDefaultFormat(surface_format)
        super().setUp()
        settings = self.app.get_settings()
        settings.set_bool("viewport.background.gradient_enable", False)
        settings.set_double_array("viewport.selection_color", [1, 1, 0, 0.5])
        settings.set_double("viewport.manipulators.global_scale", 1)
        settings.set_int("viewport.move_tool.axis_orientation", MoveAxisOrientation.WORLD)
        settings.set_int("viewport.move_tool.snap_mode", MoveSnapMode.OFF)
        settings.set_int(
            "viewport.rotate_tool.orientation",
            int(core.ViewportRotateManipulator.Orientation.WORLD),
        )
        settings.set_bool("viewport.rotate_tool.step_mode", False)
        settings.set_int(
            "viewport.scale_tool.step_mode", int(core.ViewportScaleManipulator.StepMode.OFF)
        )
        self.view.set_color_mode("disabled")

    def check_tool(self, name, start, end):
        self.add_cube()
        self.select("/Cube")
        self.activate(name + "_tool")
        stack = self.app.get_undo_stack()
        stack.clear()
        before = self.stage.GetRootLayer().ExportToString()
        self.capture_gesture_states(name, start, end)
        after = self.stage.GetRootLayer().ExportToString()
        self.assertNotEqual(before, after)
        self.assertEqual(stack.get_size(), 1)
        stack.undo()
        self.assertEqual(self.stage.GetRootLayer().ExportToString(), before)
        stack.redo()
        self.assertEqual(self.stage.GetRootLayer().ExportToString(), after)
        self.assert_gesture_goldens(
            Path(__file__).parent / "baseline" / "tools", name, max_mean_error=2e-5
        )

    def test_move_default_hover_drag(self):
        self.check_tool("move", (245, 200), (275, 200))

    def test_rotate_default_hover_drag(self):
        self.check_tool("rotate", (242, 158), (260, 200))

    def test_scale_default_hover_drag(self):
        self.check_tool("scale", (245, 200), (275, 200))
