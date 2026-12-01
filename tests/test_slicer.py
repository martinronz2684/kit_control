import json
import math
import os
import tempfile
import threading
import unittest
import urllib.request

import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "desktop"))

os.environ.setdefault("KIT_STATE_DIR", tempfile.mkdtemp(prefix="kitd-test-"))
os.environ["KIT_PROFILE_DIR"] = tempfile.mkdtemp(prefix="kit-prof-")

from kitctl import pjob  # noqa: E402
from kitslice import polygon as G, profiles, stl  # noqa: E402
from kitslice.job import make_job  # noqa: E402
from kitslice.scene import Part, Scene  # noqa: E402
from kitslice.slicer import SliceSettings, slice_mesh  # noqa: E402


def box(w, d, h, x=0.0, y=0.0, z=0.0):
    v = np.array([[x + a, y + b, z + c] for a in (0, w) for b in (0, d) for c in (0, h)], float)
    f = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
         (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
    return v[np.array(f)]


class PolygonTest(unittest.TestCase):
    def test_orient_and_offset(self):
        outer = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)[::-1]   # im Uhrzeigersinn geliefert
        hole = np.array([[4, 4], [6, 4], [6, 6], [4, 6]], float)
        o, h = G.orient([outer, hole])
        self.assertGreater(G.area(o), 0)
        self.assertLess(G.area(h), 0)
        oo, hh = G.offset([o, h], 0.5)
        self.assertAlmostEqual(G.area(oo), 81.0, places=6)     # 9 x 9
        self.assertAlmostEqual(-G.area(hh), 9.0, places=6)     # Loch wächst auf 3 x 3

    def test_offset_collapses_thin_part(self):
        thin = G.orient([np.array([[0, 0], [10, 0], [10, 0.3], [0, 0.3]], float)])[0]
        self.assertIsNone(G.offset_loop(thin, 0.2))

    def test_hatch_grid_and_order(self):
        sq = G.orient([np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)])
        segs = G.hatch(sq, 1.0, 0.0)
        ys = [s[1] for s in segs]
        self.assertEqual(ys, sorted(ys, reverse=True))          # von oben nach unten
        self.assertEqual(ys[0], 9.0)                            # festes Raster y = k * Abstand
        self.assertGreater(segs[0][0], segs[0][2])               # erste Linie von rechts nach links
        self.assertLess(segs[1][0], segs[1][2])                  # dann Zickzack
        self.assertEqual(len(segs), 10)                          # y = 0 .. 9 (halboffen)


class SlicerTest(unittest.TestCase):
    def test_box_pa12(self):
        s = SliceSettings.from_profile(profiles.get("pa12"))
        layers = slice_mesh(box(20, 10, 1, -10, -5), s)
        self.assertEqual(len(layers), 10)
        c = layers[0].contours
        self.assertEqual(len(c), 1)
        self.assertAlmostEqual(c[0][:, 0].max(), 9.8, places=6)  # 0,2 mm Kontur nach innen
        h = np.array(layers[0].hatches)
        self.assertLessEqual(np.abs(h[:, [0, 2]]).max(), 9.75 + 1e-6)   # 0,25 mm Füllversatz
        # Winkel reihum 45°, -45°, -135°, 135°
        d0 = h[0, 2:] - h[0, :2]
        d1 = np.array(layers[1].hatches[0][2:]) - np.array(layers[1].hatches[0][:2])
        self.assertAlmostEqual(math.degrees(math.atan2(d0[1], d0[0])) % 180, 45, places=3)
        self.assertAlmostEqual(math.degrees(math.atan2(d1[1], d1[0])) % 180, 135, places=3)

    def test_job_roundtrip_and_empty_layers(self):
        # zwei Quader in einem Netz mit 3 mm Lücke. Wie Central: der untere bekommt an seiner
        # Oberseite (genau auf der Schichtgrenze z = 1,0) eine eigene Schicht, dann 29 leere
        # Schichten (Central schreibt nur 20), oben 10 Schichten (nichts über der Oberkante)
        tris = np.concatenate([box(5, 5, 1), box(5, 5, 1, 0, 0, 4)])
        p = Part("t", tris)
        sc = Scene([p])
        data, meta, layers = make_job(sc, profiles.get("pa12"))
        self.assertEqual(len(layers), 50)
        self.assertEqual(meta["layers"], 11 + 20 + 10)
        idx = pjob.index(data)
        self.assertEqual(idx["z_um"][:3], [100, 200, 300])
        self.assertEqual(idx["z_um"][-1], 4100)

    def test_scene_arrange_and_problems(self):
        sc = Scene([Part("a", box(40, 40, 5)), Part("b", box(40, 40, 5)), Part("c", box(40, 40, 5))])
        self.assertTrue(sc.arrange())
        self.assertEqual(sc.problems(), [])
        sc.parts[1].x = sc.parts[0].x
        sc.parts[1].y = sc.parts[0].y
        self.assertTrue(any("überlappen" in m for m in sc.problems()))
        big = Scene([Part("x", box(120, 10, 5))])
        self.assertTrue(any("außerhalb" in m for m in big.problems()))

    def test_stl_roundtrip(self):
        f = os.path.join(tempfile.mkdtemp(), "b.stl")
        stl.save_binary(box(3, 4, 5), f)
        self.assertEqual(stl.load(f).shape, (12, 3, 3))


