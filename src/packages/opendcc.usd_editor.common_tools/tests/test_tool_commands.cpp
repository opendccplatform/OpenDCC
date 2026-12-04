// Copyright Contributors to the OpenDCC project
// SPDX-License-Identifier: Apache-2.0

#include "opendcc/usd_editor/common_tools/viewport_move_tool_command.h"
#include "opendcc/usd_editor/common_tools/viewport_rotate_tool_command.h"
#include "opendcc/usd_editor/common_tools/viewport_scale_tool_command.h"
#include "opendcc/usd_editor/common_tools/viewport_change_pivot_command.h"
#include "opendcc/usd_editor/common_tools/viewport_usd_snap_strategy.h"
#include "opendcc/app/core/undo/stack.h"
#include "opendcc/usd/layer_tree_watcher/layer_state_delegates_holder.h"
#include <pxr/usd/usdGeom/mesh.h>
#include <pxr/usd/usdGeom/xform.h>

#define DOCTEST_CONFIG_NO_SHORT_MACRO_NAMES
#define DOCTEST_CONFIG_SUPER_FAST_ASSERTS
#define DOCTEST_CONFIG_IMPLEMENTATION_IN_DLL
#include <doctest/doctest.h>

OPENDCC_NAMESPACE_OPEN
PXR_NAMESPACE_USING_DIRECTIVE

namespace
{
    enum class TransformKind
    {
        MOVE,
        ROTATE,
        SCALE
    };

    constexpr TransformKind transform_kinds[] = { TransformKind::MOVE, TransformKind::ROTATE, TransformKind::SCALE };

    struct ToolCommandFixture
    {
        Application& app = Application::instance();
        UsdStageRefPtr previous_stage = app.get_session()->get_current_stage();
        Application::SelectionMode previous_mode = app.get_selection_mode();
        UsdStageRefPtr stage = UsdStage::CreateInMemory();
        UsdGeomMesh mesh = UsdGeomMesh::Define(stage, SdfPath("/Mesh"));
        VtVec3fArray points { { -1, -1, 0 }, { 1, -1, 0 }, { 1, 1, 0 }, { -1, 1, 0 } };

        ToolCommandFixture()
        {
            mesh.CreatePointsAttr().Set(points);
            mesh.CreateFaceVertexCountsAttr().Set(VtIntArray { 4 });
            mesh.CreateFaceVertexIndicesAttr().Set(VtIntArray { 0, 1, 2, 3 });
            mesh.CreateSubdivisionSchemeAttr().Set(UsdGeomTokens->none);
            app.get_session()->set_current_stage(stage);
            app.get_undo_stack()->clear();
            // Native tests run without the UI watcher that normally installs undo delegates.
            LayerStateDelegatesHolder delegates(app.get_session()->get_current_stage_layer_tree());
            delegates.add_delegate(TfToken("UndoStateDelegate"));
        }
        ~ToolCommandFixture()
        {
            app.get_undo_stack()->clear();
            app.get_session()->close_stage(stage);
            if (previous_stage)
                app.get_session()->set_current_stage(previous_stage);
            app.set_selection_mode(previous_mode);
        }
        std::string snapshot() const
        {
            std::string result;
            stage->GetRootLayer()->ExportToString(&result);
            return result;
        }
        template <class Command, class Apply>
        void edit_and_check_undo(const std::shared_ptr<Command>& command, Apply apply)
        {
            const auto before = snapshot();
            command->start_block();
            DOCTEST_CHECK(command->is_recording());
            apply();
            command->end_block();
            DOCTEST_CHECK_FALSE(command->is_recording());
            const auto after = snapshot();
            DOCTEST_CHECK(before != after);
            app.get_undo_stack()->push(command);
            DOCTEST_CHECK(app.get_undo_stack()->get_size() == 1);
            app.get_undo_stack()->undo();
            DOCTEST_CHECK(snapshot() == before);
            app.get_undo_stack()->redo();
            DOCTEST_CHECK(snapshot() == after);
        }
        SelectionList component_selection(Application::SelectionMode mode)
        {
            app.set_selection_mode(mode);
            SelectionList selection;
            const std::vector<SelectionList::IndexType> indices { 0 };
            if (mode == Application::SelectionMode::POINTS)
                selection.add_points(mesh.GetPath(), indices);
            else if (mode == Application::SelectionMode::EDGES)
                selection.add_edges(mesh.GetPath(), indices);
            else
                selection.add_elements(mesh.GetPath(), indices);
            return selection;
        }
    };
}

