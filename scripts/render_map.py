"""Render prepared Tanzania population cells in headless Blender Cycles."""

import argparse
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))
from palette import STOPS, COLORS

RAMP = np.asarray(COLORS) / 255



def material(name, rgb=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    surface = nodes["Principled BSDF"]
    surface.inputs["Roughness"].default_value = 0.65
    if rgb is None:
        source = nodes.new("ShaderNodeAttribute")
        source.attribute_name = "Density color"
        mat.node_tree.links.new(source.outputs["Color"], surface.inputs["Base Color"])
    else:
        surface.inputs["Base Color"].default_value = (*rgb, 1)
    return mat


def add_mesh(scene, mesh, mat):
    obj = bpy.data.objects.new(mesh.name, mesh)
    scene.collection.objects.link(obj)
    mesh.materials.append(mat)


def add_hexagons(scene, x, y, height, rgba, mat):
    count = len(x)
    vertices = np.stack([
        np.c_[x, x], np.c_[y, y],
        np.c_[np.repeat(height[:, None], 6, axis=1), np.zeros_like(x)],
    ], axis=-1).reshape(-1, 3)
    base = 12 * np.arange(count)
    top = base[:, None] + np.arange(6)
    walls = np.stack([
        np.stack([base + i, base + i + 6, base + (i + 1) % 6 + 6, base + (i + 1) % 6], axis=1)
        for i in range(6)
    ], axis=1)
    indices = np.c_[top, walls.reshape(count, 24)].ravel()
    mesh = bpy.data.meshes.new("Kontur cells")
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", vertices.astype("float32").ravel())
    mesh.loops.add(len(indices))
    mesh.loops.foreach_set("vertex_index", indices.astype("int32"))
    mesh.polygons.add(count * 7)
    starts = np.arange(count)[:, None] * 30 + [0, 6, 10, 14, 18, 22, 26]
    mesh.polygons.foreach_set("loop_start", starts.astype("int32").ravel())
    mesh.polygons.foreach_set("loop_total", np.tile([6, 4, 4, 4, 4, 4, 4], count).astype("int32"))
    mesh.update(calc_edges=True)
    colors = mesh.attributes.new("Density color", "FLOAT_COLOR", "FACE")
    colors.data.foreach_set("color", np.repeat(rgba, 7, axis=0).astype("float32").ravel())
    add_mesh(scene, mesh, mat)


def add_land(scene, ring, thickness, mat):
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x, y, 0)) for x, y in ring[:-1]])
    extruded = bmesh.ops.extrude_face_region(bm, geom=[face])
    vertices = [v for v in extruded["geom"] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=vertices, vec=(0, 0, -thickness))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new("Land outline")
    bm.to_mesh(mesh)
    bm.free()
    add_mesh(scene, mesh, mat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("work"))
    parser.add_argument("--width", type=int, default=2480)
    parser.add_argument("--samples", type=int, default=24)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    data = np.load(args.work / "population.npz", allow_pickle=True)
    x, y = data["x"], data["y"]
    x0, y0, x1, y1 = data["bounds"]
    span = max(x1 - x0, y1 - y0)
    density = data["population"] / data["area"]
    height = span * (0.0002 + 0.125 * density / density.max())
    srgb = np.stack([np.interp(np.log10(np.maximum(1, density)), STOPS, c) for c in RAMP.T], axis=1)
    rgb = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    colors = np.c_[rgb, np.ones(len(x))]
    mat = material("Population density")
    for start in range(0, len(x), 16000):
        section = slice(start, start + 16000)
        add_hexagons(scene, x[section], y[section], height[section], colors[section], mat)

    thickness = 0.0024 * span
    land = material("Low-density land", (0.680, 0.019, 0.021))
    for ring in data["rings"]:
        add_land(scene, ring, thickness, land)
    bpy.ops.mesh.primitive_plane_add(size=8 * span, location=(0, 0, -thickness))
    bpy.context.object.data.materials.append(material("Warm base", (0.92, 0.72, 0.50)))

    sun = bpy.data.lights.new("Low sun", "SUN")
    sun.energy = 6.0
    sun.angle = math.radians(0.6)
    sun.color = (1, 0.93, 0.84)
    light = bpy.data.objects.new("Sun", sun)
    scene.collection.objects.link(light)
    azimuth, elevation = map(math.radians, (282, 15))
    light.rotation_euler = Vector((math.sin(azimuth) * math.cos(elevation),
                                   math.cos(azimuth) * math.cos(elevation),
                                   math.sin(elevation))).to_track_quat("Z", "Y").to_euler()
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.65, 0.85, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35

    left, right = x0 - 0.055 * span, x1 + 0.125 * span
    bottom, top = y0 - 0.055 * span, y1 + 0.065 * span
    camera = bpy.data.cameras.new("Plan-oblique camera")
    camera.type = "ORTHO"
    camera.ortho_scale = right - left
    camera.sensor_fit = "HORIZONTAL"
    camera.clip_end = 20 * span
    obj = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(obj)
    scene.camera = obj
    tilt = math.radians(50)
    distance = 4 * span
    obj.location = ((left + right) / 2, (bottom + top) / 2 - distance * math.sin(tilt),
                    distance * math.cos(tilt))
    obj.rotation_euler = (tilt, 0, 0)
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width * (top - bottom) / (right - left))
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1 / math.cos(tilt)
    scene.render.pixel_aspect_y = 1
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str((args.work / "scene.png").resolve())
    bpy.context.view_layer.update()
    places = json.loads((args.work / "places.json").read_text(encoding="utf-8"))
    anchors = {}
    for name, (lon_km, lat_km) in places.items():
        anchor = world_to_camera_view(scene, obj, Vector((lon_km, lat_km, 0)))
        anchors[name] = (anchor.x * scene.render.resolution_x, (1 - anchor.y) * scene.render.resolution_y)
    (args.work / "anchors.json").write_text(json.dumps(anchors), encoding="utf-8")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
