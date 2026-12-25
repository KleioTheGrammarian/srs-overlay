"""The process that the app's scripts run in (scripting/host.py): one for all its windows, begun when something is first run in
it. Lua comes with the installed app. From the sources, tools/install_lua.py puts it in a folder of its own."""
from __future__ import annotations

import os

from scriptorium import paths
from scriptorium.scripting.host import Lua
from scriptorium.toolrun import tool_command


def lua_folder() -> str:
    """Where Lupa is put if Python hasn't got it. (The tests have one that they're told of.)"""
    return os.environ.get("SCRIPTORIUM_LUA") or os.path.join(paths.local_dir(), "lua")


def lua_of(app) -> Lua:
    """The app's."""
    its = app.__dict__.get("lua")
    if its is None:
        its = app.lua = Lua(lambda: tool_command("run_scripts.py", ["--lua", lua_folder()]))
    return its


def close_lua(app) -> None:
    """The app is ending."""
    its = app.__dict__.get("lua")
    if its is not None:
        its.close()
