# SPDX-License-Identifier: GPL-3.0-or-later
"""KK Simple Limbs - Rigify feature set delivered as an extension.

Rigify only loads feature sets from its own folder
(<user scripts>/rigify/<feature set>), it cannot load them from an extension.
This add-on carries the feature set in ./feature_set and, every time it is
registered (enabled, updated, Blender started), copies it there and makes
Rigify pick up the new rig types. The repository is the source of truth:
local edits to the installed copy are overwritten.

Disabling the add-on leaves the feature set installed, so rigs generated with
it keep working; remove it from Rigify's preferences if needed.
"""

import importlib
import os
import shutil
import sys

import bpy

FEATURE_SET = "kk_simple_limbs"
SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feature_set", FEATURE_SET)
SKIP = {"__pycache__"}


def _install_dir():
    return bpy.utils.user_resource('SCRIPTS', path="rigify", create=True)


def _rigify_module(name):
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        mod = sys.modules.get(prefix + name)
        if mod is not None:
            return mod, prefix
    return None, None


def install_feature_set():
    """Copy the bundled feature set into Rigify's folder. Returns the target."""
    target = os.path.join(_install_dir(), FEATURE_SET)
    if os.path.isdir(target):
        shutil.rmtree(target)
    shutil.copytree(SOURCE, target, ignore=shutil.ignore_patterns(*SKIP))
    return target


def refresh_rigify():
    """Reload the feature set's modules and Rigify's rig list, if Rigify is on."""
    rig_lists, prefix = _rigify_module(".rig_lists")
    if rig_lists is None:
        return False   # Rigify not enabled (yet): it scans the folder itself
    fs_list = sys.modules[prefix + ".feature_set_list"]

    # Reload modules of this feature set that are already imported, in place
    # (so rig classes and generated rig UIs pick up the new code).
    key = ".feature_sets." + FEATURE_SET
    for name in sorted(n for n in list(sys.modules) if key in n):
        try:
            importlib.reload(sys.modules[name])
        except Exception as e:  # a removed file, a syntax error in a rig...
            print(f"[{FEATURE_SET}] reload failed for {name}: {e}")

    # Make sure Rigify's preferences list the feature set (and it is enabled).
    addon = bpy.context.preferences.addons.get(prefix)
    prefs = getattr(addon, "preferences", None)
    if prefs is not None and hasattr(prefs, "refresh_installed_feature_sets"):
        try:
            prefs.refresh_installed_feature_sets()
        except Exception as e:
            print(f"[{FEATURE_SET}] feature set list refresh failed: {e}")
    try:
        rig_lists.get_external_rigs(fs_list.get_enabled_modules_names())
        sys.modules[prefix].register_rig_parameters()
    except Exception as e:
        print(f"[{FEATURE_SET}] Rigify refresh failed: {e}")
        return False
    return True


def _deferred_refresh():
    refresh_rigify()
    return None


def register():
    try:
        target = install_feature_set()
        print(f"[{FEATURE_SET}] feature set installed to {target}")
    except Exception as e:
        print(f"[{FEATURE_SET}] install failed: {e}")
        return
    if not refresh_rigify():
        # At startup Rigify may register after this add-on.
        bpy.app.timers.register(_deferred_refresh, first_interval=1.0)


def unregister():
    pass
