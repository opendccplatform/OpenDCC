# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

from functools import partial

from Qt import QtCore, QtWidgets
from pxr import Gf, UsdGeom, Vt
import opendcc.core as core
from common_tool_settings import MoveAxisOrientation, MoveSnapMode
from image_utils import PIXEL_TOLERANCE
from tool_utils import ROTATE_HANDLES, TRANSLATE_SCALE_HANDLES, ToolViewportTestCase
from viewport_utils import project_to_viewport

ROTATE_RING_COLORS = {
    "X": (1, 0, 0),
    "Y": (0, 1, 0),
    "Z": (0, 0, 1),
    "VIEW": (100 / 255, 220 / 255, 1),
}
ROTATE_RING_HOVER_COLOR = (1, 0.75, 0.5)
ROTATE_PICK_SAMPLE_RADIUS = 6
ROTATE_TRACKBALL_FILL_SAMPLE = (230, 170)
EMPTY_VIEWPORT_POSITION = (20, 20)


def matches_color(image, x, y, color):
    return all(
        abs(value - expected) <= PIXEL_TOLERANCE
        for value, expected in zip(image.getpixel(x, y), color)
    )


class TestCommonToolsGui(ToolViewportTestCase):
    def setUp(self):
        super().setUp()
        settings = self.app.get_settings()
        settings.set_int("viewport.move_tool.axis_orientation", MoveAxisOrientation.WORLD)
        settings.set_int("viewport.move_tool.snap_mode", MoveSnapMode.OFF)
        settings.set_double("viewport.move_tool.step", 1)
        settings.set_int(
            "viewport.rotate_tool.orientation",
            int(core.ViewportRotateManipulator.Orientation.WORLD),
        )
        settings.set_bool("viewport.rotate_tool.step_mode", False)
        settings.set_int(
            "viewport.scale_tool.step_mode", int(core.ViewportScaleManipulator.StepMode.OFF)
        )
        settings.set_double("viewport.manipulators.global_scale", 1)

    def matrix(self, prim):
        return UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(self.app.get_current_time())

    def check_drag_undo(self, prim, start, end, *, hover=None):
        stack = self.app.get_undo_stack()
        stack.clear()
        before = self.stage.GetRootLayer().ExportToString()
        self.drag(start, end, hover=hover)
        after = self.stage.GetRootLayer().ExportToString()
        self.assertNotEqual(before, after, "Drag did not author USD")
        self.assertEqual(stack.get_size(), 1)
        stack.undo()
        self.assertEqual(self.stage.GetRootLayer().ExportToString(), before)
        stack.redo()
        self.assertEqual(self.stage.GetRootLayer().ExportToString(), after)
        return self.matrix(prim)

    def test_all_tools_register_and_empty_selection_drags_do_not_edit_usd(self):
        for name in ("select_tool", "move_tool", "rotate_tool", "scale_tool", "render_region_tool"):
            with self.subTest(tool=name):
                tool = self.activate(name)
                self.assertEqual(tool.get_name(), name)
                before = self.stage.GetRootLayer().ExportToString()
                self.drag((30, 30), (50, 50))
                self.assertEqual(self.stage.GetRootLayer().ExportToString(), before)
                self.app.set_current_viewport_tool(None)

    def test_select_tool_click_and_marquee(self):
        left = self.add_cube("/Left", (-2, 0, 0))
        right = self.add_cube("/Right", (2, 0, 0))
        self.activate("select_tool")
        position = tuple(project_to_viewport(self.view, (-2, 0, 0)))
        self.capture_viewport(
            self.view,
            "selection_ready.png",
            lambda image: list(
                self.view.pick_single_prim(
                    Gf.Vec2f(*position), int(core.MergeFlags.FULL_SELECTION)
                ).get_fully_selected_paths()
            )
            == [left.GetPath()],
        )
        self.drag(position, position)
        self.assertEqual(self.app.get_prim_selection(), [left.GetPath()])
        self.capture_viewport(
            self.view,
            "marquee_ready.png",
            lambda image: set(
                self.view.pick_multiple_prims(
                    Gf.Vec2f(95, 170), Gf.Vec2f(305, 230), int(core.MergeFlags.FULL_SELECTION)
                ).get_fully_selected_paths()
            )
            == {left.GetPath(), right.GetPath()},
        )
        self.drag((95, 170), (305, 230))
        self.assertEqual(set(self.app.get_prim_selection()), {left.GetPath(), right.GetPath()})
        self.drag((20, 20), (20, 20))
        self.assertEqual(self.app.get_prim_selection(), [])

    def test_move_axis_plane_and_free_handles(self):
        cube = self.add_cube()
        self.select("/Cube")
        for start, end, expected in (
            ((245, 200), (275, 200), (0.75, 0, 0)),
            ((218, 182), (238, 162), (0.5, 0.5, 0)),
            ((200, 200), (220, 180), (0.5, 0.5, 0)),
        ):
            with self.subTest(handle=start):
                UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(0))
                self.activate("move_tool")
                result = self.check_drag_undo(cube, start, end).ExtractTranslation()
                self.assertTrue(Gf.IsClose(result, Gf.Vec3d(*expected), 1e-4), str(result))

    def test_rotate_and_scale_handles(self):
        cube = self.add_cube()
        self.select("/Cube")
        self.activate("rotate_tool")
        result = self.check_drag_undo(cube, (242, 158), (260, 200))
        self.assertFalse(Gf.IsClose(result.TransformDir(Gf.Vec3d.XAxis()), Gf.Vec3d.XAxis(), 1e-3))
        self.activate("scale_tool")
        result = self.check_drag_undo(cube, (245, 200), (275, 200))
        self.assertGreater(result.TransformDir(Gf.Vec3d.XAxis()).GetLength(), 1)

    def test_every_move_and_scale_axis_plane_and_free_handle(self):
        cube = self.add_cube()
        self.select("/Cube")
        api = UsdGeom.XformCommonAPI(cube)
        for kind in ("move", "scale"):
            for handle, plane, start, end in TRANSLATE_SCALE_HANDLES:
                with self.subTest(tool=kind, handle=handle):
                    self.app.set_current_viewport_tool(None)
                    api.SetTranslate(Gf.Vec3d(0))
                    api.SetScale(Gf.Vec3f(1))
                    self.set_camera_plane(plane)
                    self.activate(kind + "_tool")
                    result = self.check_drag_undo(cube, start, end)
                    if kind == "move":
                        expected = {
                            "X": (0.75, 0, 0),
                            "Y": (0, 0.75, 0),
                            "Z": (0, 0, 0.75),
                            "XY": (0.5, 0.5, 0),
                            "XZ": (0.5, 0, 0.5),
                            "YZ": (0, 0.5, 0.5),
                            "XYZ": (0.5, 0.5, 0),
                        }[handle]
                        self.assertTrue(
                            Gf.IsClose(
                                result, Gf.Matrix4d().SetTranslate(Gf.Vec3d(*expected)), 1e-4
                            ),
                            str(result),
                        )
                    else:
                        factors = [
                            result.TransformDir(getattr(Gf.Vec3d, axis + "Axis")()).GetLength()
                            for axis in "XYZ"
                        ]
                        for index, axis in enumerate("XYZ"):
                            if axis in handle:
                                self.assertGreater(factors[index], 1)
                            else:
                                self.assertAlmostEqual(factors[index], 1, places=5)
                        if len(handle) > 1:
                            changed = [
                                factors[index] for index, axis in enumerate("XYZ") if axis in handle
                            ]
                            for factor in changed:
                                self.assertAlmostEqual(factor, changed[0], places=5)
                        self.assertTrue(
                            Gf.IsClose(result, Gf.Matrix4d().SetScale(Gf.Vec3d(*factors)), 1e-5),
                            str(result),
                        )

    def wait_for_rotate_pick(self, handle, position):
        def update_pick(point):
            self.mouse(QtCore.QEvent.MouseMove, point)
            # Readback is one frame behind, and the hover color is drawn before readback.
            self.view.grab_framebuffer()
            self.view.grab_framebuffer()

        neutral = self.capture_viewport(
            self.view,
            f"{handle}_unhovered.png",
            before_capture=partial(update_pick, EMPTY_VIEWPORT_POSITION),
        )
        if handle == "XYZ":
            x, y = ROTATE_TRACKBALL_FILL_SAMPLE
            background = neutral.getpixel(x, y)[:3]

            def picked(image):
                return all(
                    value > base + PIXEL_TOLERANCE
                    for value, base in zip(image.getpixel(x, y), background)
                )

        else:
            x, y = position
            radius = ROTATE_PICK_SAMPLE_RADIUS
            ring_color = ROTATE_RING_COLORS[handle]
            ring_pixels = [
                (px, py)
                for py in range(y - radius, y + radius + 1)
                for px in range(x - radius, x + radius + 1)
                if matches_color(neutral, px, py, ring_color)
            ]
            self.assertTrue(ring_pixels, f"Rotate ring {handle} is missing near {position}")

            def picked(image):
                return any(
                    matches_color(image, px, py, ROTATE_RING_HOVER_COLOR) for px, py in ring_pixels
                )

        self.capture_viewport(
            self.view, f"{handle}_hover.png", picked, before_capture=partial(update_pick, position)
        )

    def test_every_rotate_axis_view_and_trackball_handle(self):
        cube = self.add_cube()
        for handle, plane, start, end in ROTATE_HANDLES:
            with self.subTest(handle=handle):
                self.app.set_current_viewport_tool(None)
                UsdGeom.XformCommonAPI(cube).SetRotate(Gf.Vec3f(0))
                self.select("/Cube")
                self.set_camera_plane(plane, tilt=len(handle) == 1)
                self.activate("rotate_tool")
                result = self.check_drag_undo(
                    cube, start, end, hover=partial(self.wait_for_rotate_pick, handle)
                )
                rotation = result.ExtractRotation()
                self.assertGreater(abs(rotation.GetAngle()), 1)
                if handle != "XYZ":
                    axis = "Z" if handle == "VIEW" else handle
                    expected = getattr(Gf.Vec3d, axis + "Axis")()
                    self.assertAlmostEqual(abs(Gf.Dot(rotation.GetAxis(), expected)), 1, places=5)
                    self.assertTrue(Gf.IsClose(result.TransformDir(expected), expected, 1e-5))
                self.assertTrue(Gf.IsClose(result.ExtractTranslation(), Gf.Vec3d(0), 1e-5))
                for axis in (Gf.Vec3d.XAxis(), Gf.Vec3d.YAxis(), Gf.Vec3d.ZAxis()):
                    self.assertAlmostEqual(result.TransformDir(axis).GetLength(), 1, places=5)

    def test_move_two_selected_prims(self):
        left = self.add_cube("/Left", (-1, 0, 0))
        right = self.add_cube("/Right", (1, 0, 0))
        self.select("/Left", "/Right")
        self.activate("move_tool")
        self.check_drag_undo(left, (245, 200), (265, 200))
        self.assertTrue(
            Gf.IsClose(self.matrix(left).ExtractTranslation(), Gf.Vec3d(-0.5, 0, 0), 1e-4)
        )
        self.assertTrue(
            Gf.IsClose(self.matrix(right).ExtractTranslation(), Gf.Vec3d(1.5, 0, 0), 1e-4)
        )

    def test_settings_panels_orientations_steps_and_pivot_reset(self):
        cube = self.add_cube()
        self.select("/Cube")
        for name in ("move_tool", "rotate_tool", "scale_tool", "select_tool"):
            with self.subTest(tool=name):
                self.activate(name)
                panel = self.settings_panel()
                self.assertGreater(len(panel.findChildren(QtWidgets.QWidget)), 1)
                if name in ("move_tool", "rotate_tool"):
                    orientation = self.combo(panel, "Object")
                    key = (
                        "viewport.move_tool.axis_orientation"
                        if name == "move_tool"
                        else "viewport.rotate_tool.orientation"
                    )
                    for index in range(orientation.count()):
                        self.set_combo(orientation, index)
                        self.assertEqual(self.app.get_settings().get_int(key), index)
                elif name == "scale_tool":
                    steps = self.combo(panel, "Off")
                    for index in range(steps.count()):
                        self.set_combo(steps, index)
                        self.assertEqual(
                            self.app.get_settings().get_int("viewport.scale_tool.step_mode"), index
                        )
                if name != "select_tool":
                    edit = self.button(panel, "Edit Pivot")
                    edit.click()
                    before = self.matrix(cube)
                    self.drag((245, 200), (265, 200))
                    self.assertTrue(Gf.IsClose(self.matrix(cube), before, 1e-5))
                    self.button(panel, "Reset").click()
                    vectors = UsdGeom.XformCommonAPI(cube).GetXformVectors(
                        self.app.get_current_time()
                    )
                    self.assertTrue(Gf.IsClose(vectors[3], Gf.Vec3f(0), 1e-5))
                    edit.click()

    def test_all_move_snap_modes_and_missing_targets(self):
        cube = self.add_cube()
        self.select("/Cube")
        for mode in MoveSnapMode:
            with self.subTest(mode=mode):
                UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(0))
                self.activate("move_tool")
                panel = self.settings_panel()
                snap = self.combo(panel, "Off")
                self.assertEqual(snap.count(), len(MoveSnapMode))
                self.set_combo(snap, mode)
                self.assertEqual(
                    self.app.get_settings().get_int("viewport.move_tool.snap_mode"), mode
                )
                result = self.check_drag_undo(cube, (245, 200), (275, 200)).ExtractTranslation()
                expected = 1 if mode in (MoveSnapMode.RELATIVE, MoveSnapMode.ABSOLUTE) else 0.75
                self.assertTrue(Gf.IsClose(result, Gf.Vec3d(expected, 0, 0), 1e-4), str(result))
        self.app.get_settings().set_bool("viewport.grid.enable", True)
        self.app.get_settings().set_double("viewport.grid.min_step", 1)
        UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(0))
        self.app.get_settings().set_int("viewport.move_tool.snap_mode", MoveSnapMode.GRID)
        self.activate("move_tool")
        self.assertAlmostEqual(
            self.check_drag_undo(cube, (245, 200), (275, 200)).ExtractTranslation()[0], 1, places=4
        )

    def test_mesh_snap_modes_find_unselected_geometry(self):
        cube = self.add_cube()
        target = UsdGeom.Mesh.Define(self.stage, "/Target")
        target.CreatePointsAttr(
            Vt.Vec3fArray([(1.5, -0.5, 0), (2.5, -0.5, 0), (2.5, 0.5, 0), (1.5, 0.5, 0)])
        )
        target.CreateFaceVertexCountsAttr([4])
        target.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
        target.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        self.select("/Cube")
        for mode, end, expected in (
            (MoveSnapMode.VERTEX, (300, 180), (2.5, 0, 0)),
            (MoveSnapMode.EDGE, (280, 180), (2, 0, 0)),
            (MoveSnapMode.EDGE_CENTER, (280, 180), (2, 0, 0)),
            (MoveSnapMode.FACE_CENTER, (280, 200), (2, 0, 0)),
            (MoveSnapMode.OBJECT_SURFACE, (285, 195), (2.125, 0, 0)),
        ):
            with self.subTest(mode=mode):
                UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(0))
                self.app.get_settings().set_int("viewport.move_tool.snap_mode", mode)
                self.activate("move_tool")
                result = self.check_drag_undo(cube, (245, 200), end).ExtractTranslation()
                self.assertTrue(Gf.IsClose(result, Gf.Vec3d(*expected), 0.03), str(result))

    def test_render_region_create_move_resize_and_disable(self):
        actions = [
            action
            for action in self.viewport.get_toolbar().actions()
            if action.text() == "Render Region"
        ]
        self.assertEqual(len(actions), 1)
        action = actions[0]
        action.trigger()
        self.assertTrue(action.isChecked())
        self.assertEqual(self.app.get_current_viewport_tool().get_name(), "render_region_tool")
        self.drag((100, 100), (300, 300))
        crop = self.view.get_crop_region()
        self.assertTrue(crop.IsValid())
        self.assertGreater(crop.GetWidth(), 150)
        self.drag((200, 100), (220, 120))
        moved = self.view.get_crop_region()
        self.assertNotEqual(moved, crop)
        self.drag((moved.GetMax()[0], moved.GetMax()[1]), (330, 330))
        resized = self.view.get_crop_region()
        self.assertNotEqual(resized, moved)
        self.activate("select_tool")
        self.assertEqual(self.view.get_crop_region(), resized)
        self.capture_viewport(self.view, "retained_region_border.png")
        action.trigger()
        self.capture_viewport(self.view, "disabled_region.png")
        self.assertFalse(self.view.get_crop_region().IsValid())
        self.assertEqual(self.app.get_current_viewport_tool().get_name(), "select_tool")

    def test_tool_switch_and_stage_close_after_unpicked_drag(self):
        self.add_cube()
        self.select("/Cube")
        for name in ("move_tool", "rotate_tool", "scale_tool"):
            self.activate(name)
            before = self.stage.GetRootLayer().ExportToString()
            self.drag((30, 30), (40, 40))
            self.assertEqual(self.stage.GetRootLayer().ExportToString(), before)
            self.select("/Cube")
        self.session.close_stage(self.stage)
        self.app.set_current_viewport_tool(None)

    def test_select_tool_component_picking(self):
        mesh = UsdGeom.Mesh.Define(self.stage, "/Quad")
        mesh.CreatePointsAttr(Vt.Vec3fArray([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]))
        mesh.CreateFaceVertexCountsAttr([4])
        mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        self.activate("select_tool")
        for mode, field, position, expected in (
            (core.Application.SelectionMode.POINTS, "point_indices", (-1, -1, 0), [0]),
            (core.Application.SelectionMode.EDGES, "edge_indices", (0, -1, 0), None),
            (core.Application.SelectionMode.FACES, "element_indices", (0, 0, 0), [0]),
        ):
            with self.subTest(mode=mode):
                self.select("/Quad")
                self.app.set_selection_mode(mode)
                for action in self.viewport.get_toolbar().actions():
                    if action.objectName() == "viewport_set_wireframe_draw_mode":
                        action.setChecked(mode != core.Application.SelectionMode.FACES)
                self.capture_viewport(self.view, "component_pick.png")
                point = tuple(project_to_viewport(self.view, position))
                self.drag(point, point)
                indices = list(getattr(self.app.get_selection()[mesh.GetPath()], field))
                self.assertTrue(indices)
                if expected is not None:
                    self.assertEqual(indices, expected)

    def test_move_object_and_world_orientations_constrain_different_axes(self):
        cube = self.add_cube()
        UsdGeom.XformCommonAPI(cube).SetRotate(Gf.Vec3f(0, 0, 90))
        self.select("/Cube")
        for orientation, start, end, expected in (
            (MoveAxisOrientation.OBJECT, (200, 155), (200, 135), (0, 0.5, 0)),
            (MoveAxisOrientation.WORLD, (245, 200), (265, 200), (0.5, 0, 0)),
        ):
            with self.subTest(orientation=orientation):
                UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(0))
                self.app.get_settings().set_int("viewport.move_tool.axis_orientation", orientation)
                self.activate("move_tool")
                result = self.check_drag_undo(cube, start, end).ExtractTranslation()
                self.assertTrue(Gf.IsClose(result, Gf.Vec3d(*expected), 1e-4), str(result))

    def test_rotate_orientations_and_step_snapping(self):
        cube = self.add_cube()
        self.select("/Cube")
        settings = self.app.get_settings()
        settings.set_bool("viewport.rotate_tool.step_mode", True)
        step_degrees = 15
        settings.set_double("viewport.rotate_tool.step", step_degrees)
        orientation_type = core.ViewportRotateManipulator.Orientation
        for orientation in (
            orientation_type.OBJECT,
            orientation_type.WORLD,
            orientation_type.GIMBAL,
        ):
            with self.subTest(orientation=orientation):
                UsdGeom.XformCommonAPI(cube).SetRotate(Gf.Vec3f(0))
                settings.set_int("viewport.rotate_tool.orientation", int(orientation))
                self.activate("rotate_tool")
                result = self.check_drag_undo(cube, (242, 158), (260, 200))
                angle = abs(result.ExtractRotation().GetAngle())
                self.assertGreater(angle, 1)
                steps = angle / step_degrees
                self.assertAlmostEqual(steps, round(steps), places=4)

    def test_scale_relative_and_absolute_step_snapping(self):
        cube = self.add_cube()
        self.select("/Cube")
        settings = self.app.get_settings()
        step = 0.5
        settings.set_double("viewport.scale_tool.step", step)
        step_mode = core.ViewportScaleManipulator.StepMode
        for mode in (step_mode.RELATIVE_MODE, step_mode.ABSOLUTE_MODE):
            with self.subTest(mode=mode):
                UsdGeom.XformCommonAPI(cube).SetScale(Gf.Vec3f(1))
                settings.set_int("viewport.scale_tool.step_mode", int(mode))
                self.activate("scale_tool")
                result = self.check_drag_undo(cube, (245, 200), (273, 200))
                factor = result.TransformDir(Gf.Vec3d.XAxis()).GetLength()
                self.assertGreater(factor, 1)
                steps = factor / step
                self.assertAlmostEqual(steps, round(steps), places=4)