class NestTest(unittest.TestCase):
    def test_nest_stacks_and_stays_in_ideal_area(self):
        sc = Scene([Part(f"b{i}", box(40, 30, 15)) for i in range(6)])
        self.assertTrue(sc.nest())
        self.assertEqual(sc.problems(), [])
        self.assertEqual(sc.notes(), [])
        self.assertLessEqual(max(p.bbox()[1][2] for p in sc.parts), 33.01)   # niedriger als gestapelt
        for p in sc.parts:
            lo, hi = p.bbox()
            self.assertGreaterEqual(lo[0], -45.01); self.assertLessEqual(hi[0], 45.01)

    def test_nest_only_new_keeps_old(self):
        a = Part("a", box(30, 30, 10))
        sc = Scene([a])
        a.x, a.y = 10.0, 10.0
        b = Part("b", box(30, 30, 10))
        sc.add(b)
        sc.nest(only=[b])
        self.assertEqual((a.x, a.y), (10.0, 10.0))
        self.assertEqual(sc.problems(), [])

    def test_collision_columns(self):
        sc = Scene([Part("a", box(20, 20, 10)), Part("b", box(20, 20, 10))])
        self.assertTrue(sc.collisions())
        sc.parts[1].z_lift = 11
        self.assertFalse(sc.collisions())


class OrientTest(unittest.TestCase):
    def test_flat_plate_stands_up_in_quality_mode(self):
        from kitslice import packing
        sc = Scene([Part("platte", box(70, 50, 3))])
        packing.auto_pack(sc, time_budget=0.5, quality_w=1.0)
        self.assertGreater(sc.parts[0].size()[2], 20)          # nicht flach liegend (Verzug)

    def test_no_empty_layers(self):
        from kitslice import packing
        sc = Scene([Part(f"b{i}", box(30 + i * 3, 25, 10 + i * 4)) for i in range(7)])
        r = packing.auto_pack(sc, time_budget=1.0)
        self.assertEqual(r["empty_mm"], 0.0)
        self.assertEqual(sc.problems(), [])


class PackTest(unittest.TestCase):
    def test_auto_pack_and_fill(self):
        from kitslice import packing
        sc = Scene([Part(f"b{i}", box(40, 30, 15)) for i in range(4)] + [Part("stab", box(70, 8, 8))])
        r = packing.auto_pack(sc, time_budget=1)
        self.assertTrue(r["ok"])
        self.assertEqual(sc.problems(), [])
        self.assertLessEqual(r["height"], 40)
        n = packing.fill(sc, sc.parts[-1], limit=5)
        self.assertEqual(n, 5)
        self.assertEqual(sc.problems(), [])

    def test_locked_part_stays(self):
        from kitslice import packing
        a = Part("a", box(20, 20, 10), x=5.0, y=5.0, lock_pos=True)
        sc = Scene([a, Part("b", box(20, 20, 10))])
        packing.auto_pack(sc, time_budget=0.5)
        self.assertEqual((a.x, a.y, a.z_lift), (5.0, 5.0, 0.0))
        self.assertEqual(sc.problems(), [])


