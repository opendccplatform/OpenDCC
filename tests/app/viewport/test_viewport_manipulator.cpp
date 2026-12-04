// Copyright Contributors to the OpenDCC project
// SPDX-License-Identifier: Apache-2.0

#include "opendcc/app/viewport/viewport_move_manipulator.h"
#include "opendcc/app/viewport/viewport_rotate_manipulator.h"
#include "opendcc/app/viewport/viewport_scale_manipulator.h"
#include <type_traits>

#define DOCTEST_CONFIG_NO_SHORT_MACRO_NAMES
#define DOCTEST_CONFIG_SUPER_FAST_ASSERTS
#define DOCTEST_CONFIG_IMPLEMENTATION_IN_DLL
#include <doctest/doctest.h>

OPENDCC_NAMESPACE_OPEN
PXR_NAMESPACE_USING_DIRECTIVE

DOCTEST_TEST_SUITE("ViewportManipulators")
{
    DOCTEST_TEST_CASE("manipulators and snap strategies support polymorphic destruction")
    {
        static_assert(std::has_virtual_destructor_v<IViewportManipulator>);
        static_assert(std::has_virtual_destructor_v<ViewportSnapStrategy>);
    }
    DOCTEST_TEST_CASE("move placement initializes zero delta and locking")
    {
        ViewportMoveManipulator manipulator;
        GfMatrix4d matrix(1);
        matrix.SetTranslate(GfVec3d(2, -3, 5));
        manipulator.set_gizmo_matrix(matrix);
        DOCTEST_CHECK(manipulator.get_gizmo_matrix() == matrix);
        DOCTEST_CHECK(manipulator.get_delta() == GfVec3d(0));
        DOCTEST_CHECK(manipulator.is_valid());
        DOCTEST_CHECK_FALSE(manipulator.is_picked());
        manipulator.set_locked(true);
        DOCTEST_CHECK(manipulator.is_locked());
        manipulator.set_locked(false);
        DOCTEST_CHECK_FALSE(manipulator.is_locked());
        manipulator.set_gizmo_matrix(GfMatrix4d(0.0));
        DOCTEST_CHECK_FALSE(manipulator.is_valid());
    }
    DOCTEST_TEST_CASE("rotation configuration and step normalization")
    {
        ViewportRotateManipulator manipulator;
        ViewportRotateManipulator::GizmoData data { GfMatrix4d(1), GfMatrix4d(1), GfVec3f(0), UsdGeomXformCommonAPI::RotationOrderXYZ };
        manipulator.set_gizmo_data(data);
        DOCTEST_CHECK(manipulator.is_valid());
        DOCTEST_CHECK(manipulator.get_delta().GetAngle() == 0);
        for (auto orientation : { ViewportRotateManipulator::Orientation::OBJECT, ViewportRotateManipulator::Orientation::WORLD,
                                  ViewportRotateManipulator::Orientation::GIMBAL })
        {
            manipulator.set_orientation(orientation);
            DOCTEST_CHECK(manipulator.get_orientation() == orientation);
        }
        manipulator.set_locked(true);
        manipulator.set_gizmo_locked(true);
        DOCTEST_CHECK(manipulator.is_locked());
        DOCTEST_CHECK(manipulator.is_gizmo_locked());
        manipulator.enable_step_mode(true);
        DOCTEST_CHECK(manipulator.is_step_mode_enabled());
        manipulator.set_step(-15);
        DOCTEST_CHECK(manipulator.get_step() == 15);
        manipulator.set_step(0);
        DOCTEST_CHECK(manipulator.get_step() == 10);
    }
    DOCTEST_TEST_CASE("scale configuration and step modes")
    {
        ViewportScaleManipulator manipulator;
        manipulator.set_gizmo_data({ GfMatrix4d(1), GfVec3d(2, 3, 4) });
        DOCTEST_CHECK(manipulator.is_valid());
        DOCTEST_CHECK(manipulator.get_delta() == GfVec3f(1));
        DOCTEST_CHECK_FALSE(manipulator.is_picked());
        for (auto mode : { ViewportScaleManipulator::StepMode::OFF, ViewportScaleManipulator::StepMode::RELATIVE_MODE,
                           ViewportScaleManipulator::StepMode::ABSOLUTE_MODE })
        {
            manipulator.set_step_mode(mode);
            DOCTEST_CHECK(manipulator.get_step_mode() == mode);
        }
        manipulator.set_locked(true);
        DOCTEST_CHECK(manipulator.is_locked());
        manipulator.set_step(-0.5);
        DOCTEST_CHECK(manipulator.get_step() == 0.5);
        manipulator.set_step(0);
        DOCTEST_CHECK(manipulator.get_step() == 1);
    }
    DOCTEST_TEST_CASE("relative snapping preserves the original offset while absolute snapping uses the world grid")
    {
        const GfVec3d origin(0.25, -0.25, 0.25), start(3, 3, 3), current(4.6, 1.4, 3.3);
        ViewportRelativeSnapStrategy relative(1);
        ViewportAbsoluteSnapStrategy absolute(1);
        DOCTEST_CHECK(GfIsClose(relative.get_snap_point(origin, start, current), GfVec3d(2.25, -2.25, 0.25), 1e-9));
        DOCTEST_CHECK(GfIsClose(absolute.get_snap_point(origin, start, current), GfVec3d(2, -2, 1), 1e-9));
        for (double step : { 0.0, -1.0, 1.0 })
        {
            ViewportRelativeSnapStrategy normalized(step);
            DOCTEST_CHECK(GfIsClose(normalized.get_snap_point(origin, start, current), relative.get_snap_point(origin, start, current), 1e-9));
        }
    }
}

OPENDCC_NAMESPACE_CLOSE
