import unittest
import numpy as np
import pandas as pd

from hashmap import MyHashMap
from segment_tree import SegmentTree
from algorithms import FlightAlgorithms
from binary_search import check_1, check_2, check_3, solve_1, solve_2, solve_3
from bootstrap_service import bootstrap, bootstrap_ci
from lsh import (build_index, find_candidates, jaccard, FlightLSHIndex,
                 generate_hash_params, signature, estimate_minhash)
from anomalies import detect_anomalies


class StructureTests(unittest.TestCase):
    def test_hashmap_collisions_and_resize(self):
        m = MyHashMap(4)
        for n in (1, 5, 9):
            m.put(n, n * 10)
        m.put(1, 100)
        self.assertEqual(m.capacity, 4)
        m.put(13, 130)
        self.assertEqual(m.capacity, 8)
        self.assertEqual(m.get(1), 100)
        self.assertEqual(m.get(9), 90)
        self.assertTrue(m.remove(5))
        self.assertIsNone(m.get(5))
        self.assertEqual(len(m), 3)

    def test_segment_build_query_update(self):
        st = SegmentTree([2, 5, 1, 4, 3, 7, 6, 8])
        self.assertEqual(st.tree[1], 36)
        self.assertEqual(st.query(2, 6), 21)
        st.update(3, 10)
        self.assertEqual(st.query(0, 7), 42)
        self.assertEqual(st.query(2, 6), 27)
        with self.assertRaises(IndexError):
            st.query(-1, 4)

    def test_integration_segment_and_hash(self):
        df = pd.DataFrame({"Flight_ID": ["FLT1", "FLT2", "FLT3"], "Flight_Duration_Min": [10, 20, 30]})
        service = FlightAlgorithms(df)
        self.assertEqual(service.find("FLT2")["position"], 2)
        self.assertIsNone(service.find("missing"))
        self.assertEqual(service.range_query(1, 3)["total"], 60)
        service.update("FLT2", 50)
        self.assertEqual(service.range_query(1, 3)["total"], 90)
        self.assertEqual(df.iloc[1].Flight_Duration_Min, 20)
        service.reset()
        self.assertEqual(service.range_query(1, 3)["total"], 60)
        self.assertEqual(service.segment_benchmark(1000)["queries"], 500)


class StatisticsTests(unittest.TestCase):
    def test_three_thresholds_against_brute_force(self):
        delays = np.array([-9, -3, 0, 5, 9, 55])
        distance = np.array([100.1, 200.2, 500.3, 900.4])
        self.assertEqual(solve_1(delays), next(x for x in range(-9, 56) if check_1(x, delays)))
        self.assertEqual(solve_2(delays), max(x for x in range(-10, 56) if check_2(x, delays)))
        self.assertEqual(solve_3(distance), max(x for x in range(0, 902) if check_3(x, distance)))

    def test_bootstrap_is_repeatable(self):
        values = np.array([10, 20, 30])
        self.assertEqual(len(bootstrap(values, repeats=100)), 100)
        np.testing.assert_array_equal(bootstrap(values, 100), bootstrap(values, 100))
        result = bootstrap_ci(np.array([20, 20, 20]), 100)
        self.assertEqual((result["observed"], result["low"], result["high"]), (20, 20, 20))

    def test_lsh_bands_and_minhash(self):
        tiny = {"a": (1, 1, 2, 2), "b": (1, 1, 9, 9), "c": (7, 7, 2, 2), "d": (8, 8, 8, 8)}
        index = build_index(tiny, 2)
        self.assertEqual(find_candidates("a", tiny, index, 2), {"b", "c"})
        self.assertEqual(find_candidates("d", tiny, index, 2), set())
        profiles = {"a": {"x", "y"}, "b": {"x", "y"}, "c": {"z", "w"}}
        index = FlightLSHIndex(profiles, 128, 4)
        result = index.similar("a")
        self.assertEqual(result["rows"][0]["name"], "b")
        self.assertEqual(result["rows"][0]["exact"], 1)
        self.assertEqual(result["rows"][0]["estimated"], 1)
        params = generate_hash_params(128)
        ids = {"x": 1, "y": 2, "z": 3, "w": 4}
        self.assertEqual(estimate_minhash(signature(profiles["a"], params, ids), signature(profiles["b"], params, ids)), 1)
        self.assertEqual(jaccard({"a", "b"}, {"a", "c"}), 1/3)

    def test_anomaly_detection_filters_rows(self):
        rng = np.random.default_rng(42)
        normal = pd.DataFrame({
            "Flight_ID": [f"F{i}" for i in range(100)],
            "Aircraft_Type": "Test",
            "Cancellation_Flag": 0,
            "Flight_Distance_KM": rng.normal(500, 10, 100),
            "Flight_Duration_Min": rng.normal(60, 2, 100),
            "Fuel_Consumption": rng.normal(200, 4, 100),
        })
        unusual = pd.DataFrame([{"Flight_ID": "OUT", "Aircraft_Type": "Test", "Cancellation_Flag": 0,
                                 "Flight_Distance_KM": 5000, "Flight_Duration_Min": 600, "Fuel_Consumption": 3000},
                                {"Flight_ID": "CANCEL", "Aircraft_Type": "Test", "Cancellation_Flag": 1,
                                 "Flight_Distance_KM": 5000, "Flight_Duration_Min": 600, "Fuel_Consumption": 3000}])
        result = detect_anomalies(pd.concat([normal, unusual], ignore_index=True), n_estimators=25, max_samples=64, contamination=.05)
        self.assertEqual(result["n"], 101)
        self.assertEqual(result["excluded"], 1)
        self.assertIn("OUT", [row["Flight_ID"] for row in result["rows"]])
        self.assertGreater(result["iqr"], 0)


if __name__ == "__main__":
    unittest.main()
