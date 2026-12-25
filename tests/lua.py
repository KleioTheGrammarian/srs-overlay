"""Lua for the tests: Lupa if Python has it, or from the folder that SCRIPTORIUM_LUA names. Those that need it are left out
where it isn't."""
import os
import unittest

from scriptorium.scripting.sandbox import NoLua, lua_module

FOLDER = os.environ.get("SCRIPTORIUM_LUA", "")
try:
    lua_module(FOLDER)
    THERE = True
except NoLua:
    THERE = False
needs_lua = unittest.skipUnless(THERE, "Lupa isn't here (python -m pip install lupa)")
