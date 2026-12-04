# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

import gc
import weakref
from Qt import QtCore, QtGui, QtWidgets
from pxr import Gf, UsdGeom
import opendcc.core as core
from image_utils import compare_images
from tool_utils import ROTATE_HANDLES, TRANSLATE_SCALE_HANDLES, VIEWPORT_SIZE, ToolViewportTestCase


class DrawManipulator(core.IViewportManipulator):
    def __init__(self):
        super().__init__()
        self.selection_id = None
        self.selected = 0
        self.pressed = False
        self.events = []
        self.offset = Gf.Vec2f(0)

    def draw(self, view, manager):
        if self.selection_id is None:
            self.selection_id = manager.create_selection_id()
        self.selected = manager.get_current_selection()
        manager.begin_drawable(self.selection_id)
        color = (
            (0, 1, 1)
            if self.pressed
            else (1, 1, 0)
            if self.selected == self.selection_id
            else (1, 0, 1)
        )
        manager.set_color(Gf.Vec4f(*color, 1))
        manager.set_paint_style(manager.PaintStyle.FLAT)
        manager.set_depth_priority(2)
        manager.set_prim_type(manager.PrimitiveType.TriangleFan)
        manager.rect2d(Gf.Vec2f(-0.2) + self.offset, Gf.Vec2f(0.2) + self.offset)
        manager.end_drawable()

    def on_mouse_press(self, event, view, manager):
        self.pressed = manager.get_current_selection() == self.selection_id
        self.start = Gf.Vec2f(event.x(), event.y())
        self.start_offset = Gf.Vec2f(self.offset)
        self.events.append("press")

    def on_mouse_move(self, event, view, manager):
        if self.pressed:
            _, _, width, height = view.get_viewport_dimensions()
            self.offset = self.start_offset + Gf.Vec2f(
                2 * (event.x() - self.start[0]) / width,
                -2 * (event.y() - self.start[1]) / height,
            )
        self.events.append("move")

    def on_mouse_release(self, event, view, manager):
        self.events.append("release")
        self.pressed = False

    def is_picked(self):
        return self.pressed


class ManipulatorTool(core.IViewportToolContext):
    def __init__(self, manipulator, name="python_gui_tool"):
        super().__init__()
        self.manipulator = manipulator
        self.name = name
        self.last_delta = None
        self.was_picked = False
        self.keys = []
        self.amount = 1

    def get_name(self):
        return self.name

    def draw(self, view, manager):
        self.manipulator.draw(view, manager)

    def on_mouse_press(self, event, view, manager):
        self.manipulator.on_mouse_press(event, view, manager)
        self.was_picked = self.manipulator.is_picked()
        return self.was_picked

    def on_mouse_move(self, event, view, manager):
        self.manipulator.on_mouse_move(event, view, manager)
        if self.manipulator.is_picked() and hasattr(self.manipulator, "get_delta"):
            self.last_delta = self.manipulator.get_delta()
        return self.manipulator.is_picked()

    def on_mouse_release(self, event, view, manager):
        self.manipulator.on_mouse_release(event, view, manager)
        return True

    def on_key_press(self, event, view, manager):
        self.keys.append(("press", event.key()))
        return True

    def on_key_release(self, event, view, manager):
        self.keys.append(("release", event.key()))
        return True

    def get_cursor(self):
        return QtGui.QCursor(QtCore.Qt.CrossCursor)