class StrategyTest(unittest.TestCase):
    def test_strategies_run_and_change_output(self):
        base = profiles.validate(profiles.get("pa12"))
        sc = Scene([Part("b", box(20, 20, 2))])
        d0, m0, _ = make_job(sc, base)
        d1, m1, L = make_job(sc, profiles.validate(dict(base, skin_layers=3, core_spacing_um=360, island_mm=5,
                                                         hatch_angle_step_deg=67, optimize_path=True,
                                                         contour_first=False, shrink_pct={"x": 1, "y": 1, "z": 0})))
        self.assertNotEqual(d0, d1)
        self.assertAlmostEqual(m1["bbox"][2] - m1["bbox"][0], (20 * 1.01) - 0.4, places=1)
        with self.assertRaises(ValueError):
            profiles.validate(dict(base, core_spacing_um=50))


class OffsetRobustTest(unittest.TestCase):
    def test_offset_never_leaves_shape(self):
        rng = np.random.default_rng(3)
        for _ in range(2000):
            n = int(rng.integers(5, 40))
            t = np.sort(rng.random(n)) * 2 * np.pi
            r = 2 + rng.random(n) * 3
            poly = G.orient([np.stack([np.cos(t) * r, np.sin(t) * r], 1)])[0]
            q = G.offset_loop(poly, 0.2)
            if q is not None:
                self.assertTrue(np.isfinite(q).all())
                self.assertLessEqual(np.abs(q).max(), np.abs(poly).max() + 0.8 + 1e-6)