DOCTEST_TEST_SUITE("CommonToolCommands")
{
    DOCTEST_TEST_CASE("move rotate and scale edit multiple prims with undo and redo")
    {
        for (const auto kind : transform_kinds)
        {
            ToolCommandFixture fixture;
            auto first = UsdGeomXform::Define(fixture.stage, SdfPath("/First"));
            auto second = UsdGeomXform::Define(fixture.stage, SdfPath("/Second"));
            UsdGeomXformCommonAPI(first).SetTranslate(GfVec3d(-2, 0, 0));
            UsdGeomXformCommonAPI(second).SetTranslate(GfVec3d(2, 0, 0));
            fixture.app.set_selection_mode(Application::SelectionMode::PRIMS);
            SelectionList selection;
            selection.add_prims({ first.GetPath(), second.GetPath() });
            if (kind == TransformKind::MOVE)
            {
                auto command = std::make_shared<ViewportMoveToolCommand>();
                command->set_initial_state(selection, ViewportMoveToolContext::AxisOrientation::WORLD);
                DOCTEST_REQUIRE(command->can_edit());
                fixture.edit_and_check_undo(command, [&] {
                    command->apply_delta(GfVec3d(0.5, 0, 0));
                    command->apply_delta(GfVec3d(1, 0, 0));
                });
                DOCTEST_CHECK(GfIsClose(first.ComputeLocalToWorldTransform(UsdTimeCode::Default()).ExtractTranslation(), GfVec3d(-1, 0, 0), 1e-6));
                DOCTEST_CHECK(GfIsClose(second.ComputeLocalToWorldTransform(UsdTimeCode::Default()).ExtractTranslation(), GfVec3d(3, 0, 0), 1e-6));
            }
            else if (kind == TransformKind::ROTATE)
            {
                auto command = std::make_shared<ViewportRotateToolCommand>();
                command->set_initial_state(selection, ViewportRotateToolContext::Orientation::WORLD);
                DOCTEST_REQUIRE(command->can_edit());
                fixture.edit_and_check_undo(command, [&] {
                    command->apply_delta(GfRotation(GfVec3d::ZAxis(), 45));
                    command->apply_delta(GfRotation(GfVec3d::ZAxis(), 90));
                });
                DOCTEST_CHECK(
                    GfIsClose(first.ComputeLocalToWorldTransform(UsdTimeCode::Default()).TransformDir(GfVec3d::XAxis()), GfVec3d::YAxis(), 1e-5));
            }
            else
            {
                auto command = std::make_shared<ViewportScaleToolCommand>();
                command->set_initial_state(selection);
                DOCTEST_REQUIRE(command->can_edit());
                fixture.edit_and_check_undo(command, [&] {
                    command->apply_delta(GfVec3d(1.5));
                    command->apply_delta(GfVec3d(2));
                });
                DOCTEST_CHECK(
                    GfIsClose(first.ComputeLocalToWorldTransform(UsdTimeCode::Default()).TransformDir(GfVec3d::XAxis()), GfVec3d(2, 0, 0), 1e-6));
            }
        }
    }

    DOCTEST_TEST_CASE("component transforms affect selected vertices and preserve others")
    {
        for (auto mode : { Application::SelectionMode::POINTS, Application::SelectionMode::EDGES, Application::SelectionMode::FACES })
        {
            for (const auto kind : transform_kinds)
            {
                ToolCommandFixture fixture;
                auto selection = fixture.component_selection(mode);
                if (kind == TransformKind::MOVE)
                {
                    auto command = std::make_shared<ViewportMoveToolCommand>();
                    command->set_initial_state(selection, ViewportMoveToolContext::AxisOrientation::WORLD);
                    DOCTEST_REQUIRE(command->can_edit());
                    fixture.edit_and_check_undo(command, [&] { command->apply_delta(GfVec3d(1, 0, 0)); });
                }
                else if (kind == TransformKind::ROTATE)
                {
                    // A single selected point has no displacement under rotation about itself.
                    if (mode == Application::SelectionMode::POINTS)
                        selection.add_points(fixture.mesh.GetPath(), std::vector<SelectionList::IndexType> { 1 });
                    auto command = std::make_shared<ViewportRotateToolCommand>();
                    command->set_initial_state(selection, ViewportRotateToolContext::Orientation::WORLD);
                    DOCTEST_REQUIRE(command->can_edit());
                    fixture.edit_and_check_undo(command, [&] { command->apply_delta(GfRotation(GfVec3d::ZAxis(), 90)); });
                }
                else
                {
                    if (mode == Application::SelectionMode::POINTS)
                        selection.add_points(fixture.mesh.GetPath(), std::vector<SelectionList::IndexType> { 1 });
                    auto command = std::make_shared<ViewportScaleToolCommand>();
                    command->set_initial_state(selection);
                    DOCTEST_REQUIRE(command->can_edit());
                    fixture.edit_and_check_undo(command, [&] { command->apply_delta(GfVec3d(2)); });
                }
                VtVec3fArray result;
                fixture.mesh.GetPointsAttr().Get(&result);
                size_t changed = 0;
                for (size_t i = 0; i < result.size(); ++i)
                    changed += !GfIsClose(result[i], fixture.points[i], 1e-5);
                size_t expected_changed = 2;
                if (mode == Application::SelectionMode::FACES)
                    expected_changed = fixture.points.size();
                else if (mode == Application::SelectionMode::POINTS && kind == TransformKind::MOVE)
                    expected_changed = 1;
                DOCTEST_CHECK(changed == expected_changed);
                if (mode == Application::SelectionMode::POINTS)
                {
                    DOCTEST_CHECK(result[2] == fixture.points[2]);
                    DOCTEST_CHECK(result[3] == fixture.points[3]);
                }
            }
        }
    }

    DOCTEST_TEST_CASE("pivot editing preserves geometry and supports undo")
    {
        ToolCommandFixture fixture;
        fixture.app.set_selection_mode(Application::SelectionMode::PRIMS);
        SelectionList selection;
        selection.add_prims({ fixture.mesh.GetPath() });
        auto command = std::make_shared<ViewportChangePivotCommand>();
        command->set_initial_state(selection);
        DOCTEST_REQUIRE(command->can_edit());
        const auto before = fixture.mesh.ComputeLocalToWorldTransform(UsdTimeCode::Default());
        fixture.edit_and_check_undo(command, [&] { command->apply_delta(GfVec3d(2, 1, 0)); });
        DOCTEST_CHECK(GfIsClose(fixture.mesh.ComputeLocalToWorldTransform(UsdTimeCode::Default()), before, 1e-6));
        GfVec3d translation;
        GfVec3f rotation, scale, pivot;
        UsdGeomXformCommonAPI::RotationOrder order;
        DOCTEST_REQUIRE(UsdGeomXformCommonAPI(fixture.mesh).GetXformVectors(&translation, &rotation, &scale, &pivot, &order, UsdTimeCode::Default()));
        DOCTEST_CHECK(GfIsClose(pivot, GfVec3f(2, 1, 0), 1e-6));
    }

    DOCTEST_TEST_CASE("empty selections cannot be transformed")
    {
        ToolCommandFixture fixture;
        ViewportMoveToolCommand move;
        ViewportRotateToolCommand rotate;
        ViewportScaleToolCommand scale;
        move.set_initial_state({}, ViewportMoveToolContext::AxisOrientation::WORLD);
        rotate.set_initial_state({}, ViewportRotateToolContext::Orientation::OBJECT);
        scale.set_initial_state({});
        DOCTEST_CHECK_FALSE(move.can_edit());
        DOCTEST_CHECK_FALSE(rotate.can_edit());
        DOCTEST_CHECK_FALSE(scale.can_edit());
    }

    DOCTEST_TEST_CASE("mesh snap strategies without a viewport fall back to the unsnapped position")
    {
        SelectionList selection;
        const GfVec3d origin(1, 2, 3), start(4), current(5);
        ViewportUsdVertexScreenSnapStrategy vertex(selection);
        ViewportUsdEdgeScreenSnapStrategy edge(selection, false), edge_center(selection, true);
        ViewportUsdFaceScreenSnapStrategy surface(selection, false), face_center(selection, true);
        for (ViewportSnapStrategy* strategy : std::vector<ViewportSnapStrategy*> { &vertex, &edge, &edge_center, &surface, &face_center })
            DOCTEST_CHECK(strategy->get_snap_point(origin, start, current) == GfVec3d(2, 3, 4));
    }
}

OPENDCC_NAMESPACE_CLOSE
