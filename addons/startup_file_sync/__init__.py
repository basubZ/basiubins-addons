# SPDX-License-Identifier: GPL-3.0-or-later
"""Startup File Sync - one startup.blend for every computer, through GitHub.

Works like the KK Simple Limbs feature set extension: the extension carries
./startup.blend, and every time it is registered (enabled, updated, Blender
started) it copies that file into Blender's config folder
(<user config>/startup.blend) - but only when the bundled file changed since
it was last applied here, so local edits are not overwritten on each launch.
The replaced file is kept as startup.blend.bak.

To send your startup file to the other computer:
  File -> Defaults -> Save Startup File, then
  File -> Defaults -> Publish Startup File to GitHub.
That copies it into the local clone of the repository, bumps the extension
version, commits and pushes. The other computer gets it as an extension
update; the new startup is used from the next launch or File -> New.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess

import bpy
from bpy.props import StringProperty
from bpy.types import AddonPreferences, Operator

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED = os.path.join(ADDON_DIR, "startup.blend")
ADDON_REL = os.path.join("addons", "startup_file_sync")
MARKER = "startup_file_sync.json"
MAX_SIZE = 95 * 1024 * 1024   # GitHub refuses files over 100 MB
TAG = "[startup_file_sync]"


def _config_dir():
    return bpy.utils.user_resource('CONFIG', create=True)


def _target():
    return os.path.join(_config_dir(), "startup.blend")


def _hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_marker():
    try:
        with open(os.path.join(_config_dir(), MARKER), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_marker(applied_hash):
    with open(os.path.join(_config_dir(), MARKER), "w", encoding="utf-8") as f:
        json.dump({"applied": applied_hash}, f)


def apply_bundled(force=False):
    """Copy the bundled startup.blend into the config folder.

    Returns a short status string. Without force, does nothing when this
    version of the bundled file was already applied on this computer.
    """
    if not os.path.isfile(BUNDLED):
        return "no bundled startup.blend"
    bundled_hash = _hash(BUNDLED)
    if not force and _read_marker().get("applied") == bundled_hash:
        return "up to date"
    target = _target()
    if os.path.isfile(target):
        if _hash(target) == bundled_hash:
            _write_marker(bundled_hash)
            return "already identical"
        shutil.copy2(target, target + ".bak")
    shutil.copy2(BUNDLED, target)
    _write_marker(bundled_hash)
    return "applied"


def _git_exe():
    found = shutil.which("git")
    if found:
        return found
    for p in ("/usr/bin/git", "/opt/homebrew/bin/git", "/usr/local/bin/git",
              r"C:\Program Files\Git\cmd\git.exe"):
        if os.path.isfile(p):
            return p
    return None


def _git(repo, *args):
    r = subprocess.run([_git_exe(), "-C", repo, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def _bump_version(manifest_path):
    with open(manifest_path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r'^version = "(\d+)\.(\d+)\.(\d+)"', text, re.M)
    new = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    text = text[:m.start()] + f'version = "{new}"' + text[m.end():]
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(text)
    return new


def _prefs(context):
    return context.preferences.addons[__package__].preferences


class STARTUPSYNC_OT_apply(Operator):
    bl_idname = "startup_sync.apply"
    bl_label = "Apply Synced Startup File"
    bl_description = ("Replace this computer's startup.blend with the one from the repository "
                      "(the old one is kept as startup.blend.bak). Used from the next launch or File > New")

    def execute(self, context):
        try:
            status = apply_bundled(force=True)
        except OSError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        self.report({'INFO'}, f"Startup file: {status}")
        return {'FINISHED'}


class STARTUPSYNC_OT_publish(Operator):
    bl_idname = "startup_sync.publish"
    bl_label = "Publish Startup File to GitHub"
    bl_description = ("Copy the saved startup.blend (File > Defaults > Save Startup File) into the local "
                      "clone of the addons repository, bump the version, commit and push. "
                      "The other computer gets it as an extension update")

    def execute(self, context):
        repo = bpy.path.abspath(_prefs(context).repo_path).rstrip("/\\")
        dest_dir = os.path.join(repo, ADDON_REL)
        source = _target()
        if not os.path.isfile(source):
            self.report({'ERROR'}, "No saved startup file: use File > Defaults > Save Startup File first")
            return {'CANCELLED'}
        if not os.path.isfile(os.path.join(dest_dir, "blender_manifest.toml")):
            self.report({'ERROR'}, f"Repository clone not found at {repo} (set it in the add-on preferences)")
            return {'CANCELLED'}
        if _git_exe() is None:
            self.report({'ERROR'}, "git not found")
            return {'CANCELLED'}
        size = os.path.getsize(source)
        if size > MAX_SIZE:
            self.report({'ERROR'}, f"startup.blend is {size // (1024 * 1024)} MB, GitHub takes at most 100 MB. "
                                   "Remove packed images / heavy objects and save it again")
            return {'CANCELLED'}
        try:
            _git(repo, "pull", "--rebase", "--autostash")
            dest = os.path.join(dest_dir, "startup.blend")
            if os.path.isfile(dest) and _hash(dest) == _hash(source):
                self.report({'INFO'}, "Repository already has this startup file")
                return {'FINISHED'}
            shutil.copy2(source, dest)
            version = _bump_version(os.path.join(dest_dir, "blender_manifest.toml"))
            _git(repo, "add", "--", os.path.join(ADDON_REL, "startup.blend"),
                 os.path.join(ADDON_REL, "blender_manifest.toml"))
            _git(repo, "commit", "-m", f"Startup File Sync {version}: new startup.blend")
            _git(repo, "push")
        except Exception as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        # This computer already has this file: don't re-apply it after the update.
        _write_marker(_hash(source))
        self.report({'INFO'}, f"Published startup file ({size // (1024 * 1024)} MB) as version {version}")
        return {'FINISHED'}


class STARTUPSYNC_Prefs(AddonPreferences):
    bl_idname = __package__

    repo_path: StringProperty(
        name="Repository Clone",
        description="Local git clone of basiubins-addons, used by Publish",
        subtype='DIR_PATH',
        default=os.path.join(os.path.expanduser("~"), "Desktop", "git", "basiubins-addons"),
    )

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "repo_path")
        row = col.row()
        row.operator(STARTUPSYNC_OT_publish.bl_idname, icon='EXPORT')
        row.operator(STARTUPSYNC_OT_apply.bl_idname, icon='IMPORT')
        bundled = os.path.getsize(BUNDLED) // (1024 * 1024) if os.path.isfile(BUNDLED) else None
        col.label(text=f"In repository: {'startup.blend, %d MB' % bundled if bundled is not None else 'nothing yet'}",
                  icon='INFO')


def _menu(self, context):
    self.layout.separator()
    self.layout.operator(STARTUPSYNC_OT_publish.bl_idname, icon='EXPORT')
    self.layout.operator(STARTUPSYNC_OT_apply.bl_idname, icon='IMPORT')


classes = (STARTUPSYNC_OT_apply, STARTUPSYNC_OT_publish, STARTUPSYNC_Prefs)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.TOPBAR_MT_file_defaults.append(_menu)
    try:
        print(TAG, apply_bundled())
    except OSError as e:
        print(TAG, "apply failed:", e)


def unregister():
    bpy.types.TOPBAR_MT_file_defaults.remove(_menu)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
