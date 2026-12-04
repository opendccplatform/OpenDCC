// Copyright Contributors to the OpenDCC project
// SPDX-License-Identifier: Apache-2.0

#include "opendcc/app/viewport/wrap_tool_context.h"
#include "opendcc/base/pybind_bridge/shiboken.h"
#include "opendcc/base/pybind_bridge/usd.h"
#include "opendcc/app/viewport/iviewport_tool_context.h"
#include <QMouseEvent>
#include <QKeyEvent>
#include <QCursor>
#include "opendcc/app/viewport/viewport_ui_draw_manager.h"
#include "opendcc/app/core/application.h"
#include "opendcc/app/ui/application_ui.h"
#include <optional>

OPENDCC_PYBIND_SHIBOKEN_BRIDGE(QPoint);
OPENDCC_PYBIND_SHIBOKEN_BRIDGE(QKeyEvent);
OPENDCC_PYBIND_SHIBOKEN_BRIDGE(QCursor);
OPENDCC_PYBIND_SHIBOKEN_ENUM_BRIDGE(Qt::MouseButton, "Qt::MouseButton");
OPENDCC_PYBIND_SHIBOKEN_ENUM_BRIDGE(Qt::MouseButtons, "QFlags<Qt::MouseButton>");
OPENDCC_PYBIND_SHIBOKEN_ENUM_BRIDGE(Qt::KeyboardModifiers, "QFlags<Qt::KeyboardModifier>");

OPENDCC_NAMESPACE_OPEN

PXR_NAMESPACE_USING_DIRECTIVE

using namespace pybind11;

struct IViewportToolContextWrap : IViewportToolContext
{
    using IViewportToolContext::IViewportToolContext;

    bool on_mouse_press(const ViewportMouseEvent& mouse_event, const ViewportViewPtr& viewport_view, ViewportUiDrawManager* draw_manager) override
    {
        return invoke_input_override("on_mouse_press", mouse_event, viewport_view, draw_manager).value_or(false);
    }

    bool on_mouse_double_click(const ViewportMouseEvent& mouse_event, const ViewportViewPtr& viewport_view,
                               ViewportUiDrawManager* draw_manager) override
    {
        if (auto result = invoke_input_override("on_mouse_double_click", mouse_event, viewport_view, draw_manager))
            return *result;
        return IViewportToolContext::on_mouse_double_click(mouse_event, viewport_view, draw_manager);
    }

