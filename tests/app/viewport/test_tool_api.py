# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

import gc
import unittest
import weakref

from Qt import QtCore, QtGui
from pxr import Gf, UsdGeom
import opendcc.core as core


class PythonTool(core.IViewportToolContext):
    def __init__(self, name="python_test_tool"):
        super().__init__()
        self.name = name
        self.calls = []

    def get_name(self):
        return self.name

    def on_mouse_press(self, event, view, manager):
        self.calls.append(("press", event.x(), event.y()))
        return True

    def on_mouse_move(self, event, view, manager):
        self.calls.append(("move", event.x(), event.y()))
        return True

    def on_mouse_release(self, event, view, manager):
        self.calls.append(("release", event.x(), event.y()))
        return True

    def on_mouse_double_click(self, event, view, manager):
        self.calls.append(("double", event.x(), event.y()))
        return True

    def on_key_press(self, event, view, manager):
        self.calls.append(("key_press", event.key()))
        return True

    def on_key_release(self, event, view, manager):
        self.calls.append(("key_release", event.key()))
        return True

    def draw(self, view, manager):
        self.calls.append(("draw",))

    def get_cursor(self):
        return QtGui.QCursor(QtCore.Qt.CrossCursor)


class TestToolApi(unittest.TestCase):
    def setUp(self):
        self.app = core.Application.instance()
        self.addCleanup(self.app.set_current_viewport_tool, None)

    def event(self):
        return core.ViewportMouseEvent(
            12,
            34,
            QtCore.QPoint(56, 78),
            QtCore.Qt.LeftButton,
            QtCore.Qt.LeftButton,
            QtCore.Qt.ShiftModifier,
        )

    def test_native_virtual_dispatch(self):
        tool = PythonTool()
        event = self.event()
        self.assertEqual(event.global_pos(), QtCore.QPoint(56, 78))
        self.assertEqual(event.button(), QtCore.Qt.LeftButton)
        self.assertEqual(event.buttons(), QtCore.Qt.LeftButton)
        self.assertEqual(event.modifiers(), QtCore.Qt.ShiftModifier)
        for name in ("press", "move", "release", "double_click"):
            self.assertTrue(
                getattr(core.IViewportToolContext, "on_mouse_" + name)(tool, event, None, None)
            )
        for name, event_type in (
            ("press", QtCore.QEvent.KeyPress),
            ("release", QtCore.QEvent.KeyRelease),
        ):
            key = QtGui.QKeyEvent(event_type, QtCore.Qt.Key_A, QtCore.Qt.NoModifier)
            self.assertTrue(
                getattr(core.IViewportToolContext, "on_key_" + name)(tool, key, None, None)
            )
        core.IViewportToolContext.draw(tool, None, None)
        self.assertEqual(core.IViewportToolContext.get_name(tool), tool.name)
        self.assertEqual(
            [call[0] for call in tool.calls],
            ["press", "move", "release", "double", "key_press", "key_release", "draw"],
        )

    def test_mouse_event_qt_flags_round_trip(self):
        buttons = QtCore.Qt.LeftButton | QtCore.Qt.RightButton
        modifiers = QtCore.Qt.ShiftModifier | QtCore.Qt.ControlModifier
        event = core.ViewportMouseEvent(
            1, 2, QtCore.QPoint(3, 4), QtCore.Qt.RightButton, buttons, modifiers
        )
        self.assertEqual(event.button(), QtCore.Qt.RightButton)
        self.assertEqual(event.buttons(), buttons)
        self.assertEqual(event.modifiers(), modifiers)
        self.assertIs(type(event.button()), type(QtCore.Qt.RightButton))
        self.assertIs(type(event.buttons()), type(buttons))
        self.assertIs(type(event.modifiers()), type(modifiers))
        empty = core.ViewportMouseEvent(
            0, 0, QtCore.QPoint(), QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier
        )
        self.assertEqual(empty.buttons(), QtCore.Qt.NoButton)
        self.assertEqual(empty.modifiers(), QtCore.Qt.NoModifier)
        numeric = core.ViewportMouseEvent(0, 0, QtCore.QPoint(), 1, 3, 0)
        self.assertEqual(numeric.button(), QtCore.Qt.LeftButton)
        self.assertEqual(numeric.buttons(), buttons)

    def test_mouse_event_rejects_objects_with_a_value_attribute(self):
        class Value:
            value = 1

        with self.assertRaises(TypeError):
            core.ViewportMouseEvent(
                0, 0, QtCore.QPoint(), Value(), QtCore.Qt.NoButton, QtCore.Qt.NoModifier
            )

    def test_default_handlers_and_double_click_fallback(self):
        class MinimalTool(core.IViewportToolContext):
            def get_name(self):
                return "minimal_test_tool"

        tool = MinimalTool()
        event = self.event()
        for name in ("press", "move", "release", "double_click"):
            self.assertFalse(
                getattr(core.IViewportToolContext, "on_mouse_" + name)(tool, event, None, None)
            )
        self.assertIsNone(core.IViewportToolContext.get_cursor(tool))

        class PressTool(MinimalTool):
            def on_mouse_press(self, event, view, manager):
                return True

        self.assertTrue(
            core.IViewportToolContext.on_mouse_double_click(PressTool(), event, None, None)
        )

    def test_callback_exceptions_fall_back_to_native_defaults(self):
        class FailingTool(PythonTool):
            def on_mouse_press(self, *args):
                raise ValueError("test mouse callback failure")

            def draw(self, *args):
                raise ValueError("test draw callback failure")

            def get_cursor(self):
                raise ValueError("test cursor callback failure")

        tool = FailingTool()
        self.assertFalse(core.IViewportToolContext.on_mouse_press(tool, self.event(), None, None))
        self.assertIsNone(core.IViewportToolContext.draw(tool, None, None))
        self.assertIsNone(core.IViewportToolContext.get_cursor(tool))

    def test_invalid_tool_input_returns_false_and_later_callbacks_still_work(self):
        class InvalidInputTool(PythonTool):
            result = object()

            def on_mouse_press(self, *args):
                return self.result

            on_mouse_double_click = on_mouse_press
            on_mouse_move = on_mouse_press
            on_mouse_release = on_mouse_press
            on_key_press = on_mouse_press
            on_key_release = on_mouse_press

        tool = InvalidInputTool()
        mouse = self.event()
        key_press = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_A, QtCore.Qt.NoModifier)
        key_release = QtGui.QKeyEvent(
            QtCore.QEvent.KeyRelease, QtCore.Qt.Key_A, QtCore.Qt.NoModifier
        )
        for method, event in (
            ("on_mouse_press", mouse),
            ("on_mouse_double_click", mouse),
            ("on_mouse_move", mouse),
            ("on_mouse_release", mouse),
            ("on_key_press", key_press),
            ("on_key_release", key_release),
        ):
            with self.subTest(method=method):
                native_callback = getattr(core.IViewportToolContext, method)
                tool.result = object()
                self.assertFalse(native_callback(tool, event, None, None))
                tool.result = True
                self.assertTrue(native_callback(tool, event, None, None))

    def test_invalid_tool_names_are_rejected_by_factory_and_activation(self):
        class RaisingNameTool(PythonTool):
            def get_name(self):
                raise ValueError("test name callback failure")

        registry = core.ViewportToolContextRegistry
        context, name = "PythonFailureContext", "name_validation_tool"
        current = PythonTool("valid_active_tool")
        self.app.set_current_viewport_tool(current)
        self.assertTrue(registry.register_tool_context(context, name, lambda: candidate))
        self.addCleanup(registry.unregister_tool_context, context, name)
        for reason, candidate in (
            ("missing", core.IViewportToolContext()),
            ("raised", RaisingNameTool()),
            ("wrong type", PythonTool(object())),
            ("empty", PythonTool("")),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(core.IViewportToolContext.get_name(candidate), "")
                self.assertIsNone(registry.create_tool_context(context, name))
                self.app.set_current_viewport_tool(candidate)
                self.assertIs(self.app.get_current_viewport_tool(), current)
        candidate = PythonTool(name)
        self.assertIs(registry.create_tool_context(context, name), candidate)
        self.app.set_current_viewport_tool(candidate)
        self.assertIs(self.app.get_current_viewport_tool(), candidate)

    def test_activation_retains_python_instance_and_replacement_releases_it(self):
        tool = PythonTool()
        reference = weakref.ref(tool)
        self.app.set_current_viewport_tool(tool)
        self.assertIs(self.app.get_current_viewport_tool(), tool)
        self.app.set_current_viewport_tool(tool)
        self.assertIs(self.app.get_current_viewport_tool(), tool)
        del tool
        gc.collect()
        self.assertIsNotNone(reference())
        self.app.set_current_viewport_tool(PythonTool("replacement"))
        gc.collect()
        self.assertIsNone(reference())
        replacement = weakref.ref(self.app.get_current_viewport_tool())
        self.app.set_current_viewport_tool(None)
        gc.collect()
        self.assertIsNone(replacement())

    def test_retained_tool_can_be_reactivated_after_switching(self):
        tool = PythonTool()
        for _ in range(3):
            self.app.set_current_viewport_tool(tool)
            self.app.set_current_viewport_tool(None)
            self.assertEqual(core.IViewportToolContext.get_name(tool), tool.name)

    def test_factories_return_original_python_objects_and_report_registration_result(self):
        registry = core.ViewportToolContextRegistry
        context, name = "PythonTestContext", "python_factory_tool"
        tools = []

        def factory():
            tool = PythonTool(name)
            tools.append(tool)
            return tool

        self.assertTrue(registry.register_tool_context(context, name, factory))
        self.addCleanup(registry.unregister_tool_context, context, name)
        self.assertFalse(registry.register_tool_context(context, name, lambda: None))
        first = registry.create_tool_context(context, name)
        second = registry.create_tool_context(context, name)
        self.assertIs(first, tools[0])
        self.assertIs(second, tools[1])
        self.assertIsNot(first, second)
        self.app.set_current_viewport_tool(first)
        self.assertIs(self.app.get_current_viewport_tool(), first)
        self.assertIsNone(registry.create_tool_context("missing_python_context", name))

    def test_tool_registry_rejects_none_factory(self):
        registry = core.ViewportToolContextRegistry
        context, name = "PythonTestContext", "empty_tool_factory"
        self.addCleanup(registry.unregister_tool_context, context, name)
        self.assertFalse(registry.register_tool_context(context, name, None))
        self.assertIsNone(registry.create_tool_context(context, name))
        self.assertTrue(registry.register_tool_context(context, name, lambda: None))
        self.assertIsNone(registry.create_tool_context(context, name))

    def test_tool_settings_registry_rejects_none_factory(self):
        registry = core.ToolSettingsViewRegistry
        context, name = "PythonTestContext", "empty_settings_factory"
        self.addCleanup(registry.unregister_tool_settings_view, name, context)
        self.assertFalse(registry.register_tool_settings_view(name, context, None))
        self.assertIsNone(registry.create_tool_settings_widget(name, context))
        self.assertTrue(registry.register_tool_settings_view(name, context, lambda: None))
        self.assertIsNone(registry.create_tool_settings_widget(name, context))

    def test_factory_exception_returns_none(self):
        registry = core.ViewportToolContextRegistry

        def failing_factory():
            raise ValueError("test tool factory failure")

        registry.register_tool_context("PythonFailureContext", "failing_tool", failing_factory)
        self.addCleanup(registry.unregister_tool_context, "PythonFailureContext", "failing_tool")
        self.assertIsNone(registry.create_tool_context("PythonFailureContext", "failing_tool"))

    def test_factory_invalid_return_is_ignored_and_can_recover(self):
        registry = core.ViewportToolContextRegistry
        context, name = "PythonFailureContext", "invalid_tool"
        result = object()
        self.assertTrue(registry.register_tool_context(context, name, lambda: result))
        self.addCleanup(registry.unregister_tool_context, context, name)
        self.assertIsNone(registry.create_tool_context(context, name))
        result = PythonTool(name)
        self.assertIs(registry.create_tool_context(context, name), result)

    def test_move_manipulator_and_snap_strategy_conversion(self):
        manipulator = core.ViewportMoveManipulator()
        matrix = Gf.Matrix4d(1).SetTranslate(Gf.Vec3d(1, 2, 3))
        manipulator.set_gizmo_matrix(matrix)
        self.assertEqual(manipulator.get_gizmo_matrix(), matrix)
        self.assertEqual(manipulator.get_delta(), Gf.Vec3d(0))
        self.assertEqual(manipulator.get_move_mode(), manipulator.MoveMode.NONE)
        self.assertFalse(manipulator.is_picked())
        for strategy, expected in (
            (core.ViewportRelativeSnapStrategy(1), Gf.Vec3d(1.25)),
            (core.ViewportAbsoluteSnapStrategy(1), Gf.Vec3d(1)),
        ):
            manipulator.set_snap_strategy(strategy)
            self.assertEqual(
                strategy.get_snap_point(Gf.Vec3d(0.25), Gf.Vec3d(0), Gf.Vec3d(1.1)), expected
            )
        manipulator.set_snap_strategy(None)

    def test_rotate_and_scale_gizmo_data(self):
        rotation = core.ViewportRotateManipulator()
        data = rotation.GizmoData()
        data.gizmo_matrix = Gf.Matrix4d(1)
        data.parent_gizmo_matrix = Gf.Matrix4d(1)
        data.gizmo_angles = Gf.Vec3f(0)
        data.rotation_order = UsdGeom.XformCommonAPI.RotationOrderXYZ
        rotation.set_gizmo_data(data)
        self.assertEqual(rotation.get_delta().GetAngle(), 0)
        for orientation in (
            rotation.Orientation.OBJECT,
            rotation.Orientation.WORLD,
            rotation.Orientation.GIMBAL,
        ):
            rotation.set_orientation(orientation)
            self.assertEqual(rotation.get_orientation(), orientation)
        rotation.enable_step_mode(True)
        rotation.set_step(15)
        self.assertTrue(rotation.is_step_mode_enabled())
        self.assertEqual(rotation.get_step(), 15)
        scale = core.ViewportScaleManipulator()
        data = scale.GizmoData()
        data.gizmo_matrix = Gf.Matrix4d(1)
        data.scale = Gf.Vec3d(1)
        scale.set_gizmo_data(data)
        self.assertEqual(scale.get_delta(), Gf.Vec3f(1))
        scale.set_step_mode(scale.StepMode.RELATIVE_MODE)
        self.assertEqual(scale.get_step_mode(), scale.StepMode.RELATIVE_MODE)
        for manipulator in (rotation, scale):
            self.assertTrue(manipulator.is_valid())
            manipulator.set_locked(True)
            self.assertTrue(manipulator.is_locked())
            self.assertFalse(manipulator.is_picked())

    def test_custom_manipulator_dispatches_through_native_interface(self):
        class Manipulator(core.IViewportManipulator):
            def __init__(self):
                super().__init__()
                self.calls = []

            def on_mouse_press(self, *args):
                self.calls.append("press")

            def on_mouse_move(self, *args):
                self.calls.append("move")

            def on_mouse_release(self, *args):
                self.calls.append("release")

            def draw(self, *args):
                self.calls.append("draw")

            def is_picked(self):
                return True

        manipulator = Manipulator()
        for method in ("on_mouse_press", "on_mouse_move", "on_mouse_release"):
            getattr(core.IViewportManipulator, method)(manipulator, self.event(), None, None)
        core.IViewportManipulator.draw(manipulator, None, None)
        self.assertTrue(core.IViewportManipulator.is_picked(manipulator))
        self.assertEqual(manipulator.calls, ["press", "move", "release", "draw"])

    def test_custom_manipulator_callback_errors_have_safe_defaults(self):
        class FailingManipulator(core.IViewportManipulator):
            def on_mouse_press(self, *args):
                raise ValueError("test manipulator press failure")

            on_mouse_move = on_mouse_press
            on_mouse_release = on_mouse_press
            draw = on_mouse_press
            is_picked = on_mouse_press

        manipulator = FailingManipulator()
        for method in ("on_mouse_press", "on_mouse_move", "on_mouse_release"):
            getattr(core.IViewportManipulator, method)(manipulator, self.event(), None, None)
        self.assertIsNone(core.IViewportManipulator.draw(manipulator, None, None))
        self.assertFalse(core.IViewportManipulator.is_picked(manipulator))

    def test_custom_manipulator_missing_override_and_invalid_return_have_safe_defaults(self):
        class IncompleteManipulator(core.IViewportManipulator):
            result = object()

            def is_picked(self):
                return self.result

        manipulator = IncompleteManipulator()
        for method in ("on_mouse_press", "on_mouse_move", "on_mouse_release"):
            with self.subTest(method=method):
                getattr(core.IViewportManipulator, method)(manipulator, self.event(), None, None)
        self.assertIsNone(core.IViewportManipulator.draw(manipulator, None, None))
        self.assertFalse(core.IViewportManipulator.is_picked(manipulator))
        self.assertFalse(core.IViewportManipulator.is_picked(core.IViewportManipulator()))
        manipulator.result = True
        self.assertTrue(core.IViewportManipulator.is_picked(manipulator))
