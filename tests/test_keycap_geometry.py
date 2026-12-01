import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import cadquery as cq


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "src" / "backend"
TEMPLATE_DIR = REPO_ROOT / "templates" / "think"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from keycap_generator.export2Disk.variable_height import (  # noqa: E402
    generate_adaptive_layer_heights,
)
from keycap_generator.legends import generate_legends  # noqa: E402
from keycap_generator.profiles.profiles import generate_keycap  # noqa: E402
from keycap_generator.shapes import poly_keycap  # noqa: E402
from keycap_generator.stems import stem_box_cherry  # noqa: E402
from keycap_generator.utilities import (  # noqa: E402
    JSON_TEMPLATE_KEYS,
    KEYCAP_ID,
    KeyUnit,
    Tasks,
    checkForFont,
)


def _keycap_solid(assembly: cq.Assembly) -> cq.Workplane:
    return assembly.objects[KEYCAP_ID].obj


class KeycapGeometryTests(unittest.TestCase):
    def assert_single_valid_solid(self, workplane: cq.Workplane) -> None:
        self.assertEqual(len(workplane.solids().vals()), 1)
        self.assertTrue(workplane.val().isValid())

    def test_poly_keycap_default_wall_thickness_inward(self):
        assembly = poly_keycap(
            heightZ=7.4,
            widthU=KeyUnit.U1,
            heightU=KeyUnit.U1,
            dish_thickness=3.0,
            top_difference=6.0,
            stem_inside_tolerance=0.18,
            cross_height=4.0,
            preprocessing=False,
        )

        keycap = _keycap_solid(assembly)
        self.assert_single_valid_solid(keycap)

        bbox = keycap.val().BoundingBox()
        self.assertLessEqual(bbox.xlen, 18.42)
        self.assertLessEqual(bbox.ylen, 18.42)

    def test_profiles_and_stabilizers(self):
        cases = [
            ("think", KeyUnit.U1, KeyUnit.U1),
            ("dsa", KeyUnit.U1, KeyUnit.U1),
            ("dcs", KeyUnit.U1, KeyUnit.U1),
            ("think", KeyUnit.U225, KeyUnit.U1),
        ]

        for profile, width_u, height_u in cases:
            with self.subTest(profile=profile, width_u=width_u, height_u=height_u):
                assembly, _ = generate_keycap(
                    key_profile=profile,
                    widthU=width_u,
                    heightU=height_u,
                    stem_inside_tolerance=0.18,
                    row=1,
                    preprocessing=False,
                )
                self.assert_single_valid_solid(_keycap_solid(assembly))

    def test_iso_enter_solid(self):
        assembly, _ = generate_keycap(
            key_profile="think",
            widthU=KeyUnit.ISO_ENTER,
            heightU=KeyUnit.U1,
            stem_inside_tolerance=0.18,
            row=1,
            preprocessing=False,
        )

        self.assert_single_valid_solid(_keycap_solid(assembly))

    def test_stem_box_cherry(self):
        stem = stem_box_cherry(
            cross_height=4.0,
            stem_height=4.5,
            stem_inset=0.5,
        )

        self.assert_single_valid_solid(stem)

    def test_embossed_and_carved_legends_on_dished_cap(self):
        font_path = checkForFont(str(TEMPLATE_DIR), "ChakraPetch-Bold.ttf")
        self.assertIsNotNone(font_path)

        legend_list = [
            {
                "legend": "A",
                "fontPath": font_path,
                "font_size": 5,
                "trans": (0.0, 0.0, 0.0),
                "rotation": (0.0, 0.0, 0.0),
                "halign": "center",
                "valign": "center",
            }
        ]
        legend_height = 0.5

        results_by_task = {}
        for task in (Tasks.CARVED, Tasks.MULTI, Tasks.EMBOSSED):
            assembly, key_height = generate_keycap(
                key_profile="dsa",
                widthU=KeyUnit.U1,
                heightU=KeyUnit.U1,
                stem_inside_tolerance=0.18,
                row=1,
                preprocessing=False,
            )
            keycap = _keycap_solid(assembly)
            legend = generate_legends(legend_height, legend_list)
            self.assertIsNotNone(legend)

            legend_pos_z = key_height - legend_height
            if task is Tasks.CARVED:
                cut_shapes = list(
                    legend.translate((0, 0, legend_pos_z)).solids().vals()
                )
                cut_shapes.extend(
                    legend.translate((0, 0, legend_pos_z + 0.5)).solids().vals()
                )
                result = keycap.cut(cq.Workplane("XY").newObject(cut_shapes))
            elif task is Tasks.MULTI:
                assy_legend = legend.translate((0, 0, legend_pos_z))
                cut_shapes = list(assy_legend.solids().vals())
                cut_shapes.extend(
                    assy_legend.translate((0, 0, 0.5)).solids().vals()
                )
                result = keycap.cut(cq.Workplane("XY").newObject(cut_shapes))
            else:
                embed = 1.5
                step = min(max(legend_height * 0.8, 0.05), 0.5)
                slice_shapes = []
                slice_z = key_height - embed
                while slice_z < key_height - 1e-6:
                    slice_shapes.extend(
                        legend.translate((0, 0, slice_z)).solids().vals()
                    )
                    slice_z += step
                slice_shapes.extend(
                    legend.translate((0, 0, legend_pos_z)).solids().vals()
                )
                result = keycap.union(cq.Workplane("XY").newObject(slice_shapes))

            results_by_task[task] = result

        for task in (Tasks.CARVED, Tasks.EMBOSSED):
            with self.subTest(task=task.value):
                self.assert_single_valid_solid(results_by_task[task])

    def test_adaptive_layer_heights_single_and_compound(self):
        single = cq.Workplane("XY").box(
            10, 10, 5, centered=(True, True, False)
        )
        single_heights = generate_adaptive_layer_heights(single)

        box = cq.Workplane("XY").box(
            10, 10, 5, centered=(True, True, False)
        ).val()
        cylinder = (
            cq.Workplane("XY")
            .transformed(offset=(15, 0, 0))
            .cylinder(6, 3, centered=(True, True, False))
            .val()
        )
        compound = cq.Workplane("XY").newObject([box, cylinder])
        compound_heights = generate_adaptive_layer_heights(compound)

        for heights in (single_heights, compound_heights):
            self.assertTrue(heights)
            self.assertFalse(any(height < 0 for height in heights))
            positive_heights = [height for height in heights if height > 0]
            self.assertTrue(positive_heights)

    def test_template_keys_and_export_zip_endpoint(self):
        self.assertIn("shift_altgr_layer", JSON_TEMPLATE_KEYS)

        from fastapi.testclient import TestClient

        from app.server import app as fastapi_app

        previous_cache = fastapi_app.state.keycapJobsGeneratedCache
        fastapi_app.state.keycapJobsGeneratedCache = [
            (
                None,
                {
                    "filePath": "generated/tests/dummy.step",
                    "primaryKey": "dummy",
                    "hash": "dummy-hash",
                    "task": Tasks.CARVED.value,
                },
            )
        ]
        self.addCleanup(
            setattr,
            fastapi_app.state,
            "keycapJobsGeneratedCache",
            previous_cache,
        )

        def fake_export_to_disk(*args, **kwargs):
            export_list = kwargs.get("keycapShapeAssemblyList")
            if export_list is None:
                export_list = args[0]

            for _assembly, metadata in export_list:
                path = Path(metadata["filePath"])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fake exported model", encoding="utf-8")

        with patch("app.endpoints.exportToDisk", side_effect=fake_export_to_disk):
            client = TestClient(fastapi_app)
            response = client.post("/export", json={"filename": "test-keycaps"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("application/zip", response.headers["content-type"])
        self.assertIn("filename", response.headers["content-disposition"].lower())

        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertTrue(archive.namelist())


if __name__ == "__main__":
    unittest.main()