class BigMeshTest(unittest.TestCase):
    def test_many_vertices_closed_contours(self):
        # > 46341 Eckpunkte: Kantenschlüssel passen nicht mehr in int32 (früher zerfielen die Konturen)
        u, v = np.meshgrid(np.linspace(0, np.pi, 180), np.linspace(0, 2 * np.pi, 360))
        P = np.stack([np.sin(u) * np.cos(v) * 15, np.sin(u) * np.sin(v) * 15, np.cos(u) * 15 + 15], -1)
        a, b, c, d = P[:-1, :-1], P[1:, :-1], P[1:, 1:], P[:-1, 1:]
        T = np.concatenate([np.stack([a, b, c], -2).reshape(-1, 3, 3), np.stack([a, c, d], -2).reshape(-1, 3, 3)])
        sc = Scene([Part("kugel", T), Part("kugel2", T, x=40.0)])
        _, m, L = make_job(sc, profiles.validate(profiles.get("pa12")))
        mid = L[len(L) // 2]
        self.assertEqual(len(mid.contours), 2)
        self.assertGreater(len(mid.hatches), 100)


class ThinWallTest(unittest.TestCase):
    def test_thin_wall_kept(self):
        sc = Scene([Part("wand", box(30, 0.3, 2))])
        _, m, _ = make_job(sc, profiles.validate(profiles.get("pa12")))
        self.assertGreater(m["vectors"], 0)


class ProfileTest(unittest.TestCase):
    def test_save_derive_validate(self):
        p = profiles.derive("pa12", "Mein PA12 schwarz")
        p["hatch_spacing_um"] = 100
        p["lamps"] = {"left": 80, "right": 100, "front": 100}
        saved = profiles.save(p)
        self.assertEqual(profiles.get(saved["id"])["hatch_spacing_um"], 100)
        with self.assertRaises(ValueError):
            profiles.save(dict(saved, hatch_spacing_um=5))
        with self.assertRaises(ValueError):
            profiles.save(profiles.get("pa12"))
        profiles.delete(saved["id"])


class UploadTest(unittest.TestCase):
    def test_upload_without_kit(self):
        from http.server import ThreadingHTTPServer
        from kitd import server
        from kitslice.net import Pi
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            data = pjob.build_central([([[(0, 0), (5, 0), (5, 5)]], [(1, 1, 4, 1)])], 0.1)
            r = Pi("127.0.0.1", srv.server_address[1]).send_job(data, "Test ä", profiles.get("pa12"), start=True)
            self.assertTrue(r["ok"])
            self.assertFalse(r["started"])                        # kein Kit verbunden
            self.assertIn("Kein Kit", r["start_error"])
            self.assertEqual(r["job"]["name"], "Test ä")
            self.assertEqual(r["job"]["profile"]["temps"]["surface_print"], 170)
            st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/state").read())
            self.assertIn("connected", st)
        finally:
            srv.shutdown()

def obox(w, d, h, x=0.0, y=0.0, z=0.0):
    """Quader mit nach außen zeigenden Flächen (wie eine echte STL)."""
    return box(w, d, h, x, y, z)[:, ::-1]


class CentralRulesTest(unittest.TestCase):
    """Regeln, die am echten Central 1.2.0 gemessen wurden (Schnitte an den Schichtgrenzen)."""

    def sec(self, tris):
        from kitslice.central import part_sections
        return part_sections(tris, 0.1)

    @staticmethod
    def area(loops):
        return abs(sum(G.area(l) for l in G.orient([np.asarray(l) for l in loops])))

    def test_box_layers_from_bottom(self):
        r = self.sec(obox(20, 20, 1))
        self.assertEqual(sorted(r), list(range(10)))             # 0,0 … 0,9; Oberseite bekommt keine Schicht
        self.assertAlmostEqual(self.area(r[0]), 400.0, places=3)  # Boden bei z = 0 gehört zur Schicht 0

    def test_unaligned_top_keeps_material(self):
        # Central verliert hier durch einen Fehler die oberste Schicht (5,0 … 5,03 mm) – wir nicht
        self.assertEqual(len(self.sec(obox(20, 20, 5.03))), 51)

    @staticmethod
    def extrude(profile, depth):
        """Profil in der XZ-Ebene entlang y extrudieren -> geschlossene Hülle mit Normalen nach außen."""
        P = np.asarray(profile, float)
        T = []
        for i in range(1, len(P) - 1):
            a, b, c = P[0], P[i], P[i + 1]
            T.append([[a[0], 0, a[1]], [b[0], 0, b[1]], [c[0], 0, c[1]]])
            T.append([[a[0], depth, a[1]], [c[0], depth, c[1]], [b[0], depth, b[1]]])
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            q = np.array([[a[0], 0, a[1]], [b[0], 0, b[1]], [b[0], depth, b[1]], [a[0], depth, a[1]]])
            T += [q[[0, 2, 1]], q[[0, 3, 2]]]
        T = np.array(T, float)
        if np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])).sum() < 0:
            T = T[:, ::-1]
        return T

    def test_flat_faces_on_plane_are_drawn(self):
        # Flache Flächen genau auf der Ebene zeichnet Central mit – nach oben wie nach unten zeigend
        step = self.extrude([(0, 0), (30, 0), (30, 2), (10, 2), (10, 3), (0, 3)], 30)
        over = self.extrude([(10, 0), (20, 0), (20, 2), (30, 2), (30, 3), (0, 3), (0, 2), (10, 2)], 30)
        self.assertAlmostEqual(self.area(self.sec(step)[20]), 900.0, places=2)
        self.assertAlmostEqual(self.area(self.sec(step)[21]), 300.0, places=2)
        self.assertAlmostEqual(self.area(self.sec(over)[19]), 300.0, places=2)
        self.assertAlmostEqual(self.area(self.sec(over)[20]), 900.0, places=2)

    def test_wrong_layer_at_vertex_plane_is_repaired(self):
        # Fingerhut-Fehler: An Ebenen mit Eckpunkten erzeugt Centrals Verfahren je nach Drehung falsche Umrisse
        # (offene Wand geschlossen, Schicht fehlt). Solche Schichten werden gegen einen robusten Schnitt geprüft.
        from kitslice import central as C
        t = obox(20, 10, 3)
        tris = np.asarray(t, np.float64).reshape(-1, 3, 3)
        m = C._Mesh(tris)
        good = C.part_sections(tris, 0.1)
        res = {k: list(v) for k, v in good.items()}
        res[29] = [np.array([[0, 0], [3, 0], [3, 3.0]])]          # kaputt: falscher Umriss
        res.pop(15, None)                                         # Schicht fehlt (keine Eckpunkte -> bleibt weg)
        C._repair_on_plane(tris, m, np.float32(0.1), res)
        self.assertAlmostEqual(self.area(res[29]), 200.0, places=1)   # Oberkante: Eckpunkte bei z = 3,0
        self.assertNotIn(15, res)
        self.assertAlmostEqual(self.area(res[0]), self.area(good[0]), places=6)   # flacher Boden unverändert

    def test_slanted_cut_at_boundary(self):
        a = np.array([[0, 0, 0], [20, 0, 0], [20, 20, 0], [0, 20, 0]], float)
        t = np.array([10, 10, 5.0])
        tris = [a[[0, 2, 1]], a[[0, 3, 2]]] + [np.array([a[i], a[(i + 1) % 4], t]) for i in range(4)]
        r = self.sec(np.array(tris))
        pts = np.vstack(r[10])                                   # Schicht 10 = Schnitt genau bei z = 1,0
        self.assertAlmostEqual(pts[:, 0].max() - pts[:, 0].min(), 16.0, places=4)

    def test_layer_height_is_boundary(self):
        s = SliceSettings.from_profile(profiles.get("pa12"))
        layers = slice_mesh(obox(20, 10, 1, -10, -5), s)
        self.assertEqual([round(L.z, 3) for L in layers[:3]], [0.0, 0.1, 0.2])

