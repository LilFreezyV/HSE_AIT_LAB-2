import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import main


MENU_ITEMS = [
    "Меню:",
    "1. Добавить доход",
    "2. Добавить расход",
    "3. Просмотр истории операций",
    "4. Удалить операцию",
    "5. Показать баланс",
    "6. Статистика за месяц",
    "7. Сохранить данные",
    "8. Загрузить данные",
    "0. Выход",
]


class ScriptedStdin:
    """Поток ввода: строки, исключения и действия перед следующей строкой."""

    def __init__(self, items):
        self._items = iter(items)

    def readline(self):
        try:
            item = next(self._items)
        except StopIteration:
            return ""
        if callable(item):
            item()
            return self.readline()
        if isinstance(item, BaseException):
            raise item
        return item + "\n"


def op(
    operation_id,
    op_type="expense",
    category="Продукты",
    amount="10.00",
    date="2026-12-01",
    description="",
):
    return {
        "id": operation_id,
        "type": op_type,
        "category": category,
        "amount": amount,
        "date": date,
        "description": description,
    }


def write_data(path, operations, next_id=None):
    if next_id is None:
        next_id = max((item["id"] for item in operations), default=0) + 1
    data = {
        "version": 1,
        "next_id": next_id,
        "operations": operations,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    return data


def read_data(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class MainTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "finance.json")

    def run_main(self, items, args=None):
        stdin = ScriptedStdin(items)
        stdout = io.StringIO()
        stderr = io.StringIO()
        if args is None:
            args = [self.path]
        with mock.patch("sys.stdin", stdin), \
                redirect_stdout(stdout), \
                redirect_stderr(stderr):
            code = main.main(args)
        output = stdout.getvalue() + stderr.getvalue()
        self.assertNotIn("Traceback", output)
        return code, output


class TestMenuAndInput(MainTestCase):
    def test_menu_contains_all_items_and_zero_exits(self):
        code, output = self.run_main(["0"])
        self.assertEqual(code, 0)
        for item in MENU_ITEMS:
            with self.subTest(item=item):
                self.assertIn(item, output)

    def test_invalid_menu_item_and_empty_line_return_to_menu(self):
        code, output = self.run_main(["", "99", "0"])
        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        self.assertGreaterEqual(output.count("Меню:"), 3)

    def test_invalid_input_does_not_change_data(self):
        write_data(self.path, [op(1, category="Продукты", amount="10.00")], 2)
        before = open(self.path, "rb").read()

        items = [
            "99",           # несуществующий пункт
            "2",            # добавить расход
            "Продукты",
            "10.999",       # некорректная сумма
            "0",            # выход или продолжение ввода
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        self.assertEqual(open(self.path, "rb").read(), before)

    def test_missing_file_starts_empty_and_is_not_created_on_exit(self):
        code, output = self.run_main(["0"])
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.path))
        self.assertIn("Меню:", output)

    def test_eof_exits_gracefully_and_keeps_saved_data(self):
        items = [
            "1", "Зарплата", "100", "2026-12-01", "",
            EOFError(),
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        data = read_data(self.path)
        self.assertEqual(len(data["operations"]), 1)

    def test_keyboard_interrupt_exits_gracefully_and_keeps_saved_data(self):
        items = [
            "1", "Зарплата", "100", "2026-12-01", "",
            KeyboardInterrupt(),
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        data = read_data(self.path)
        self.assertEqual(len(data["operations"]), 1)


class TestAddAndHistory(MainTestCase):
    def test_add_income_and_expense_and_persist(self):
        items = [
            "1", "  Зарплата  ", "10,50", "2024-02-29", "  аванс  ",
            "2", "Продукты", "5.5", "2024-02-29", "",
            "3",
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)

        data = read_data(self.path)
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["next_id"], 3)
        self.assertEqual(len(data["operations"]), 2)
        self.assertEqual(
            data["operations"][0],
            op(1, "income", "Зарплата", "10.50", "2024-02-29", "аванс"),
        )
        self.assertEqual(
            data["operations"][1],
            op(2, "expense", "Продукты", "5.50", "2024-02-29", ""),
        )
        self.assertIn("10.50", output)
        self.assertIn("5.50", output)
        self.assertIn("Доход", output)
        self.assertIn("Расход", output)

    def test_history_empty_message(self):
        code, output = self.run_main(["3", "0"])
        self.assertEqual(code, 0)
        self.assertIn("Операций пока нет.", output)
        self.assertFalse(os.path.exists(self.path))

    def test_history_sorting_and_formatting(self):
        write_data(
            self.path,
            [
                op(1, "expense", "Первая", "10.00", "2026-01-02"),
                op(3, "income", "Третья", "30.00", "2026-01-03"),
                op(2, "expense", "Вторая", "20.50", "2026-01-02"),
            ],
            4,
        )
        before = open(self.path, "rb").read()

        code, output = self.run_main(["3", "0"])
        self.assertEqual(code, 0)

        pos3 = output.index("Третья")
        pos2 = output.index("Вторая")
        pos1 = output.index("Первая")
        self.assertLess(pos3, pos2)
        self.assertLess(pos2, pos1)
        self.assertIn("30.00", output)
        self.assertIn("20.50", output)
        self.assertIn("10.00", output)
        self.assertIn("Доход", output)
        self.assertIn("Расход", output)
        self.assertEqual(open(self.path, "rb").read(), before)


class TestDelete(MainTestCase):
    def test_delete_persists_and_ids_are_not_reused(self):
        items = [
            "2", "Первая", "10", "2026-12-01", "",
            "2", "Вторая", "20", "2026-12-01", "",
            "4", "1",
            "2", "Третья", "30", "2026-12-01", "",
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)

        data = read_data(self.path)
        self.assertEqual([item["id"] for item in data["operations"]], [2, 3])
        self.assertEqual(data["next_id"], 4)
        self.assertNotIn("Traceback", output)

    def test_delete_invalid_or_missing_ids_keeps_data_unchanged(self):
        write_data(self.path, [op(1)], 2)
        before = open(self.path, "rb").read()

        items = [
            "4", "abc",
            "4", "-1",
            "4", "0",
            "4", "1.5",
            "4", "",
            "4", "999",
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        self.assertGreaterEqual(output.lower().count("ошибк"), 6)
        self.assertEqual(open(self.path, "rb").read(), before)

    def test_delete_save_error_keeps_memory_and_file_unchanged(self):
        write_data(self.path, [op(1, category="Продукты")], 2)
        before = open(self.path, "rb").read()

        with mock.patch("storage.os.replace", side_effect=OSError("disk error")):
            code, output = self.run_main(["4", "1", "3", "0"])

        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        self.assertIn("Продукты", output)
        self.assertEqual(open(self.path, "rb").read(), before)


class TestBalanceAndStats(MainTestCase):
    def test_balance_output(self):
        write_data(
            self.path,
            [
                op(1, "income", "Зарплата", "100.00"),
                op(2, "expense", "Продукты", "150.00"),
            ],
            3,
        )
        code, output = self.run_main(["5", "0"])
        self.assertEqual(code, 0)
        self.assertIn("100.00", output)
        self.assertIn("150.00", output)
        self.assertIn("-50.00", output)

    def test_empty_balance_output(self):
        code, output = self.run_main(["5", "0"])
        self.assertEqual(code, 0)
        self.assertGreaterEqual(output.count("0.00"), 3)

    def test_month_statistics_output(self):
        write_data(
            self.path,
            [
                op(1, "income", "Зарплата", "100.10", "2026-12-01"),
                op(2, "expense", "Продукты", "50.05", "2026-12-31"),
                op(3, "income", "Зарплата", "30.00", "2026-12-15"),
                op(4, "expense", "Продукты", "5.00", "2026-12-10"),
                op(5, "expense", "Продукты", "20.00", "2026-11-30"),
            ],
            6,
        )
        code, output = self.run_main(["6", "2026-12", "0"])
        self.assertEqual(code, 0)
        self.assertIn("130.10", output)
        self.assertIn("55.05", output)
        self.assertIn("75.05", output)
        self.assertIn("Зарплата", output)
        self.assertIn("Продукты", output)

    def test_invalid_month_keeps_data_unchanged(self):
        write_data(self.path, [op(1)], 2)
        before = open(self.path, "rb").read()

        items = [
            "6", "2026-13",
            "6", "2026-1",
            "6", "12-2026",
            "6", "abc",
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        self.assertGreaterEqual(output.lower().count("ошибк"), 4)
        self.assertEqual(open(self.path, "rb").read(), before)


class TestSaveLoadAndStartup(MainTestCase):
    def test_save_menu_creates_file(self):
        code, output = self.run_main(["7", "0"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.path))
        self.assertEqual(
            read_data(self.path),
            {"version": 1, "next_id": 1, "operations": []},
        )

    def test_load_missing_file_shows_error(self):
        code, output = self.run_main(["8", "0"])
        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        self.assertFalse(os.path.exists(self.path))

    def test_load_replaces_memory_with_file_content(self):
        write_data(self.path, [op(1, category="Старая", amount="100.00")], 2)

        def overwrite_with_old_file():
            write_data(
                self.path,
                [op(1, category="Старая", amount="100.00")],
                2,
            )

        items = [
            "2", "Новая", "50", "2026-12-02", "",
            overwrite_with_old_file,   # внешнее изменение файла
            "8",                       # загрузить данные
            "7",                       # сохранить загруженное состояние
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)

        data = read_data(self.path)
        self.assertEqual([item["category"] for item in data["operations"]], ["Старая"])
        self.assertEqual(data["next_id"], 2)

    def test_load_corrupted_file_keeps_memory(self):
        def corrupt_file():
            with open(self.path, "w", encoding="utf-8") as fh:
                fh.write("{broken")

        items = [
            "2", "Продукты", "10", "2026-12-01", "",
            corrupt_file,
            "8",        # ошибка загрузки, память не меняется
            "4", "1",   # удаление должно найти операцию в памяти
            "0",
        ]
        code, output = self.run_main(items)
        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        data = read_data(self.path)
        self.assertEqual(data["operations"], [])

    def test_corrupted_file_on_startup_exits_nonzero_without_overwrite(self):
        corrupt = b"{bad json"
        with open(self.path, "wb") as fh:
            fh.write(corrupt)

        code, output = self.run_main([], [self.path])
        self.assertNotEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), corrupt)

    def test_add_save_error_keeps_memory_and_does_not_create_file(self):
        with mock.patch("storage.os.replace", side_effect=OSError("disk error")):
            code, output = self.run_main([
                "2", "Продукты", "10", "2026-12-01", "",
                "3",
                "5",
                "0",
            ])

        self.assertEqual(code, 0)
        self.assertIn("ошибк", output.lower())
        self.assertIn("Операций пока нет.", output)
        self.assertFalse(os.path.exists(self.path))

    def test_default_file_is_finance_json_in_current_directory(self):
        old_cwd = os.getcwd()
        self.addCleanup(os.chdir, old_cwd)
        os.chdir(self.tmp.name)

        stdin = ScriptedStdin([
            "2", "Продукты", "10", "2026-12-01", "",
            "0",
        ])
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch("sys.stdin", stdin), \
                redirect_stdout(stdout), \
                redirect_stderr(stderr):
            code = main.main([])

        self.assertEqual(code, 0)
        default_path = os.path.join(self.tmp.name, "finance.json")
        self.assertTrue(os.path.exists(default_path))
        self.assertEqual(len(read_data(default_path)["operations"]), 1)


if __name__ == "__main__":
    unittest.main()