    bool on_key_press(QKeyEvent* event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
    {
        return invoke_input_override("on_key_press", event, view, manager).value_or(false);
    }

    bool on_key_release(QKeyEvent* event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
    {
        return invoke_input_override("on_key_release", event, view, manager).value_or(false);
    }

    QCursor* get_cursor() override
    {
        gil_scoped_acquire gil;
        try
        {
            if (auto override = get_override(static_cast<const IViewportToolContext*>(this), "get_cursor"))
            {
                m_cursor = override().cast<std::optional<QCursor>>();
                return m_cursor ? &*m_cursor : nullptr;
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
        m_cursor.reset();
        return IViewportToolContext::get_cursor();
    }

    bool on_mouse_move(const ViewportMouseEvent& mouse_event, const ViewportViewPtr& viewport_view, ViewportUiDrawManager* draw_manager) override
    {
        return invoke_input_override("on_mouse_move", mouse_event, viewport_view, draw_manager).value_or(false);
    }

    bool on_mouse_release(const ViewportMouseEvent& mouse_event, const ViewportViewPtr& viewport_view, ViewportUiDrawManager* draw_manager) override
    {
        return invoke_input_override("on_mouse_release", mouse_event, viewport_view, draw_manager).value_or(false);
    }

    void draw(const ViewportViewPtr& viewport_view, ViewportUiDrawManager* draw_manager) override
    {
        OPENDCC_PYBIND11_OVERRIDE_EXCEPTION_SAFE(void, IViewportToolContext, draw, viewport_view, draw_manager);
    }

    TfToken get_name() const override
    {
        gil_scoped_acquire gil;
        try
        {
            if (auto override = get_override(static_cast<const IViewportToolContext*>(this), "get_name"))
            {
                auto name = override().cast<TfToken>();
                if (!name.IsEmpty())
                    return name;
                base::py_utils::py_log_error("IViewportToolContext.get_name returned an empty name");
            }
            else
            {
                base::py_utils::py_log_error("Missing IViewportToolContext override: get_name");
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
        return {};
    }

private:
    template <class... Args>
    std::optional<bool> invoke_input_override(const char* name, Args&&... args)
    {
        gil_scoped_acquire gil;
        try
        {
            if (auto override = get_override(static_cast<const IViewportToolContext*>(this), name))
                return override(std::forward<Args>(args)...).template cast<bool>();
        }
        catch (const error_already_set& exc)
        {
            base::py_utils::py_log_error(exc.what());
        }
        catch (const cast_error& exc)
        {
            base::py_utils::py_log_error(std::string(name) + ": " + exc.what());
            return false;
        }
        return std::nullopt;
    }

    std::optional<QCursor> m_cursor;
};

namespace
{
    // ApplicationUI owns this adapter; Python retains ownership of the implementation.
    class PythonViewportTool : public IViewportToolContext
    {
    public:
        explicit PythonViewportTool(object implementation)
            : m_implementation(std::move(implementation))
            , m_tool(m_implementation.cast<IViewportToolContext*>())
            , m_name(m_tool->get_name())
        {
        }
        ~PythonViewportTool() override
        {
            gil_scoped_acquire gil;
            m_implementation = object();
        }
        object get_implementation() const { return m_implementation; }
        bool on_mouse_press(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_mouse_press(event, view, manager);
        }
        bool on_mouse_double_click(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_mouse_double_click(event, view, manager);
        }
        bool on_mouse_move(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_mouse_move(event, view, manager);
        }
        bool on_mouse_release(const ViewportMouseEvent& event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_mouse_release(event, view, manager);
        }
        bool on_key_press(QKeyEvent* event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_key_press(event, view, manager);
        }
        bool on_key_release(QKeyEvent* event, const ViewportViewPtr& view, ViewportUiDrawManager* manager) override
        {
            return m_tool->on_key_release(event, view, manager);
        }
        void draw(const ViewportViewPtr& view, ViewportUiDrawManager* manager) override { m_tool->draw(view, manager); }
        TfToken get_name() const override { return m_name; }
        QCursor* get_cursor() override { return m_tool->get_cursor(); }
        std::shared_ptr<PrimMaterialOverride> get_prim_material_override() override { return m_tool->get_prim_material_override(); }

    private:
        object m_implementation;
        IViewportToolContext* m_tool;
        // Settings lookup uses the name validated when this adapter was created.
        const TfToken m_name;
    };

    std::unique_ptr<PythonViewportTool> make_python_viewport_tool(object implementation)
    {
        auto adapter = std::make_unique<PythonViewportTool>(std::move(implementation));
        if (adapter->get_name().IsEmpty())
            return nullptr;
        return adapter;
    }
}

void py_interp::bind::set_python_viewport_tool(object tool)
{
    auto& ui = ApplicationUI::instance();
    if (tool.is_none())
    {
        ui.set_current_viewport_tool(nullptr);
        return;
    }
    auto implementation = tool.cast<IViewportToolContext*>();
    if (dynamic_cast<IViewportToolContextWrap*>(implementation))
    {
        if (auto adapter = make_python_viewport_tool(std::move(tool)))
            ui.set_current_viewport_tool(adapter.release());
    }
    else if (implementation != ui.get_current_viewport_tool())
    {
        ui.set_current_viewport_tool(implementation);
    }
}

object py_interp::bind::get_python_viewport_tool(IViewportToolContext* tool)
{
    if (auto adapter = dynamic_cast<PythonViewportTool*>(tool))
        return adapter->get_implementation();
    return cast(tool, return_value_policy::reference);
}

void py_interp::bind::wrap_tool_context(pybind11::module& m)
{
    auto drw_mngr_cls =
        class_<ViewportUiDrawManager>(m, "ViewportUiDrawManager")
            .def("create_selection_id", &ViewportUiDrawManager::create_selection_id)
            .def("get_current_selection", &ViewportUiDrawManager::get_current_selection)
            .def("set_paint_style", &ViewportUiDrawManager::set_paint_style)
            .def("set_depth_priority", &ViewportUiDrawManager::set_depth_priority, arg("depth_priority") = 0u)
            .def("set_line_width", &ViewportUiDrawManager::set_line_width)
            .def("set_point_size", &ViewportUiDrawManager::set_point_size)
            .def("arc", &ViewportUiDrawManager::arc, arg("center"), arg("start"), arg("end"), arg("normal"), arg("radius"), arg("filled") = true)
            .def("cone", &ViewportUiDrawManager::cone, arg("base"), arg("dir"), arg("radius"), arg("height"), arg("filled") = true)
            .def("begin_drawable", &ViewportUiDrawManager::begin_drawable, arg("selection_id") = 0u)
            .def("set_color", (void(ViewportUiDrawManager::*)(const GfVec3f&)) & ViewportUiDrawManager::set_color)
            .def("set_color", (void(ViewportUiDrawManager::*)(const GfVec4f&)) & ViewportUiDrawManager::set_color)
            .def("set_mvp_matrix", &ViewportUiDrawManager::set_mvp_matrix)
            .def("set_prim_type", &ViewportUiDrawManager::set_prim_type)
            .def("line", &ViewportUiDrawManager::line)
            .def("rect2d", &ViewportUiDrawManager::rect2d)
            .def("mesh", &ViewportUiDrawManager::mesh)
            .def("end_drawable", &ViewportUiDrawManager::end_drawable)
            .def("execute_draw_queue", &ViewportUiDrawManager::execute_draw_queue);

    enum_<ViewportUiDrawManager::PaintStyle>(drw_mngr_cls, "PaintStyle")
        .value("FLAT", ViewportUiDrawManager::PaintStyle::FLAT)
        .value("STIPPLED", ViewportUiDrawManager::PaintStyle::STIPPLED)
        .value("SHADED", ViewportUiDrawManager::PaintStyle::SHADED)
        .export_values();
    enum_<ViewportUiDrawManager::PrimitiveType>(drw_mngr_cls, "PrimitiveType")
        .value("Lines", ViewportUiDrawManager::PrimitiveType::PrimitiveTypeLines)
        .value("Triangles", ViewportUiDrawManager::PrimitiveType::PrimitiveTypeTriangles)
        .value("Points", ViewportUiDrawManager::PrimitiveType::PrimitiveTypePoints)
        .value("LinesStrip", ViewportUiDrawManager::PrimitiveType::PrimitiveTypeLinesStrip)
        .value("LinesLoop", ViewportUiDrawManager::PrimitiveType::PrimitiveTypeLinesLoop)
        .value("TriangleFan", ViewportUiDrawManager::PrimitiveType::PrimitiveTypeTriangleFan)
        .export_values();

    class_<ViewportMouseEvent>(m, "ViewportMouseEvent")
        .def(init<int, int, const QPoint&, Qt::MouseButton, Qt::MouseButtons, Qt::KeyboardModifiers>())
        .def("x", &ViewportMouseEvent::x)
        .def("y", &ViewportMouseEvent::y)
        .def("global_pos", &ViewportMouseEvent::global_pos)
        .def("button", &ViewportMouseEvent::button)
        .def("buttons", &ViewportMouseEvent::buttons)
        .def("modifiers", &ViewportMouseEvent::modifiers);

    class_<IViewportToolContext, IViewportToolContextWrap>(m, "IViewportToolContext")
        .def(init<>())
        .def("on_mouse_double_click", &IViewportToolContext::on_mouse_double_click)
        .def("on_key_press", &IViewportToolContext::on_key_press)
        .def("on_key_release", &IViewportToolContext::on_key_release)
        .def("get_cursor",
             [](IViewportToolContext& tool) -> object {
                 if (auto cursor = tool.get_cursor())
                     return cast(*cursor);
                 return none();
             })
        .def("on_mouse_press", &IViewportToolContext::on_mouse_press)
        .def("on_mouse_move", &IViewportToolContext::on_mouse_move)
        .def("on_mouse_release", &IViewportToolContext::on_mouse_release)
        .def("draw", &IViewportToolContext::draw)
        .def("get_name", &IViewportToolContext::get_name);

    class_<ViewportToolContextRegistry, std::unique_ptr<ViewportToolContextRegistry, nodelete>>(m, "ViewportToolContextRegistry")
        .def_static("register_tool_context",
                    [](const TfToken& context, const TfToken& name, std::function<object()> callback) {
                        if (!callback)
                            return ViewportToolContextRegistry::register_tool_context(context, name, {});

                        std::function<IViewportToolContext*()> factory = [callback]() -> IViewportToolContext* {
                            gil_scoped_acquire gil;
                            try
                            {
                                auto tool = callback();
                                return tool.is_none() ? nullptr : make_python_viewport_tool(std::move(tool)).release();
                            }
                            catch (const cast_error& exc)
                            {
                                base::py_utils::py_log_error(exc.what());
                                return nullptr;
                            }
                        };
                        return ViewportToolContextRegistry::register_tool_context(context, name, base::pybind_bridge::pybind_safe_callback(factory));
                    })
        .def_static("unregister_tool_context", &ViewportToolContextRegistry::unregister_tool_context)
        .def_static("create_tool_context", [](const TfToken& context, const TfToken& name) -> object {
            std::unique_ptr<IViewportToolContext> tool(ViewportToolContextRegistry::create_tool_context(context, name));
            if (!tool)
                return none();
            if (auto adapter = dynamic_cast<PythonViewportTool*>(tool.get()))
                return adapter->get_implementation();
            return cast(tool.release(), return_value_policy::reference);
        });
}

OPENDCC_NAMESPACE_CLOSE
