"""
server/tests/test_customer_config_persistence.py
----------------------------------------------
Isolated regression tests for customer configuration persistence (Finding 2).

Uses a temporary DATA_DIR and never touches production server/data/.
"""

import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app.config.storage as storage_mod
import app.services.customer_config_service as config_service_mod
import app.routes.customer as customer_route_mod
from app.main import app


class TestCustomerConfigPersistence(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.prev_data_dir = os.environ.get("DATA_DIR")
        os.environ["DATA_DIR"] = self.tmp_dir.name

        importlib.reload(storage_mod)
        importlib.reload(config_service_mod)
        importlib.reload(customer_route_mod)

        self.config_file = Path(self.tmp_dir.name) / "customer_config.json"
        self.client = TestClient(app)

    def tearDown(self):
        if self.prev_data_dir is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = self.prev_data_dir

        importlib.reload(storage_mod)
        importlib.reload(config_service_mod)
        importlib.reload(customer_route_mod)
        self.tmp_dir.cleanup()

    def test_1_update_without_domains_persists_and_reloads(self):
        res = self.client.put("/api/customer/config", json={"rag_top_k": 4})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["success"])
        self.assertIsInstance(body["config"], dict)
        self.assertEqual(body["config"]["rag_top_k"], 4)

        self.assertTrue(self.config_file.exists())
        disk_data = json.loads(self.config_file.read_text(encoding="utf-8"))
        self.assertEqual(disk_data["rag_top_k"], 4)

        # Simulate restart/reload of the configuration service
        importlib.reload(config_service_mod)
        reloaded = config_service_mod.get_customer_config()
        self.assertEqual(reloaded["rag_top_k"], 4)

    def test_2_update_with_domains_validates_and_persists(self):
        res = self.client.put(
            "/api/customer/config",
            json={"domains": ["HR", " Legal ", "   ", "Security"]},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["config"]["domains"], ["HR", "Legal", "Security"])

        disk_data = json.loads(self.config_file.read_text(encoding="utf-8"))
        self.assertEqual(disk_data["domains"], ["HR", "Legal", "Security"])

        get_res = self.client.get("/api/customer/config")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["domains"], ["HR", "Legal", "Security"])

    def test_3_lock_and_atomic_write_used(self):
        lock_held_during_write = []
        real_atomic_write = config_service_mod.atomic_write_text

        def spy_atomic_write(target_path, content, encoding="utf-8"):
            import threading
            other_acquired = []

            def probe():
                acq = config_service_mod._config_lock.acquire(blocking=False)
                if acq:
                    config_service_mod._config_lock.release()
                other_acquired.append(acq)

            t = threading.Thread(target=probe)
            t.start()
            t.join()
            lock_held_during_write.append(other_acquired == [False])
            return real_atomic_write(target_path, content, encoding=encoding)

        with patch.object(config_service_mod, "atomic_write_text", side_effect=spy_atomic_write):
            updated = config_service_mod.save_customer_config({"rag_top_k": 5})

        self.assertEqual(updated["rag_top_k"], 5)
        self.assertEqual(lock_held_during_write, [True])


if __name__ == "__main__":
    unittest.main(verbosity=2)
