"""Run after building the optional Windows worker with GLM."""
import ctypes as c
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from probe_nature import GROUPS, ROOT, check_water
from run_nature import PointKernel, link_asset, load_cpu


class PointKernelTests(unittest.TestCase):
    @patch("run_nature._WORKERS", 4)
    def test_uneven_chunks_shared_parameters_and_null_auxiliary(self):
        count = 32771
        pointer = c.POINTER(c.c_float)
        positions = (c.c_float * (count * 3))()
        output = (c.c_float * count)()
        shared = c.c_float(3)
        for i in range(count):
            positions[3 * i] = i

        def native(n, xyz, factor, result, optional):
            self.assertFalse(optional)
            for i in range(n):
                result[i] = xyz[3 * i] * factor[0]

        kernel = PointKernel(native, (3, 0, 1, 3))
        kernel(count, c.cast(positions, pointer), c.pointer(shared),
               c.cast(output, pointer), pointer())
        self.assertEqual(list(output), [i * 3 for i in range(count)])

    def test_small_batch_stays_serial(self):
        calls = []
        PointKernel(lambda *args: calls.append(args), (1,))(12, None)
        self.assertEqual(calls, [(12, None)])

    def test_worker_error_reaches_caller(self):
        def fail(count, data):
            raise ValueError("failed kernel")
        with self.assertRaisesRegex(ValueError, "failed kernel"):
            PointKernel(fail, (0,))(40000, None)


class WindowsAssetTests(unittest.TestCase):
    def test_directory_copy_without_developer_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "coarse"
            original.mkdir()
            (original / "mask").write_bytes(b"mask")
            target = Path(tmp) / "fine"
            error = PermissionError()
            error.winerror = 1314
            with patch("os.symlink", side_effect=error):
                link_asset(original, target)
            self.assertEqual((target / "mask").read_bytes(), b"mask")

    def test_other_link_errors_propagate(self):
        with patch("os.symlink", side_effect=FileExistsError):
            with self.assertRaises(FileExistsError):
                link_asset("source", "target")


@unittest.skipUnless(sys.platform == "win32" and ROOT.exists(), "requires built Nature libraries")
class NatureTests(unittest.TestCase):
    def test_all_cpu_paths(self):
        for group, names in GROUPS.items():
            for name in names.split():
                with self.subTest(group=group, name=name):
                    lib = load_cpu(f"terrain/lib/cpu/{group}/{name}.so")
                    self.assertTrue(lib._handle)

    def test_parallel_registration_and_serial_override(self):
        path = "terrain/lib/cpu/elements/ground.so"
        with patch.dict(os.environ, NATURE_SERIAL="0"):
            kernel = load_cpu(path).call
            self.assertIsInstance(kernel, PointKernel)
            kernel.argtypes = [c.c_size_t] + [c.POINTER(c.c_float)] * 3
            kernel.restype = None
            self.assertEqual(kernel.native.argtypes, kernel.argtypes)
            self.assertIsNone(kernel.native.restype)
        with patch.dict(os.environ, NATURE_SERIAL="1"):
            self.assertNotIsInstance(load_cpu(path).call, PointKernel)

    def test_separate_element_state(self):
        first = load_cpu("terrain/lib/cpu/elements/waterbody.so")
        second = load_cpu("terrain/lib/cpu/elements/waterbody_1.so")
        self.assertNotEqual(first._handle, second._handle)
        check_water(first)
        check_water(second)

    def test_mesh_indices(self):
        mean = load_cpu("terrain/lib/cpu/meshing/utils.so").facewise_mean
        mean.argtypes = [c.POINTER(c.c_double), c.POINTER(c.c_int32), c.c_int, c.POINTER(c.c_double)]
        mean.restype = None
        result = (c.c_double * 2)()
        mean((c.c_double * 4)(0, 3, 6, 9), (c.c_int32 * 6)(0, 1, 2, 1, 2, 3), 2, result)
        self.assertEqual(list(result), [3, 6])

    def test_reject_unknown_libraries(self):
        for path in ("terrain/lib/cuda/elements/ground.so", "terrain/lib/cpu/utils/missing.so"):
            with self.assertRaises(ValueError):
                load_cpu(path)


if __name__ == "__main__":
    unittest.main()
