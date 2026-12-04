# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path

from pxr import Gf
import opendcc.core as core
from test_tool_gui import DrawManipulator, ManipulatorTool
from tool_utils import ToolViewportTestCase


class TestPythonManipulatorGoldenImages(ToolViewportTestCase):
    def test_default_hover_drag(self):
        self.app.get_settings().set_bool("viewport.background.gradient_enable", False)
        self.view.set_color_mode("disabled")
        manipulator = DrawManipulator()
        tool = ManipulatorTool(manipulator)
        self.app.set_current_viewport_tool(tool)
        self.capture_viewport(
            self.view, "populated.png", lambda image: image.getpixel(200, 200)[0] > 0.9
        )
        before = self.stage.GetRootLayer().ExportToString()
        self.capture_gesture_states("python", (200, 200), (225, 215))
        self.assertTrue(tool.was_picked)
        self.assertFalse(manipulator.is_picked())
        self.assertTrue(Gf.IsClose(manipulator.offset, Gf.Vec2f(0.125, -0.075), 1e-6))
        self.assertEqual(self.stage.GetRootLayer().ExportToString(), before)
        self.assert_gesture_goldens(Path(__file__).parent / "baseline" / "manipulators", "python")
