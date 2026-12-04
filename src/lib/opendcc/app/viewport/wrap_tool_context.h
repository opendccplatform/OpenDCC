/*
 * Copyright Contributors to the OpenDCC project
 * SPDX-License-Identifier: Apache-2.0
 */

#pragma once
#include "opendcc/opendcc.h"
#include <pybind11/pybind11.h>
OPENDCC_NAMESPACE_OPEN

class IViewportToolContext;

namespace py_interp
{
    namespace bind
    {
        void wrap_tool_context(pybind11::module& m);
        void set_python_viewport_tool(pybind11::object tool);
        pybind11::object get_python_viewport_tool(IViewportToolContext* tool);
    }
}

OPENDCC_NAMESPACE_CLOSE
