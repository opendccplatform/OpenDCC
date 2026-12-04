# Copyright Contributors to the OpenDCC project
# SPDX-License-Identifier: Apache-2.0

from enum import IntEnum


# These move-tool settings are stored as integers and have no Python binding.
class MoveAxisOrientation(IntEnum):
    OBJECT = 0
    WORLD = 1


class MoveSnapMode(IntEnum):
    OFF = 0
    RELATIVE = 1
    ABSOLUTE = 2
    GRID = 3
    VERTEX = 4
    EDGE = 5
    EDGE_CENTER = 6
    FACE_CENTER = 7
    OBJECT_SURFACE = 8