class LayerTimeFitTest(unittest.TestCase):
    def test_fit_recoat_and_laser_factor(self):
        from kitslice.job import fit_layer_times, estimate_seconds
        rng = np.random.default_rng(1)
        rows = []
        for i in range(200):
            scan, jump, v = rng.uniform(500, 6000), rng.uniform(100, 800), 650.0
            rows.append([i, 48 + 1.3 * scan / v + jump / 2000 + rng.normal(0, 1.5), scan, jump, v])
        rows[50][1] = 900                                   # Pause am Kit – darf nicht mitzählen
        m = fit_layer_times([{"rows": rows}])
        self.assertAlmostEqual(m["recoat_s"], 48, delta=1.5)
        self.assertAlmostEqual(m["scan_k"], 1.3, delta=0.05)
        t = estimate_seconds({"est_scan_m": 0, "est_jump_m": 0, "layers": 100}, 650, m["recoat_s"], scan_k=m["scan_k"])
        self.assertAlmostEqual(t, 100 * m["recoat_s"], places=3)
        self.assertIsNone(fit_layer_times([{"rows": rows[:10]}]))   # zu wenig Schichten

def cup(w=34, h=30, t=2):
    """Oben offener Becher aus dicht aneinanderliegenden Quadern."""
    return np.concatenate([obox(w, w, t), obox(t, w, h - t, 0, 0, t), obox(t, w, h - t, w - t, 0, t),
                           obox(w - 2 * t, t, h - t, t, 0, t), obox(w - 2 * t, t, h - t, t, w - t, t)])


class NestingTest(unittest.TestCase):
    def test_true_shape_keeps_cavity_free(self):
        from kitslice.scene import dexels, dexels_overlap
        c = dexels(cup(), 0.5)
        inside = dexels(obox(10, 10, 10, 12, 12, 6), 0.5)
        self.assertFalse(dexels_overlap(c, inside))            # Klotz im Becher berührt nichts
        self.assertTrue(dexels_overlap(c, dexels(obox(10, 10, 10, 12, 12, 0), 0.5)))   # im Boden: ja

    def test_small_parts_go_into_cups_without_interlocking(self):
        from kitslice import packing
        parts = [Part(f"becher{i}", cup(), lock_orient=True) for i in range(4)] + \
                [Part(f"klotz{i}", obox(14, 14, 14)) for i in range(4)]
        sc = Scene(parts)
        r = packing.auto_pack(sc, time_budget=2.0)
        self.assertEqual(sc.problems(), [])
        self.assertLessEqual(r["height"], 30.5)                # alles in einer Lage: Klötze in den Bechern
        self.assertEqual(r["empty_mm"], 0.0)

    def test_arranging_again_never_gets_worse(self):
        from kitslice import packing
        sc = Scene([Part(f"b{i}", obox(20 + i * 4, 18, 10 + i * 3), lock_orient=(i % 2 == 0)) for i in range(7)])
        h1 = packing.auto_pack(sc, time_budget=1.0)["height"]
        h2 = packing.auto_pack(sc, time_budget=0.3)["height"]   # kurzer Lauf: darf trotzdem nicht höher werden
        self.assertLessEqual(h2, h1 + 1e-6)
        self.assertEqual(sc.problems(), [])

