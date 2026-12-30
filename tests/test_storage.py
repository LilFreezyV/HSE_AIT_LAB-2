import json
import os
import tempfile
import unittest
from unittest import mock

import storage


def valid_data():
    return {
        "version": 1,
        "next_id": 3,
        "operations": [
            {
                "id": 1,
                "type": "expense",
                "category": "Продукты",
                "amount": "1250.50",
                "date": "2026-12-30",
                "description": "Пятёрочка",
            },
            {
                "id": 2,
                "type": "income",
                "category": "Зарплата",
                "amount": "50000.00",
                "date": "2026-12-10",
                "description": "",
            },
        ],
    }


class StorageTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "finance.json")


class TestStorageSaveLoad(StorageTestCase):
    def test_load_missing_file_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            storage.load_data(self.path)

    def test_save_and_load_roundtrip_preserves_fields_and_utf8(self):
        data = valid_data()
        storage.save_data(self.path, data)

        with open(self.path, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8")
        self.assertIn("Продукты", text)
        self.assertIn("Пятёрочка", text)
        self.assertEqual(json.loads(text), data)
        self.assertEqual(storage.load_data(self.path), data)

    def test_save_creates_file_in_utf8_with_russian_text(self):
        data = {
            "version": 1,
            "next_id": 2,
            "operations": [
                {
                    "id": 1,
                    "type": "income",
                    "category": "Зарплата",
                    "amount": "10.50",
                    "date": "2026-12-30",
                    "description": "Премия",
                }
            ],
        }
        storage.save_data(self.path, data)
        self.assertTrue(os.path.exists(self.path))
        with open(self.path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        self.assertEqual(loaded, data)

    def test_save_is_atomic_and_keeps_original_on_replace_error(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("old content")

        with mock.patch("storage.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises((OSError, storage.StorageError)):
                storage.save_data(self.path, valid_data())

        with open(self.path, "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "old content")

    def test_save_error_does_not_leave_partial_target_file(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("old")
        with mock.patch("storage.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises((OSError, storage.StorageError)):
                storage.save_data(self.path, valid_data())
        # Целевой файл не должен содержать частично записанный JSON.
        with open(self.path, "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "old")


class TestStorageValidation(StorageTestCase):
    def write_raw(self, content):
        if isinstance(content, bytes):
            with open(self.path, "wb") as fh:
                fh.write(content)
        else:
            with open(self.path, "w", encoding="utf-8") as fh:
                fh.write(content)

    def assert_invalid_file(self, content):
        self.write_raw(content)
        before = open(self.path, "rb").read()
        with self.assertRaises(storage.StorageError):
            storage.load_data(self.path)
        after = open(self.path, "rb").read()
        self.assertEqual(before, after)

    def test_invalid_json_and_encoding(self):
        invalid_contents = [
            "",
            "{bad json",
            "[]",
            "null",
            b"\xff\xfe\x00",
        ]
        for content in invalid_contents:
            with self.subTest(content=content):
                self.assert_invalid_file(content)

    def test_missing_root_fields_and_wrong_version(self):
        base = valid_data()
        variants = []
        for field in ["version", "next_id", "operations"]:
            copy = dict(base)
            del copy[field]
            variants.append(copy)

        for version in [0, 2, "1", None]:
            copy = dict(base)
            copy["version"] = version
            variants.append(copy)

        for data in variants:
            with self.subTest(data=data):
                self.assert_invalid_file(json.dumps(data, ensure_ascii=False))

    def test_invalid_next_id(self):
        base = valid_data()
        invalid_values = [0, -1, "3", 2]  # 2 не больше максимального ID (2)
        for value in invalid_values:
            copy = json.loads(json.dumps(base))
            copy["next_id"] = value
            with self.subTest(next_id=value):
                self.assert_invalid_file(json.dumps(copy, ensure_ascii=False))

        copy = json.loads(json.dumps(base))
        copy["next_id"] = 3  # ровно max_id + 1 допустимо
        self.write_raw(json.dumps(copy, ensure_ascii=False))
        self.assertEqual(storage.load_data(self.path), copy)

    def test_operations_must_be_list(self):
        for value in [{}, "text", None, 1]:
            data = valid_data()
            data["operations"] = value
            with self.subTest(operations=value):
                self.assert_invalid_file(json.dumps(data, ensure_ascii=False))

    def test_duplicate_operation_ids_rejected(self):
        data = valid_data()
        data["operations"][1]["id"] = 1
        data["next_id"] = 2
        self.assert_invalid_file(json.dumps(data, ensure_ascii=False))

    def test_invalid_operation_fields_rejected(self):
        base_op = valid_data()["operations"][0]
        invalid_overrides = [
            {"id": 0},
            {"id": -1},
            {"id": "1"},
            {"type": "transfer"},
            {"category": ""},
            {"category": "   "},
            {"category": "a" * 101},
            {"amount": "0.00"},
            {"amount": "-1.00"},
            {"amount": "10.5"},
            {"amount": "10.999"},
            {"amount": "1e3"},
            {"amount": "NaN"},
            {"amount": "Infinity"},
            {"date": "2026-02-29"},
            {"date": "30.12.2026"},
            {"description": "b" * 501},
            {"description": None},
        ]
        for overrides in invalid_overrides:
            with self.subTest(overrides=overrides):
                op = dict(base_op)
                op.update(overrides)
                data = {
                    "version": 1,
                    "next_id": 2,
                    "operations": [op],
                }
                self.assert_invalid_file(json.dumps(data, ensure_ascii=False))

    def test_missing_operation_field_rejected(self):
        for field in [
            "id",
            "type",
            "category",
            "amount",
            "date",
            "description",
        ]:
            with self.subTest(field=field):
                op = dict(valid_data()["operations"][0])
                del op[field]
                data = {
                    "version": 1,
                    "next_id": 2,
                    "operations": [op],
                }
                self.assert_invalid_file(json.dumps(data, ensure_ascii=False))

    def test_valid_empty_storage_file(self):
        data = {"version": 1, "next_id": 1, "operations": []}
        self.write_raw(json.dumps(data))
        self.assertEqual(storage.load_data(self.path), data)


if __name__ == "__main__":
    unittest.main()