class TestToolGui(ToolViewportTestCase):
    def test_cursor_override_lifetime_none_and_failures(self):
        class CursorTool(core.IViewportToolContext):
            result = QtCore.Qt.CrossCursor

            def get_name(self):
                return "python_cursor_lifetime_tool"

            def get_cursor(self):
                if self.result is None:
                    return None
                if self.result == "exception":
                    raise ValueError("cursor callback failure")
                if self.result == "invalid":
                    return object()
                return QtGui.QCursor(self.result)

        tool = CursorTool()
        first = core.IViewportToolContext.get_cursor(tool)
        tool.result = QtCore.Qt.SizeAllCursor
        second = core.IViewportToolContext.get_cursor(tool)
        gc.collect()
        self.assertEqual(first.shape(), QtCore.Qt.CrossCursor)
        self.assertEqual(second.shape(), QtCore.Qt.SizeAllCursor)
        for result in (None, "exception", "invalid"):
            tool.result = result
            self.assertIsNone(core.IViewportToolContext.get_cursor(tool))
        tool.result = QtCore.Qt.CrossCursor
        self.assertEqual(core.IViewportToolContext.get_cursor(tool).shape(), QtCore.Qt.CrossCursor)

    def test_press_and_double_click_use_event_position_without_mouse_move(self):
        class PositionTool(core.IViewportToolContext):
            def get_name(self):
                return "python_position_tool"

            def on_mouse_press(self, event, view, manager):
                self.position = (event.x(), event.y())
                return True

        tool = PositionTool()
        self.app.set_current_viewport_tool(tool)
        for event_type, position in (
            (QtCore.QEvent.MouseButtonPress, (75, 90)),
            (QtCore.QEvent.MouseButtonDblClick, (120, 150)),
        ):
            self.mouse(event_type, position, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
            self.assertEqual(tool.position, position)
            self.mouse(QtCore.QEvent.MouseButtonRelease, position, QtCore.Qt.LeftButton)

    def test_python_draw_and_custom_manipulator_picking(self):
        baseline = self.capture_viewport(self.view, "before_draw.png")
        manipulator = DrawManipulator()
        tool = ManipulatorTool(manipulator)
        self.app.set_current_viewport_tool(tool)
        drawn = self.capture_viewport(
            self.view, "python_draw.png", lambda image: image.getpixel(200, 200)[0] > 0.9
        )
        self.assertGreater(compare_images(baseline, drawn).nfail, 100)
        self.hover((200, 200))
        self.assertEqual(manipulator.selected, manipulator.selection_id)
        self.drag((200, 200), (225, 215))
        self.assertTrue(tool.was_picked)
        self.assertFalse(manipulator.is_picked())
        self.assertIn("press", manipulator.events)
        self.assertIn("release", manipulator.events)
        self.hover((40, 40))
        self.drag((40, 40), (45, 45))
        self.assertFalse(tool.was_picked)
        self.app.set_current_viewport_tool(None)
        cleared = self.capture_viewport(self.view, "after_draw.png")
        self.assertEqual(compare_images(baseline, cleared).nfail, 0)

    def test_python_settings_panel_controls_state_and_is_destroyed_on_switch(self):
        tool = ManipulatorTool(DrawManipulator(), "python_settings_tool")
        registry = core.ToolSettingsViewRegistry
        widgets = []

        def factory():
            widget = QtWidgets.QSpinBox()
            widget.setObjectName("python_tool_amount")
            widget.setValue(tool.amount)
            widget.valueChanged.connect(lambda value: setattr(tool, "amount", value))
            widgets.append(widget)
            return widget

        self.assertTrue(registry.register_tool_settings_view(tool.name, "USD", factory))
        self.addCleanup(registry.unregister_tool_settings_view, tool.name, "USD")
        self.app.set_current_viewport_tool(tool)
        panel = self.settings_panel()
        control = panel.findChild(QtWidgets.QSpinBox, "python_tool_amount")
        self.assertTrue(any(control is widget for widget in widgets))
        control.setValue(7)
        self.assertEqual(tool.amount, 7)
        destroyed = []
        control.destroyed.connect(lambda: destroyed.append(True))
        self.app.set_current_viewport_tool(
            ManipulatorTool(DrawManipulator(), "other_settings_tool")
        )
        self.assertEqual(destroyed, [True])
        with self.assertRaises(RuntimeError):
            control.value()
        self.app.set_current_viewport_tool(tool)
        self.assertEqual(panel.findChild(QtWidgets.QSpinBox, "python_tool_amount").value(), 7)
        self.app.set_current_viewport_tool(None)
        self.assertIsNone(panel.findChild(QtWidgets.QSpinBox, "python_tool_amount"))

    def test_invalid_tool_name_does_not_replace_the_active_settings_panel(self):
        class ToolWithName(ManipulatorTool):
            def get_name(self):
                if self.name is None:
                    raise ValueError("test name callback failure")
                return self.name

        tool = ToolWithName(DrawManipulator(), "validated_settings_tool")
        registry = core.ToolSettingsViewRegistry
        self.assertTrue(registry.register_tool_settings_view(tool.name, "USD", QtWidgets.QSpinBox))
        self.addCleanup(registry.unregister_tool_settings_view, tool.name, "USD")
        self.app.set_current_viewport_tool(tool)
        tool.name = None
        panel = self.settings_panel()
        control = panel.findChild(QtWidgets.QSpinBox)
        self.assertIsNotNone(control)
        self.app.set_current_viewport_tool(ToolWithName(DrawManipulator(), None))
        self.assertIs(self.app.get_current_viewport_tool(), tool)
        self.assertIs(panel.findChild(QtWidgets.QSpinBox), control)

    def test_settings_factory_failure_does_not_break_tool_switch(self):
        registry = core.ToolSettingsViewRegistry

        def factory():
            raise ValueError("test settings factory failure")

        registry.register_tool_settings_view("failing_settings_tool", "USD", factory)
        self.addCleanup(registry.unregister_tool_settings_view, "failing_settings_tool", "USD")
        self.app.set_current_viewport_tool(
            ManipulatorTool(DrawManipulator(), "failing_settings_tool")
        )
        panel = self.settings_panel()
        self.assertIsNone(registry.create_tool_settings_widget("failing_settings_tool", "USD"))
        self.app.set_current_viewport_tool(None)
        self.assertTrue(panel.findChildren(QtWidgets.QLabel))

    def test_invalid_settings_factory_return_allows_tool_switch(self):
        registry = core.ToolSettingsViewRegistry
        name = "invalid_settings_tool"
        result = 123
        self.assertTrue(registry.register_tool_settings_view(name, "USD", lambda: result))
        self.addCleanup(registry.unregister_tool_settings_view, name, "USD")
        panel = self.settings_panel()
        tool = ManipulatorTool(DrawManipulator(), name)
        self.assertIsNone(registry.create_tool_settings_widget(name, "USD"))
        self.app.set_current_viewport_tool(tool)
        self.assertTrue(panel.findChildren(QtWidgets.QLabel))
        self.app.set_current_viewport_tool(None)
        result = QtWidgets.QSpinBox()
        self.app.set_current_viewport_tool(tool)
        self.assertIs(panel.findChild(QtWidgets.QSpinBox), result)

    def test_move_and_scale_drag_use_the_input_viewport_after_another_viewport_draws(self):
        self.app.get_settings().set_double("viewport.manipulators.global_scale", 1)
        other_viewport = core.ViewportWidget()
        self.addCleanup(other_viewport.deleteLater)
        self.addCleanup(other_viewport.close)
        other_view = other_viewport.get_viewport_view()
        other_view.get_widget().setFixedSize(VIEWPORT_SIZE, VIEWPORT_SIZE)
        other_viewport.show()
        camera = UsdGeom.Camera.Define(self.stage, "/ClippedCamera")
        camera.SetFromCamera(self.view.get_camera())
        # The second viewport clips the origin, where the first viewport's handle is picked.
        camera.GetClippingRangeAttr().Set(Gf.Vec2f(100, 200))
        other_view.look_through(camera.GetPath())

        move = core.ViewportMoveManipulator()
        move.set_gizmo_matrix(Gf.Matrix4d(1))
        scale = core.ViewportScaleManipulator()
        data = scale.GizmoData()
        data.gizmo_matrix = Gf.Matrix4d(1)
        data.scale = Gf.Vec3d(1)
        scale.set_gizmo_data(data)
        start, end = (245, 200), (275, 200)
        for manipulator, expected in ((move, (0.75, 0, 0)), (scale, (1.5, 1, 1))):
            with self.subTest(manipulator=type(manipulator).__name__):
                tool = ManipulatorTool(manipulator)
                self.app.set_current_viewport_tool(tool)
                self.capture_viewport(self.view, "before_two_viewport_drag.png")
                self.hover(start)
                self.assertFalse(self.view.grab_framebuffer().isNull())
                self.mouse(
                    QtCore.QEvent.MouseButtonPress,
                    start,
                    QtCore.Qt.LeftButton,
                    QtCore.Qt.LeftButton,
                )
                try:
                    self.assertTrue(tool.was_picked)
                    self.assertFalse(other_view.grab_framebuffer().isNull())
                    self.mouse(QtCore.QEvent.MouseMove, end, buttons=QtCore.Qt.LeftButton)
                    self.assertIsNotNone(tool.last_delta)
                    self.assertTrue(
                        Gf.IsClose(Gf.Vec3d(tool.last_delta), Gf.Vec3d(*expected), 1e-5),
                        str(tool.last_delta),
                    )
                finally:
                    self.mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton)
                self.assertFalse(manipulator.is_picked())

    def test_ready_manipulators_are_reusable_by_python_tools(self):
        for kind, start, end in (
            ("Move", (245, 200), (275, 200)),
            ("Scale", (245, 200), (275, 200)),
            ("Rotate", (242, 158), (260, 200)),
        ):
            with self.subTest(kind=kind):
                manipulator = getattr(core, "Viewport" + kind + "Manipulator")()
                if kind == "Move":
                    manipulator.set_gizmo_matrix(Gf.Matrix4d(1))
                else:
                    data = manipulator.GizmoData()
                    data.gizmo_matrix = Gf.Matrix4d(1)
                    if kind == "Scale":
                        data.scale = Gf.Vec3d(1)
                    else:
                        data.parent_gizmo_matrix = Gf.Matrix4d(1)
                        data.gizmo_angles = Gf.Vec3f(0)
                        data.rotation_order = UsdGeom.XformCommonAPI.RotationOrderXYZ
                    manipulator.set_gizmo_data(data)
                tool = ManipulatorTool(manipulator)
                self.app.set_current_viewport_tool(tool)
                self.capture_viewport(self.view, kind + "_gizmo.png")
                self.drag(start, end)
                self.assertTrue(tool.was_picked)
                self.assertIsNotNone(tool.last_delta)
                if kind == "Move":
                    self.assertGreater(tool.last_delta[0], 0)
                    self.assertAlmostEqual(tool.last_delta[1], 0)
                elif kind == "Scale":
                    self.assertGreater(tool.last_delta[0], 1)
                else:
                    self.assertGreater(abs(tool.last_delta.GetAngle()), 1)
                self.assertFalse(manipulator.is_picked())

    def test_ready_manipulator_axis_plane_and_free_picking(self):
        for kind in ("Move", "Scale", "Rotate"):
            cases = ROTATE_HANDLES if kind == "Rotate" else TRANSLATE_SCALE_HANDLES
            for handle, plane, start, end in cases:
                with self.subTest(kind=kind, handle=handle):
                    self.app.set_current_viewport_tool(None)
                    self.set_camera_plane(plane, tilt=kind == "Rotate" and len(handle) == 1)
                    manipulator = getattr(core, "Viewport" + kind + "Manipulator")()
                    if kind == "Move":
                        manipulator.set_gizmo_matrix(Gf.Matrix4d(1))
                    else:
                        data = manipulator.GizmoData()
                        data.gizmo_matrix = Gf.Matrix4d(1)
                        if kind == "Scale":
                            data.scale = Gf.Vec3d(1)
                        else:
                            data.parent_gizmo_matrix = Gf.Matrix4d(1)
                            data.gizmo_angles = Gf.Vec3f(0)
                            data.rotation_order = UsdGeom.XformCommonAPI.RotationOrderXYZ
                        manipulator.set_gizmo_data(data)
                    tool = ManipulatorTool(manipulator)
                    self.app.set_current_viewport_tool(tool)
                    self.capture_viewport(self.view, kind + "_" + handle + ".png")
                    self.hover(start)
                    self.mouse(
                        QtCore.QEvent.MouseButtonPress,
                        start,
                        QtCore.Qt.LeftButton,
                        QtCore.Qt.LeftButton,
                    )
                    try:
                        self.assertTrue(manipulator.is_picked())
                        mode = getattr(manipulator, "get_" + kind.lower() + "_mode")()
                        enum = getattr(manipulator, kind + "Mode")
                        self.assertEqual(mode, getattr(enum, handle))
                        self.mouse(QtCore.QEvent.MouseMove, end, buttons=QtCore.Qt.LeftButton)
                        delta = manipulator.get_delta()
                        if kind == "Rotate":
                            self.assertGreater(abs(delta.GetAngle()), 1)
                            if handle != "XYZ":
                                axis = "Z" if handle == "VIEW" else handle
                                expected = getattr(Gf.Vec3d, axis + "Axis")()
                                self.assertAlmostEqual(
                                    abs(Gf.Dot(delta.GetAxis(), expected)), 1, places=5
                                )
                        else:
                            for index, axis in enumerate("XYZ"):
                                if axis in handle and not (
                                    kind == "Move" and handle == "XYZ" and axis == "Z"
                                ):
                                    self.assertGreater(delta[index], 1 if kind == "Scale" else 0)
                                else:
                                    self.assertAlmostEqual(
                                        delta[index], 1 if kind == "Scale" else 0, places=5
                                    )
                    finally:
                        self.mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton)
                    self.assertFalse(manipulator.is_picked())

    def test_key_dispatch_and_stage_close_release_tool(self):
        tool = ManipulatorTool(DrawManipulator())
        reference = weakref.ref(tool)
        self.app.set_current_viewport_tool(tool)
        self.assertEqual(core.IViewportToolContext.get_cursor(tool).shape(), QtCore.Qt.CrossCursor)
        for event_type in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                self.widget, QtGui.QKeyEvent(event_type, QtCore.Qt.Key_A, QtCore.Qt.NoModifier)
            )
        self.assertEqual(tool.keys, [("press", QtCore.Qt.Key_A), ("release", QtCore.Qt.Key_A)])
        self.session.close_stage(self.stage)
        self.app.set_current_viewport_tool(None)
        del tool
        gc.collect()
        self.assertIsNone(reference())

    def test_drawing_primitives_and_style_controls(self):
        class PrimitivesTool(core.IViewportToolContext):
            def get_name(self):
                return "python_primitives_tool"

            def draw(self, view, manager):
                manager.begin_drawable()
                manager.set_color(Gf.Vec3f(1, 0, 0))
                manager.set_line_width(3)
                manager.set_prim_type(manager.PrimitiveType.Lines)
                manager.line(Gf.Vec3f(-0.9, 0, 0), Gf.Vec3f(-0.5, 0, 0))
                manager.end_drawable()
                manager.begin_drawable()
                manager.set_color(Gf.Vec4f(0, 1, 0, 1))
                manager.set_point_size(9)
                manager.mesh(manager.PrimitiveType.Points, [Gf.Vec3f(-0.7, 0.7, 0)])
                manager.end_drawable()
                manager.begin_drawable()
                manager.set_color(Gf.Vec3f(0, 0, 1))
                manager.set_mvp_matrix(Gf.Matrix4f(1))
                manager.set_prim_type(manager.PrimitiveType.TriangleFan)
                manager.arc(
                    Gf.Vec3f(0.5, 0.5, 0),
                    Gf.Vec3f.XAxis(),
                    Gf.Vec3f.YAxis(),
                    Gf.Vec3f.ZAxis(),
                    0.25,
                )
                manager.end_drawable()
                manager.begin_drawable()
                manager.set_color(Gf.Vec3f(1, 0, 1))
                manager.cone(Gf.Vec3f(-0.65, -0.65, 0), Gf.Vec3f.YAxis(), 0.15, 0.35)
                manager.end_drawable()
                manager.begin_drawable()
                manager.set_paint_style(manager.PaintStyle.STIPPLED)
                manager.set_color(Gf.Vec3f(1))
                manager.mesh(
                    manager.PrimitiveType.LinesLoop,
                    [Gf.Vec3f(0.4, -0.4, 0), Gf.Vec3f(0.8, -0.4, 0), Gf.Vec3f(0.8, -0.8, 0)],
                )
                manager.end_drawable()

        self.app.set_current_viewport_tool(PrimitivesTool())
        image = self.capture_viewport(
            self.view, "drawing_primitives.png", lambda image: image.getpixel(60, 60)[1] > 0.9
        )
        self.assertGreater(image.getpixel(60, 200)[0], 0.9)
        self.assertGreater(image.getpixel(70, 310)[0], 0.9)
        self.assertGreater(image.getpixel(70, 310)[2], 0.9)
