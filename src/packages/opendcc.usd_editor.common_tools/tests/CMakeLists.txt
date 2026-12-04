opendcc_add_cpp_test(
    CommonToolCommandTests
    SOURCE
    test_tool_commands.cpp
    TARGET
    opendcc.usd_editor.common_tools
    SUITES
    CommonToolCommands)
opendcc_add_python_test(
    CommonToolsGuiTests
    SOURCE
    test_common_tools_gui.py
    GUI
    ENV
    "PYTHONPATH=${PROJECT_SOURCE_DIR}/tests/test_utils"
    HD_DEFAULT_RENDERER=GL
    QT_SCREEN_SCALE_FACTORS=1
    QT_SCALE_FACTOR=1)

if(DCC_TESTS_GUI)
    set_tests_properties(CommonToolsGuiTests PROPERTIES TIMEOUT 240)
endif()

opendcc_add_python_test(
    CommonToolGoldenImagesTests
    SOURCE
    test_tool_golden_images.py
    GUI
    ENV
    "PYTHONPATH=${PROJECT_SOURCE_DIR}/tests/test_utils"
    HD_DEFAULT_RENDERER=GL
    QT_SCREEN_SCALE_FACTORS=1
    QT_SCALE_FACTOR=1)
