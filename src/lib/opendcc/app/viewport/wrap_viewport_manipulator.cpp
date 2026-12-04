/*
 * Copyright Contributors to the OpenDCC project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "opendcc/app/viewport/wrap_viewport_manipulator.h"
#include "opendcc/base/pybind_bridge/shiboken.h"
#include "opendcc/base/pybind_bridge/usd.h"
#include "opendcc/app/viewport/viewport_move_manipulator.h"
#include "opendcc/app/viewport/viewport_rotate_manipulator.h"
#include "opendcc/app/viewport/viewport_scale_manipulator.h"
#include "opendcc/app/viewport/viewport_ui_draw_manager.h"

OPENDCC_PYBIND_BOOST_BRIDGE(PXR_NS::UsdGeomXformCommonAPI::RotationOrder, "pxr.UsdGeom.XformCommonAPI.RotationOrder")

OPENDCC_NAMESPACE_OPEN
PXR_NAMESPACE_USING_DIRECTIVE
using namespace pybind11;

namespace
{
    struct ViewportManipulatorWrap : IViewportManipulator
    {
        void on_mouse_press(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            invoke<void>("on_mouse_press", event, view, manager);
        }
        void on_mouse_move(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            invoke<void>("on_mouse_move", event, view, manager);
        }
        void on_mouse_release(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            invoke<void>("on_mouse_release", event, view, manager);
        }
        void draw(const ViewportViewPtr& view, ViewportUiDrawManager* manager) override { invoke<void>("draw", view, manager); }
        bool is_picked() const override { return invoke<bool>("is_picked"); }

    private:
        template <class Return, class... Args>
        Return invoke(const char* name, Args&&... args) const
        {
            gil_scoped_acquire gil;
            try
            {
                if (auto override = get_override(static_cast<const IViewportManipulator*>(this), name))
                {
                    auto result = override(std::forward<Args>(args)...);
                    if constexpr (!std::is_void_v<Return>)
                        return result.template cast<Return>();
                }
                else
                {
                    base::py_utils::py_log_error(std::string("Missing IViewportManipulator override: ") + name);
                }
            }
            catch (const error_already_set& exc)
            {
                base::py_utils::py_log_error(exc.what());
            }
            catch (const cast_error& exc)
            {
                base::py_utils::py_log_error(exc.what());
            }
            if constexpr (!std::is_void_v<Return>)
                return Return();
        }
    };
}

void py_interp::bind::wrap_viewport_manipulator(module& m)
{
    class_<IViewportManipulator, ViewportManipulatorWrap>(m, "IViewportManipulator")
        .def(init<>())
        .def("on_mouse_press", &IViewportManipulator::on_mouse_press)
        .def("on_mouse_move", &IViewportManipulator::on_mouse_move)
        .def("on_mouse_release", &IViewportManipulator::on_mouse_release)
        .def("draw", &IViewportManipulator::draw)
        .def("is_picked", &IViewportManipulator::is_picked);

    class_<ViewportSnapStrategy, std::shared_ptr<ViewportSnapStrategy>>(m, "ViewportSnapStrategy")
        .def("get_snap_point", &ViewportSnapStrategy::get_snap_point);
    class_<ViewportRelativeSnapStrategy, ViewportSnapStrategy, std::shared_ptr<ViewportRelativeSnapStrategy>>(m, "ViewportRelativeSnapStrategy")
        .def(init<double>(), arg("step"));
    class_<ViewportAbsoluteSnapStrategy, ViewportSnapStrategy, std::shared_ptr<ViewportAbsoluteSnapStrategy>>(m, "ViewportAbsoluteSnapStrategy")
        .def(init<double>(), arg("step"));

    auto move_cls = class_<ViewportMoveManipulator, IViewportManipulator>(m, "ViewportMoveManipulator")
                        .def(init<>())
                        .def("get_gizmo_matrix", &ViewportMoveManipulator::get_gizmo_matrix)
                        .def("get_move_mode", &ViewportMoveManipulator::get_move_mode)
                        .def("get_delta", &ViewportMoveManipulator::get_delta)
                        .def("set_gizmo_matrix", &ViewportMoveManipulator::set_gizmo_matrix)
                        .def("is_locked", &ViewportMoveManipulator::is_locked)
                        .def("set_locked", &ViewportMoveManipulator::set_locked)
                        .def("set_snap_strategy", &ViewportMoveManipulator::set_snap_strategy)
                        .def("is_valid", &ViewportMoveManipulator::is_valid);
    enum_<ViewportMoveManipulator::MoveMode>(move_cls, "MoveMode")
        .value("NONE", ViewportMoveManipulator::MoveMode::NONE)
        .value("X", ViewportMoveManipulator::MoveMode::X)
        .value("Y", ViewportMoveManipulator::MoveMode::Y)
        .value("Z", ViewportMoveManipulator::MoveMode::Z)
        .value("XY", ViewportMoveManipulator::MoveMode::XY)
        .value("XZ", ViewportMoveManipulator::MoveMode::XZ)
        .value("YZ", ViewportMoveManipulator::MoveMode::YZ)
        .value("XYZ", ViewportMoveManipulator::MoveMode::XYZ)
        .value("COUNT", ViewportMoveManipulator::MoveMode::COUNT);
    auto rotate_cls = class_<ViewportRotateManipulator, IViewportManipulator>(m, "ViewportRotateManipulator")
                          .def(init<>())
                          .def("is_locked", &ViewportRotateManipulator::is_locked)
                          .def("set_locked", &ViewportRotateManipulator::set_locked)
                          .def("set_orientation", &ViewportRotateManipulator::set_orientation)
                          .def("is_gizmo_locked", &ViewportRotateManipulator::is_gizmo_locked)
                          .def("set_gizmo_locked", &ViewportRotateManipulator::set_gizmo_locked)
                          .def("get_orientation", &ViewportRotateManipulator::get_orientation)
                          .def("get_rotate_mode", &ViewportRotateManipulator::get_rotate_mode)
                          .def("get_delta", &ViewportRotateManipulator::get_delta)
                          .def("set_gizmo_data", &ViewportRotateManipulator::set_gizmo_data)
                          .def("is_step_mode_enabled", &ViewportRotateManipulator::is_step_mode_enabled)
                          .def("enable_step_mode", &ViewportRotateManipulator::enable_step_mode)
                          .def("get_step", &ViewportRotateManipulator::get_step)
                          .def("set_step", &ViewportRotateManipulator::set_step)
                          .def("is_valid", &ViewportRotateManipulator::is_valid);
    enum_<ViewportRotateManipulator::Orientation>(rotate_cls, "Orientation")
        .value("OBJECT", ViewportRotateManipulator::Orientation::OBJECT)
        .value("WORLD", ViewportRotateManipulator::Orientation::WORLD)
        .value("GIMBAL", ViewportRotateManipulator::Orientation::GIMBAL)
        .value("COUNT", ViewportRotateManipulator::Orientation::COUNT);
    enum_<ViewportRotateManipulator::RotateMode>(rotate_cls, "RotateMode")
        .value("NONE", ViewportRotateManipulator::RotateMode::NONE)
        .value("X", ViewportRotateManipulator::RotateMode::X)
        .value("Y", ViewportRotateManipulator::RotateMode::Y)
        .value("Z", ViewportRotateManipulator::RotateMode::Z)
        .value("VIEW", ViewportRotateManipulator::RotateMode::VIEW)
        .value("XYZ", ViewportRotateManipulator::RotateMode::XYZ)
        .value("COUNT", ViewportRotateManipulator::RotateMode::COUNT);
    enum_<ViewportRotateManipulator::StepMode>(rotate_cls, "StepMode")
        .value("OFF", ViewportRotateManipulator::StepMode::OFF)
        .value("RELATIVE_MODE", ViewportRotateManipulator::StepMode::RELATIVE_MODE)
        .value("ABSOLUTE_MODE", ViewportRotateManipulator::StepMode::ABSOLUTE_MODE);
    class_<ViewportRotateManipulator::GizmoData>(rotate_cls, "GizmoData")
        .def(init<>())
        .def_readwrite("gizmo_matrix", &ViewportRotateManipulator::GizmoData::gizmo_matrix)
        .def_readwrite("parent_gizmo_matrix", &ViewportRotateManipulator::GizmoData::parent_gizmo_matrix)
        .def_readwrite("gizmo_angles", &ViewportRotateManipulator::GizmoData::gizmo_angles)
        .def_readwrite("rotation_order", &ViewportRotateManipulator::GizmoData::rotation_order);
    auto scale_cls = class_<ViewportScaleManipulator, IViewportManipulator>(m, "ViewportScaleManipulator")
                         .def(init<>())
                         .def("get_delta", &ViewportScaleManipulator::get_delta)
                         .def("is_locked", &ViewportScaleManipulator::is_locked)
                         .def("set_locked", &ViewportScaleManipulator::set_locked)
                         .def("set_gizmo_data", &ViewportScaleManipulator::set_gizmo_data)
                         .def("get_scale_mode", &ViewportScaleManipulator::get_scale_mode)
                         .def("get_step_mode", &ViewportScaleManipulator::get_step_mode)
                         .def("set_step_mode", &ViewportScaleManipulator::set_step_mode)
                         .def("get_step", &ViewportScaleManipulator::get_step)
                         .def("set_step", &ViewportScaleManipulator::set_step)
                         .def("is_valid", &ViewportScaleManipulator::is_valid);
    enum_<ViewportScaleManipulator::ScaleMode>(scale_cls, "ScaleMode")
        .value("NONE", ViewportScaleManipulator::ScaleMode::NONE)
        .value("X", ViewportScaleManipulator::ScaleMode::X)
        .value("Y", ViewportScaleManipulator::ScaleMode::Y)
        .value("Z", ViewportScaleManipulator::ScaleMode::Z)
        .value("XY", ViewportScaleManipulator::ScaleMode::XY)
        .value("XZ", ViewportScaleManipulator::ScaleMode::XZ)
        .value("YZ", ViewportScaleManipulator::ScaleMode::YZ)
        .value("XYZ", ViewportScaleManipulator::ScaleMode::XYZ)
        .value("COUNT", ViewportScaleManipulator::ScaleMode::COUNT);
    enum_<ViewportScaleManipulator::StepMode>(scale_cls, "StepMode")
        .value("OFF", ViewportScaleManipulator::StepMode::OFF)
        .value("RELATIVE_MODE", ViewportScaleManipulator::StepMode::RELATIVE_MODE)
        .value("ABSOLUTE_MODE", ViewportScaleManipulator::StepMode::ABSOLUTE_MODE);
    class_<ViewportScaleManipulator::GizmoData>(scale_cls, "GizmoData")
        .def(init<>())
        .def_readwrite("gizmo_matrix", &ViewportScaleManipulator::GizmoData::gizmo_matrix)
        .def_readwrite("scale", &ViewportScaleManipulator::GizmoData::scale);
}

OPENDCC_NAMESPACE_CLOSE
