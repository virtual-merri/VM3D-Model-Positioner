# -*- coding: utf-8 -*-
"""
Create a georeferenced 3D Object Scene Layer Package from a VM3D Model Positioner export.

Run with the ArcGIS Pro Python environment:
  python create_slpk_from_positioner.py model.glb model_placement.json output.slpk

Assumptions / limitations:
- GLB local origin (0,0,0) is the intended insertion point.
- GLB axes are suitable for ArcGIS Pro's import convention.
- Automated import supports heading only; non-zero pitch or roll is rejected.
- The input model is assumed to use metres. Set the positioner's scale accordingly.
- Verify the resulting SLPK in a WGS 84 Global Scene before publishing.
"""
import argparse
import json
import os
import re
import sys
import arcpy


def safe_name(value):
    name = re.sub(r"[^A-Za-z0-9_]", "_", value)
    if not name or name[0].isdigit():
        name = "model_" + name
    return name[:60]


def main():
    parser = argparse.ArgumentParser(description="Create a georeferenced SLPK from a Positioner GLB and JSON sidecar.")
    parser.add_argument("glb", help="Input GLB file")
    parser.add_argument("placement_json", help="Placement JSON exported by VM3D Model Positioner")
    parser.add_argument("output_slpk", help="Output .slpk path")
    args = parser.parse_args()

    glb = os.path.abspath(args.glb)
    sidecar = os.path.abspath(args.placement_json)
    slpk = os.path.abspath(args.output_slpk)

    if not os.path.isfile(glb):
        raise FileNotFoundError("GLB not found: " + glb)
    if not os.path.isfile(sidecar):
        raise FileNotFoundError("Placement JSON not found: " + sidecar)
    if not slpk.lower().endswith(".slpk"):
        raise ValueError("Output filename must end in .slpk")

    with open(sidecar, "r", encoding="utf-8") as stream:
        data = json.load(stream)

    if data.get("schema") != "vm3d-model-positioner/1.0":
        raise ValueError("Unsupported placement JSON schema.")

    p = data.get("placement", {})
    lat = float(p["latitudeDegrees"])
    lon = float(p["longitudeDegrees"])
    height = float(p["ellipsoidalHeightMetres"])
    heading = float(p.get("headingDegrees", 0))
    pitch = float(p.get("pitchDegrees", 0))
    roll = float(p.get("rollDegrees", 0))
    scale = float(p.get("uniformScale", 1))

    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude or longitude is outside valid WGS 84 bounds.")
    if scale <= 0:
        raise ValueError("Scale must be greater than zero.")
    if abs(pitch) > 0.0001 or abs(roll) > 0.0001:
        raise ValueError(
            "This automated ArcGIS Pro workflow supports heading only. "
            "Set pitch and roll to 0 in the Positioner, or transform the GLB "
            "geometry in a 3D application before running this script."
        )

    # Import3DObjects applies XY translation in the output feature class coordinate
    # system. For models without embedded spatial reference, ArcGIS Pro uses
    # WGS 1984 Web Mercator (metres). Convert the target WGS84 location accordingly.
    sr_3857 = arcpy.SpatialReference(3857)
    sr_4326 = arcpy.SpatialReference(4326)
    # Match the target ArcGIS Online scene, which reports WKID 3857.
    sr_4979 = arcpy.SpatialReference(3857)
    target_wgs84 = arcpy.PointGeometry(arcpy.Point(lon, lat), sr_4326)
    target_mercator = target_wgs84.projectAs(sr_3857)
    target_x = target_mercator.firstPoint.X
    target_y = target_mercator.firstPoint.Y

    # This MVP assumes the GLB's local insertion origin is exactly 0,0,0.
    # The translation therefore moves that origin to the projected target.
    translate_xy = "{:.8f} {:.8f}".format(target_x, target_y)

    folder = os.path.dirname(slpk) or os.getcwd()
    os.makedirs(folder, exist_ok=True)
    base = os.path.splitext(os.path.basename(slpk))[0]
    gdb = os.path.join(folder, safe_name(base) + "_working.gdb")
    if arcpy.Exists(gdb):
        arcpy.management.Delete(gdb)
    arcpy.management.CreateFileGDB(folder, os.path.basename(gdb))
    feature_class = os.path.join(gdb, safe_name(base))

    arcpy.AddMessage("Importing GLB into a 3D object feature class...")
    arcpy.env.outputCoordinateSystem = sr_3857
    arcpy.management.Import3DObjects(
        [glb],
        feature_class,
        "REPLACE_ALL",
        translate_xy,
        height,
        scale,
        heading
    )

    # Preserve key placement values as attributes for traceability.
    fields = [
        ("source_glb", "TEXT", 255),
        ("latitude", "DOUBLE", None),
        ("longitude", "DOUBLE", None),
        ("ellipsoid_height_m", "DOUBLE", None),
        ("heading_deg", "DOUBLE", None),
        ("scale_factor", "DOUBLE", None)
    ]
    existing = {field.name.lower() for field in arcpy.ListFields(feature_class)}
    for name, field_type, length in fields:
        if name.lower() not in existing:
            if field_type == "TEXT":
                arcpy.management.AddField(feature_class, name, field_type, field_length=length)
            else:
                arcpy.management.AddField(feature_class, name, field_type)

    update_fields = [item[0] for item in fields]

    # 3D Object feature classes require edits to occur inside an edit session.
    # The feature class is in the file geodatabase created above.
    editor = arcpy.da.Editor(gdb)
    editor.startEditing(False, False)
    editor.startOperation()
    try:
        with arcpy.da.UpdateCursor(feature_class, update_fields) as rows:
            for row in rows:
                row[0] = os.path.basename(glb)
                row[1] = lat
                row[2] = lon
                row[3] = height
                row[4] = heading
                row[5] = scale
                rows.updateRow(row)
        editor.stopOperation()
        editor.stopEditing(True)
    except Exception:
        editor.abortOperation()
        editor.stopEditing(False)
        raise

    arcpy.AddMessage("Creating WGS 84 3D Object Scene Layer Package...")
    arcpy.management.Create3DObjectSceneLayerPackage(
        feature_class,
        slpk,
        sr_4979,
        None,
        "DESKTOP"
    )

    arcpy.AddMessage("SLPK created: " + slpk)
    arcpy.AddMessage("Working geodatabase retained for inspection: " + gdb)
    arcpy.AddWarning(
        "Check the SLPK in a WGS 84 Global Scene. This script assumes the GLB origin "
        "is (0,0,0), model units are metres, and the model's local axes are compatible "
        "with the ArcGIS import orientation. Confirm vertical datum behaviour in your "
        "ArcGIS Pro 3.7 installation before relying on elevation-critical results."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        arcpy.AddError(str(exc))
        raise
