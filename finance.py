import re
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext


class ValidationError(ValueError):
    """Ошибка проверки пользовательских данных."""


_AMOUNT_RE = re.compile(r"^\d+(?:[.,]\d{1,2})?$")
_FILE_AMOUNT_RE = re.compile(r"^\d+\.\d{2}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_ID_RE = re.compile(r"^[1-9]\d*$")


def parse_amount(value):
    if not isinstance(value, str):
        raise ValidationError("Сумма должна быть строкой.")
    raw = value.strip()
    if not raw or not _AMOUNT_RE.fullmatch(raw):
        raise ValidationError("Сумма должна быть положительным числом не более чем с двумя знаками после запятой.")
    try:
        amount = Decimal(raw.replace(",", "."))
    except InvalidOperation as exc:
        raise ValidationError("Некорректная сумма.") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Сумма должна быть строго больше нуля.")
    return amount


def format_amount(amount):
    if not isinstance(amount, Decimal):
        amount = parse_amount(amount)
    if not amount.is_finite():
        raise ValidationError("Некорректная сумма.")
    digits = len(amount.as_tuple().digits)
    with localcontext() as ctx:
        ctx.prec = max(28, digits + 4)
        quantized = amount.quantize(Decimal("0.01"))
    return format(quantized, "f")


def validate_category(value):
    if not isinstance(value, str):
        raise ValidationError("Категория должна быть строкой.")
    category = value.strip()
    if not 1 <= len(category) <= 100:
        raise ValidationError("Категория должна содержать от 1 до 100 символов.")
    return category


def validate_description(value):
    if not isinstance(value, str):
        raise ValidationError("Описание должно быть строкой.")
    description = value.strip()
    if len(description) > 500:
        raise ValidationError("Описание не должно превышать 500 символов.")
    return description


def validate_date(value):
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise ValidationError("Дата должна быть в формате YYYY-MM-DD.")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("Некорректная календарная дата.") from exc
    return value


def validate_month(value):
    if not isinstance(value, str) or not _MONTH_RE.fullmatch(value):
        raise ValidationError("Месяц должен быть в формате YYYY-MM.")
    return value


def validate_operation_type(value):
    if value not in ("income", "expense"):
        raise ValidationError("Тип операции должен быть income или expense.")
    return value


def parse_id(value):
    if isinstance(value, bool):
        raise ValidationError("ID должен быть целым положительным числом.")
    if isinstance(value, int):
        if value <= 0:
            raise ValidationError("ID должен быть целым положительным числом.")
        return value
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ValidationError("ID должен быть целым положительным числом.")
    return int(value)


def build_operation(op_type, category, amount, date_value=None, description="", operation_id=None, **kwargs):
    # Поддерживаем имя параметра date, как в тестах и формате JSON.
    if "date" in kwargs:
        date_value = kwargs.pop("date")
    if kwargs:
        raise TypeError("Неизвестные параметры операции.")
    if date_value is None:
        raise ValidationError("Дата обязательна.")
    return {
        "id": parse_id(operation_id),
        "type": validate_operation_type(op_type),
        "category": validate_category(category),
        "amount": format_amount(parse_amount(amount)),
        "date": validate_date(date_value),
        "description": validate_description(description),
    }


def validate_operation(data):
    if not isinstance(data, dict):
        raise ValidationError("Операция должна быть объектом.")
    required = ("id", "type", "category", "amount", "date", "description")
    for field in required:
        if field not in data:
            raise ValidationError(f"В операции отсутствует поле {field}.")

    operation_id = data["id"]
    if isinstance(operation_id, bool) or not isinstance(operation_id, int) or operation_id <= 0:
        raise ValidationError("ID операции должен быть целым положительным числом.")

    op_type = validate_operation_type(data["type"])
    category = validate_category(data["category"])
    description = validate_description(data["description"])

    amount_raw = data["amount"]
    if not isinstance(amount_raw, str) or not _FILE_AMOUNT_RE.fullmatch(amount_raw):
        raise ValidationError("Сумма в файле должна быть числом с двумя знаками после запятой.")
    try:
        amount_value = Decimal(amount_raw)
    except InvalidOperation as exc:
        raise ValidationError("Некорректная сумма в файле.") from exc
    if not amount_value.is_finite() or amount_value <= 0:
        raise ValidationError("Сумма в файле должна быть строго больше нуля.")

    date_value = validate_date(data["date"])

    # В файле сохраняем исходные строки после проверки; поля уже нормализованы при вводе.
    return {
        "id": operation_id,
        "type": op_type,
        "category": category,
        "amount": amount_raw,
        "date": date_value,
        "description": description,
    }


def validate_data(data):
    if not isinstance(data, dict):
        raise ValidationError("Корень файла должен быть объектом.")
    for field in ("version", "next_id", "operations"):
        if field not in data:
            raise ValidationError(f"В файле отсутствует поле {field}.")

    version = data["version"]
    if isinstance(version, bool) or not isinstance(version, int) or version != 1:
        raise ValidationError("Неподдерживаемая версия формата файла.")

    next_id = data["next_id"]
    if isinstance(next_id, bool) or not isinstance(next_id, int) or next_id <= 0:
        raise ValidationError("next_id должен быть целым положительным числом.")

    raw_operations = data["operations"]
    if not isinstance(raw_operations, list):
        raise ValidationError("operations должен быть массивом.")

    operations = []
    seen_ids = set()
    for raw_op in raw_operations:
        op = validate_operation(raw_op)
        if op["id"] in seen_ids:
            raise ValidationError("ID операций должны быть уникальными.")
        seen_ids.add(op["id"])
        operations.append(op)

    max_id = max(seen_ids, default=0)
    if next_id <= max_id:
        raise ValidationError("next_id должен быть больше любого ID операции.")

    return {
        "version": version,
        "next_id": next_id,
        "operations": operations,
    }


def calculate_balance(operations):
    income = Decimal("0.00")
    expense = Decimal("0.00")
    for op in operations:
        amount = parse_amount(op["amount"])
        if op["type"] == "income":
            income += amount
        elif op["type"] == "expense":
            expense += amount
    return {
        "income": income,
        "expense": expense,
        "balance": income - expense,
    }


def calculate_month_stats(operations, month):
    validate_month(month)
    income = Decimal("0.00")
    expense = Decimal("0.00")
    income_by_category = {}
    expense_by_category = {}

    for op in operations:
        if not op["date"].startswith(month + "-"):
            continue
        amount = parse_amount(op["amount"])
        category = op["category"]
        if op["type"] == "income":
            income += amount
            income_by_category[category] = income_by_category.get(category, Decimal("0.00")) + amount
        elif op["type"] == "expense":
            expense += amount
            expense_by_category[category] = expense_by_category.get(category, Decimal("0.00")) + amount

    return {
        "income": income,
        "expense": expense,
        "difference": income - expense,
        "income_by_category": income_by_category,
        "expense_by_category": expense_by_category,
    }


def sort_operations(operations):
    return sorted(operations, key=lambda op: (op["date"], op["id"]), reverse=True)


def delete_operation(operations, operation_id):
    parsed_id = parse_id(operation_id)
    found = False
    result = []
    for op in operations:
        if op["id"] == parsed_id:
            found = True
            continue
        result.append(op)
    if not found:
        raise ValidationError("Операция с указанным ID не найдена.")
    return result
