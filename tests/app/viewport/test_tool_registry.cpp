// Copyright Contributors to the OpenDCC project
// SPDX-License-Identifier: Apache-2.0

#include "opendcc/app/viewport/iviewport_tool_context.h"
#include "opendcc/app/viewport/tool_settings_view.h"
#include <memory>

#define DOCTEST_CONFIG_NO_SHORT_MACRO_NAMES
#define DOCTEST_CONFIG_SUPER_FAST_ASSERTS
#define DOCTEST_CONFIG_IMPLEMENTATION_IN_DLL
#include <doctest/doctest.h>

OPENDCC_NAMESPACE_OPEN
PXR_NAMESPACE_USING_DIRECTIVE

namespace
{
    class RegistryTool : public IViewportToolContext
    {
    public:
        explicit RegistryTool(const TfToken& name)
            : m_name(name)
        {
        }
        TfToken get_name() const override { return m_name; }

    private:
        TfToken m_name;
    };
}

DOCTEST_TEST_SUITE("ToolRegistry")
{
    DOCTEST_TEST_CASE("tool factories are isolated by scene context and reject duplicates")
    {
        const TfToken first("TestToolContextA"), second("TestToolContextB"), name("registry_test_tool");
        auto factory = [name] {
            return new RegistryTool(name);
        };
        DOCTEST_CHECK(ViewportToolContextRegistry::register_tool_context(first, name, factory));
        DOCTEST_CHECK(ViewportToolContextRegistry::register_tool_context(second, name, factory));
        DOCTEST_CHECK_FALSE(ViewportToolContextRegistry::register_tool_context(first, name, [] { return nullptr; }));
        std::unique_ptr<IViewportToolContext> a(ViewportToolContextRegistry::create_tool_context(first, name));
        std::unique_ptr<IViewportToolContext> b(ViewportToolContextRegistry::create_tool_context(second, name));
        DOCTEST_CHECK(a != nullptr);
        DOCTEST_CHECK(b != nullptr);
        if (a && b)
        {
            DOCTEST_CHECK(a.get() != b.get());
            DOCTEST_CHECK(a->get_name() == name);
            DOCTEST_CHECK(b->get_name() == name);
        }
        DOCTEST_CHECK(ViewportToolContextRegistry::unregister_tool_context(first, name));
        DOCTEST_CHECK(ViewportToolContextRegistry::create_tool_context(first, name) == nullptr);
        DOCTEST_CHECK_FALSE(ViewportToolContextRegistry::unregister_tool_context(first, name));
        DOCTEST_CHECK(ViewportToolContextRegistry::unregister_tool_context(second, name));
        DOCTEST_CHECK(ViewportToolContextRegistry::create_tool_context(TfToken("missing_test_context"), name) == nullptr);
    }

    DOCTEST_TEST_CASE("settings factories retain the first registration and invoke lazily")
    {
        const TfToken context("SettingsTestContext"), other("OtherSettingsTestContext"), name("settings_test_tool");
        int calls = 0;
        DOCTEST_CHECK(ToolSettingsViewRegistry::register_tool_settings_view(name, context, [&calls] {
            ++calls;
            return nullptr;
        }));
        DOCTEST_CHECK_FALSE(
            ToolSettingsViewRegistry::register_tool_settings_view(name, context, []() -> QWidget* { throw std::runtime_error("duplicate"); }));
        DOCTEST_CHECK(calls == 0);
        DOCTEST_CHECK(ToolSettingsViewRegistry::create_tool_settings_widget(name, context) == nullptr);
        DOCTEST_CHECK(calls == 1);
        DOCTEST_CHECK(ToolSettingsViewRegistry::create_tool_settings_widget(name, other) == nullptr);
        DOCTEST_CHECK(calls == 1);
        DOCTEST_CHECK(ToolSettingsViewRegistry::unregister_tool_settings_view(name, context));
        DOCTEST_CHECK_FALSE(ToolSettingsViewRegistry::unregister_tool_settings_view(name, context));
        DOCTEST_CHECK(ToolSettingsViewRegistry::create_tool_settings_widget(name, context) == nullptr);
    }
}

OPENDCC_NAMESPACE_CLOSE