class CalibrationPartTest(unittest.TestCase):
    def test_mesh_is_watertight_and_first_layer_is_full(self):
        """Wie Central: Schicht 1 (Z 0,1) enthält schon den Boden – vorher blieb sie leer (T-Stöße im Netz)."""
        from collections import Counter
        from kitcontrol.core import calibration_mesh
        from kitslice.central import part_sections
        m = calibration_mesh()
        e = Counter()
        for tri in m:
            for a, b in ((0, 1), (1, 2), (2, 0)):
                e[(tuple(tri[a]), tuple(tri[b]))] += 1
        self.assertFalse([k for k, n in e.items() if e.get((k[1], k[0]), 0) != n])   # keine offenen Kanten
        vol = np.einsum("ij,ij->i", m[:, 0], np.cross(m[:, 1], m[:, 2])).sum() / 6
        self.assertAlmostEqual(vol, 40 * 40 * 5 - 30 * 30 * 5 - 5 * 5 * 1)
        s = part_sections(m, 0.1)
        self.assertEqual(sorted(s)[0], 0)
        self.assertEqual(len(s[0]), 2)                              # außen + innen schon in der ersten Schicht



class FreeRotateTest(unittest.TestCase):
    """Drehringe in der 3D-Ansicht: Drehung um eine Weltachse wird zu Gieren/Nicken/Rollen."""

    def test_rotate_about_world_axes(self):
        import random
        from kitcontrol.core import AppCore, euler_zyx
        from kitslice.scene import Part, _rotation
        core = AppCore.__new__(AppCore)
        core.scene, core.undo_stack, core.redo_stack, core.selected, core.multi, core.job = Scene(), [], [], 0, [], None
        core._push = lambda: None
        p = Part("Würfel", box(10, 20, 30))
        core.scene.add(p)
        random.seed(3)
        R = _rotation(0, 0, 0)
        for _ in range(25):
            axis, deg = random.choice("xyz"), random.uniform(-180, 180)
            core.rotate_axis_sel(axis, deg)
            a = math.radians(deg)
            c, s = math.cos(a), math.sin(a)
            A = {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]
            R = np.array(A) @ R
            self.assertLess(np.abs(_rotation(p.rot_x, p.rot_y, p.rot_z) - R).max(), 1e-3)
        p.lock_orient = True
        before = (p.rot_x, p.rot_y, p.rot_z)
        core.rotate_axis_sel("x", 30)
        self.assertEqual((p.rot_x, p.rot_y, p.rot_z), before)          # Lage gesperrt
        self.assertEqual(euler_zyx(_rotation(10, 90, 20))[1], 90.0)     # senkrecht gekippt


class BuildAreaTest(unittest.TestCase):
    """Einstellung „Bauraum“: 110 mm Standard, erweitert bis 120 mm."""

    def tearDown(self):
        from kitslice import scene as SC
        SC.set_build(110)
        SC.set_ideal(90, 110)

    def test_extended_area(self):
        from kitslice import scene as SC
        self.assertEqual(SC.set_build(150), 120.0)
        self.assertEqual(SC.set_build(100), 110.0)
        SC.set_build(120)
        sc = Scene()
        self.assertEqual(sc.size_mm, 120.0)
        p = Part("Platte", box(116, 20, 3))
        sc.add(p)
        self.assertEqual(sc.problems(), [])                         # passt in 120 mm
        sc.size_mm = SC.set_build(110)
        self.assertTrue(any("außerhalb des Bauraums" in m for m in sc.problems()))
        SC.set_build(120)
        SC.set_ideal(118, 110)
        self.assertEqual(SC.IDEAL_XY, 118.0)
        SC.set_build(110)                                           # idealer Bereich schrumpft mit
        self.assertEqual(SC.IDEAL_XY, 110.0)


