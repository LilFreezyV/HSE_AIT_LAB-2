import unittest
from decimal import Decimal

import finance


def make_op(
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


class TestAmounts(unittest.TestCase):
    def test_amount_is_decimal(self):
        self.assertIsInstance(finance.parse_amount("10.50"), Decimal)

    def test_valid_amounts_are_normalized_to_two_decimals(self):
        cases = [
            ("10", "10.00"),
            ("10.5", "10.50"),
            ("10,50", "10.50"),
            ("007.50", "7.50"),
            ("0.01", "0.01"),
            ("0,01", "0.01"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(
                    finance.format_amount(finance.parse_amount(raw)),
                    expected,
                )

    def test_large_amount_is_kept_exactly(self):
        raw = "123456789012345678901234567890.12"
        amount = finance.parse_amount(raw)
        self.assertEqual(finance.format_amount(amount), raw)
        self.assertIsInstance(amount, Decimal)

    def test_decimal_arithmetic_has_no_binary_float_error(self):
        total = finance.parse_amount("0.1") + finance.parse_amount("0.2")
        self.assertEqual(finance.format_amount(total), "0.30")

    def test_invalid_amounts_are_rejected(self):
        invalid = [
            "",
            "   ",
            "0",
            "0.00",
            "-10",
            "-0.01",
            "10.999",
            "10.000",
            "abc",
            "NaN",
            "Infinity",
            "-Infinity",
            "1e3",
            "1E3",
        ]
        for raw in invalid:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    finance.parse_amount(raw)


class TestValidation(unittest.TestCase):
    def test_category_is_trimmed_and_case_is_preserved(self):
        self.assertEqual(finance.validate_category("  Продукты  "), "Продукты")

    def test_category_length_boundaries(self):
        self.assertEqual(finance.validate_category("a" * 100), "a" * 100)
        self.assertEqual(
            finance.validate_category("  " + "a" * 100 + "  "),
            "a" * 100,
        )
        with self.assertRaises(ValueError):
            finance.validate_category("a" * 101)
        with self.assertRaises(ValueError):
            finance.validate_category("")
        with self.assertRaises(ValueError):
            finance.validate_category("   ")

    def test_description_is_trimmed_and_optional(self):
        self.assertEqual(finance.validate_description(""), "")
        self.assertEqual(finance.validate_description("   "), "")
        self.assertEqual(
            finance.validate_description("  Пятёрочка  "),
            "Пятёрочка",
        )
        self.assertEqual(
            finance.validate_description("b" * 500),
            "b" * 500,
        )
        with self.assertRaises(ValueError):
            finance.validate_description("b" * 501)

    def test_valid_dates(self):
        for raw in ["2026-12-30", "2024-02-29", "2099-12-31"]:
            with self.subTest(raw=raw):
                self.assertEqual(finance.validate_date(raw), raw)

    def test_invalid_dates(self):
        invalid = [
            "2026-02-29",
            "2026-02-30",
            "2026-13-01",
            "2026-00-10",
            "30.12.2026",
            "2026/12/30",
            "",
        ]
        for raw in invalid:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    finance.validate_date(raw)

    def test_valid_months(self):
        for raw in ["2026-01", "2024-02", "2026-12"]:
            with self.subTest(raw=raw):
                self.assertEqual(finance.validate_month(raw), raw)

    def test_invalid_months(self):
        invalid = ["2026-13", "2026-1", "12-2026", "abc", "2026-00", ""]
        for raw in invalid:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    finance.validate_month(raw)

    def test_parse_id_accepts_only_positive_integers(self):
        self.assertEqual(finance.parse_id("1"), 1)
        self.assertEqual(finance.parse_id("42"), 42)
        for raw in ["abc", "-1", "0", "1.5", "", "   ", "01"]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    finance.parse_id(raw)


class TestBuildOperation(unittest.TestCase):
    def test_operation_fields_are_validated_and_normalized(self):
        op = finance.build_operation(
            op_type="income",
            category="  Зарплата  ",
            amount="10,50",
            date="2024-02-29",
            description="  аванс  ",
            operation_id=1,
        )
        self.assertEqual(
            op,
            {
                "id": 1,
                "type": "income",
                "category": "Зарплата",
                "amount": "10.50",
                "date": "2024-02-29",
                "description": "аванс",
            },
        )

    def test_empty_description_is_allowed(self):
        op = finance.build_operation(
            op_type="expense",
            category="Продукты",
            amount="10",
            date="2026-12-30",
            description="",
            operation_id=7,
        )
        self.assertEqual(op["description"], "")
        self.assertEqual(op["amount"], "10.00")

    def test_invalid_operation_type_is_rejected(self):
        with self.assertRaises(ValueError):
            finance.build_operation(
                op_type="transfer",
                category="Продукты",
                amount="10",
                date="2026-12-30",
                description="",
                operation_id=1,
            )

    def test_operation_with_invalid_fields_is_rejected(self):
        invalid_cases = [
            {"category": "   "},
            {"category": "a" * 101},
            {"description": "b" * 501},
            {"amount": "0"},
            {"amount": "10.999"},
            {"amount": "NaN"},
            {"date": "2026-02-29"},
        ]
        for overrides in invalid_cases:
            with self.subTest(overrides=overrides):
                params = {
                    "op_type": "expense",
                    "category": "Продукты",
                    "amount": "10.50",
                    "date": "2026-12-30",
                    "description": "",
                    "operation_id": 1,
                }
                params.update(overrides)
                with self.assertRaises(ValueError):
                    finance.build_operation(**params)


class TestBalance(unittest.TestCase):
    def test_balance_is_income_minus_expense(self):
        operations = [
            make_op(1, "income", "Зарплата", "100.00"),
            make_op(2, "expense", "Продукты", "150.00"),
            make_op(3, "income", "Подарок", "0.10"),
            make_op(4, "expense", "Проезд", "0.20"),
        ]
        result = finance.calculate_balance(operations)
        self.assertEqual(result, {
            "income": Decimal("100.10"),
            "expense": Decimal("150.20"),
            "balance": Decimal("-50.10"),
        })

    def test_negative_balance(self):
        operations = [
            make_op(1, "income", "Зарплата", "100.00"),
            make_op(2, "expense", "Продукты", "150.00"),
        ]
        result = finance.calculate_balance(operations)
        self.assertEqual(result["balance"], Decimal("-50.00"))

    def test_empty_balance_is_zero(self):
        result = finance.calculate_balance([])
        self.assertEqual(result["income"], Decimal("0"))
        self.assertEqual(result["expense"], Decimal("0"))
        self.assertEqual(result["balance"], Decimal("0"))

    def test_balance_is_exact_for_decimal_fractions(self):
        operations = [
            make_op(1, "income", "Доход", "0.10"),
            make_op(2, "income", "Доход", "0.20"),
        ]
        result = finance.calculate_balance(operations)
        self.assertEqual(finance.format_amount(result["balance"]), "0.30")


class TestMonthStatistics(unittest.TestCase):
    def test_only_selected_month_is_included(self):
        operations = [
            make_op(1, "income", "Зарплата", "100.10", "2026-12-01"),
            make_op(2, "expense", "Продукты", "50.05", "2026-12-31"),
            make_op(3, "income", "Зарплата", "30.00", "2026-12-15"),
            make_op(4, "expense", "Продукты", "5.00", "2026-12-10"),
            make_op(5, "expense", "Продукты", "20.00", "2026-11-30"),
            make_op(6, "income", "Зарплата", "40.00", "2027-01-01"),
        ]
        stats = finance.calculate_month_stats(operations, "2026-12")
        self.assertEqual(stats["income"], Decimal("130.10"))
        self.assertEqual(stats["expense"], Decimal("55.05"))
        self.assertEqual(stats["difference"], Decimal("75.05"))
        self.assertEqual(
            stats["income_by_category"],
            {"Зарплата": Decimal("130.10")},
        )
        self.assertEqual(
            stats["expense_by_category"],
            {"Продукты": Decimal("55.05")},
        )

    def test_categories_are_case_sensitive(self):
        operations = [
            make_op(1, "expense", "Продукты", "10.00", "2026-12-01"),
            make_op(2, "expense", "Продукты", "5.00", "2026-12-02"),
            make_op(3, "expense", "продукты", "3.00", "2026-12-03"),
        ]
        stats = finance.calculate_month_stats(operations, "2026-12")
        self.assertEqual(
            stats["expense_by_category"],
            {"Продукты": Decimal("15.00"), "продукты": Decimal("3.00")},
        )

    def test_leap_february_includes_last_day(self):
        operations = [
            make_op(1, "income", "Доход", "1.00", "2024-02-01"),
            make_op(2, "income", "Доход", "2.00", "2024-02-29"),
            make_op(3, "expense", "Расход", "3.00", "2024-02-28"),
            make_op(4, "income", "Доход", "4.00", "2024-03-01"),
        ]
        stats = finance.calculate_month_stats(operations, "2024-02")
        self.assertEqual(stats["income"], Decimal("3.00"))
        self.assertEqual(stats["expense"], Decimal("3.00"))
        self.assertEqual(stats["difference"], Decimal("0.00"))

    def test_month_without_operations_has_zero_totals(self):
        stats = finance.calculate_month_stats([], "2026-12")
        self.assertEqual(stats["income"], Decimal("0"))
        self.assertEqual(stats["expense"], Decimal("0"))
        self.assertEqual(stats["difference"], Decimal("0"))
        self.assertEqual(stats["income_by_category"], {})
        self.assertEqual(stats["expense_by_category"], {})

    def test_invalid_month_is_rejected(self):
        for raw in ["2026-13", "2026-1", "12-2026", "abc"]:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    finance.calculate_month_stats([], raw)


class TestHistoryAndDeletion(unittest.TestCase):
    def test_sorting_by_date_desc_then_id_desc(self):
        operations = [
            make_op(1, date="2026-01-02"),
            make_op(3, date="2026-01-03"),
            make_op(2, date="2026-01-02"),
        ]
        result = finance.sort_operations(operations)
        self.assertEqual([op["id"] for op in result], [3, 2, 1])
        # Исходный список не должен изменяться.
        self.assertEqual([op["id"] for op in operations], [1, 3, 2])

    def test_delete_removes_exactly_one_operation(self):
        operations = [make_op(1), make_op(2)]
        result = finance.delete_operation(operations, 1)
        self.assertEqual([op["id"] for op in result], [2])
        self.assertEqual([op["id"] for op in operations], [1, 2])

    def test_delete_missing_or_invalid_id_is_rejected(self):
        operations = [make_op(1)]
        for operation_id in [2, 0, -1]:
            with self.subTest(operation_id=operation_id):
                with self.assertRaises(ValueError):
                    finance.delete_operation(operations, operation_id)
        self.assertEqual([op["id"] for op in operations], [1])


if __name__ == "__main__":
    unittest.main()