class ThinWallOffsetTest(unittest.TestCase):
    """Wand dünner als zwei Versätze (Fingerhut, unterste Schichten): versetzte Außen- und Lochkontur kreuzen
    sich – das darf keine dünnen Brücken über der Öffnung ergeben, die Wand ist dann offen."""

    def test_thin_wall_opens(self):
        rect = np.array([[-5.5, -4], [5.5, -4], [5.5, 4], [-5.5, 4]], float)
        circ = np.array([[3.75 * math.cos(a), 3.75 * math.sin(a)] for a in np.linspace(0, 2 * math.pi, 120, endpoint=False)])
        out = G.offset(G.orient([rect, circ]), 0.2)
        self.assertEqual(len(out), 2)                                  # zwei Halbmonde statt Ring mit Brücken
        self.assertTrue(all(G.area(l) > 0 for l in out))
        for i, a in enumerate(out):                                    # keine Kreuzungen mehr
            for b in out[i + 1:]:
                self.assertEqual(G._crossings(a, b), [])

    def test_crossing_loops_resolved_exactly(self):
        rect = np.array([[-5.5, -4], [5.5, -4], [5.5, 4], [-5.5, 4]], float)
        r = 4.3
        hole = np.array([[r * math.cos(a), r * math.sin(a)] for a in np.linspace(0, 2 * math.pi, 2000, endpoint=False)])[::-1]
        res = G.resolve([rect, hole])
        seg = r * r * math.acos(4 / r) - 4 * math.sqrt(r * r - 16)
        want = (88 - (math.pi * r * r - 2 * seg)) / 2
        self.assertEqual(len(res), 2)
        for l in res:
            self.assertAlmostEqual(G.area(l), want, places=2)

    def test_untouched_without_crossings(self):
        loops = G.orient([np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float),
                          np.array([[2, 2], [2, 4], [4, 4], [4, 2]], float)])
        self.assertIs(G.resolve(loops), loops)

if __name__ == "__main__":
    unittest.main()


class MicroSpikeOffsetTest(unittest.TestCase):
    """Fast zusammenfallende Eckpunkte (Zickzack im Bereich von 1/100 µm) aus dem Schnitt dürfen beim Versatz
    keine Spitze nach außen ziehen (gesehen im Projekt indx_docks, Schicht 174)."""

    def test_offset_stays_inside(self):
        from kitslice import polygon as G
        p = np.array([[5, 9], [-1, 9], [-1, 1.34], [0, 0], [-1.478e-5, -2.289e-5], [1.478e-5, -4.816e-5],
                      [0.2215, -0.1485], [5, -2]], dtype=float)
        p = G.orient([p])[0]
        q = G.offset_loop(p, 0.2)
        self.assertIsNotNone(q)
        self.assertEqual(len(G._crossings(q, q, same=True)), 0)
        self.assertTrue((G._winding(q, [p]) > 0).all())


class SelfCrossingSectionTest(unittest.TestCase):
    """Ein Umriss, der sich selbst kreuzt, ist falsch verbunden: Die Schicht wird robust nachgeschnitten,
    auch wenn sie nicht auf einer Ebene mit Eckpunkten liegt (gesehen in indx_docks, Schicht 125)."""

    def test_crossed_loop_is_replaced(self):
        from kitslice import central as C
        from kitslice import polygon as G
        v = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 5.05)], float)
        f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
             (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
        t = v[np.array(f)].astype(np.float32)
        m = C._Mesh(t.astype(np.float64))
        bow = np.array([[0, 0], [10, 10], [10, 0], [0, 10]], float)      # Schleife über Kreuz
        res = {20: [bow]}
        C._repair_on_plane(t.astype(np.float64), m, 0.1, res)
        loops = res[20]
        self.assertEqual(len(loops), 1)
        self.assertEqual(len(G._crossings(loops[0], loops[0], same=True)), 0)
        self.assertAlmostEqual(abs(G.area(loops[0])), 100.0, delta=0.5)
