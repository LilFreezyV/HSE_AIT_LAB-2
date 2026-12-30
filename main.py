import sys

import finance
import storage


MENU = """Меню:
1. Добавить доход
2. Добавить расход
3. Просмотр истории операций
4. Удалить операцию
5. Показать баланс
6. Статистика за месяц
7. Сохранить данные
8. Загрузить данные
0. Выход"""


def empty_data():
    return {"version": 1, "next_id": 1, "operations": []}


def prompt(text):
    return input(text)


def show_menu():
    print(MENU)


def add_operation(data, path, op_type):
    try:
        category = finance.validate_category(prompt("Категория: "))
        amount = prompt("Сумма: ")
        date_value = finance.validate_date(prompt("Дата (YYYY-MM-DD): "))
        description = finance.validate_description(prompt("Описание (необязательно): "))
        operation_id = data["next_id"]
        operation = finance.build_operation(
            op_type=op_type,
            category=category,
            amount=amount,
            date=date_value,
            description=description,
            operation_id=operation_id,
        )
    except ValueError as exc:
        print(f"Ошибка: {exc}")
        return data

    new_data = {
        "version": 1,
        "next_id": data["next_id"] + 1,
        "operations": data["operations"] + [operation],
    }
    try:
        storage.save_data(path, new_data)
    except (OSError, storage.StorageError) as exc:
        print(f"Ошибка сохранения данных: {exc}")
        return data

    print(f"Операция добавлена. ID: {operation_id}")
    return new_data


def show_history(data):
    operations = finance.sort_operations(data["operations"])
    if not operations:
        print("Операций пока нет.")
        return
    for op in operations:
        type_label = "Доход" if op["type"] == "income" else "Расход"
        amount = finance.format_amount(finance.parse_amount(op["amount"]))
        description = op["description"] if op["description"] else "-"
        print(
            f"{op['id']} | {type_label} | {op['date']} | "
            f"{op['category']} | {amount} | {description}"
        )


def delete_operation(data, path):
    try:
        operation_id = finance.parse_id(prompt("ID операции: ").strip())
        new_operations = finance.delete_operation(data["operations"], operation_id)
    except ValueError as exc:
        print(f"Ошибка: {exc}")
        return data

    new_data = {
        "version": 1,
        "next_id": data["next_id"],
        "operations": new_operations,
    }
    try:
        storage.save_data(path, new_data)
    except (OSError, storage.StorageError) as exc:
        print(f"Ошибка сохранения данных: {exc}")
        return data

    print(f"Операция с ID {operation_id} удалена.")
    return new_data


def show_balance(data):
    result = finance.calculate_balance(data["operations"])
    print(f"Суммарный доход: {finance.format_amount(result['income'])}")
    print(f"Суммарный расход: {finance.format_amount(result['expense'])}")
    print(f"Текущий баланс: {finance.format_amount(result['balance'])}")


def show_month_stats(data):
    try:
        month = finance.validate_month(prompt("Месяц (YYYY-MM): ").strip())
    except ValueError as exc:
        print(f"Ошибка: {exc}")
        return

    stats = finance.calculate_month_stats(data["operations"], month)
    print(f"Доход за месяц: {finance.format_amount(stats['income'])}")
    print(f"Расход за месяц: {finance.format_amount(stats['expense'])}")
    print(f"Разница: {finance.format_amount(stats['difference'])}")
    print("Доходы по категориям:")
    if stats["income_by_category"]:
        for category, amount in stats["income_by_category"].items():
            print(f"  {category}: {finance.format_amount(amount)}")
    else:
        print("  нет")
    print("Расходы по категориям:")
    if stats["expense_by_category"]:
        for category, amount in stats["expense_by_category"].items():
            print(f"  {category}: {finance.format_amount(amount)}")
    else:
        print("  нет")


def save_current(data, path):
    try:
        storage.save_data(path, data)
    except (OSError, storage.StorageError) as exc:
        print(f"Ошибка сохранения данных: {exc}")
        return data
    print("Данные сохранены.")
    return data


def load_current(data, path):
    try:
        loaded = storage.load_data(path)
    except FileNotFoundError:
        print("Ошибка: файл данных не найден.")
        return data
    except (OSError, storage.StorageError) as exc:
        print(f"Ошибка загрузки данных: {exc}")
        return data
    print("Данные загружены.")
    return loaded


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    path = argv[0] if argv else "finance.json"

    try:
        data = storage.load_data(path)
    except FileNotFoundError:
        data = empty_data()
    except (OSError, storage.StorageError) as exc:
        print(f"Ошибка загрузки данных: {exc}")
        return 1

    try:
        while True:
            show_menu()
            choice = prompt("Выберите пункт меню: ").strip()
            if choice == "0":
                return 0
            elif choice == "1":
                data = add_operation(data, path, "income")
            elif choice == "2":
                data = add_operation(data, path, "expense")
            elif choice == "3":
                show_history(data)
            elif choice == "4":
                data = delete_operation(data, path)
            elif choice == "5":
                show_balance(data)
            elif choice == "6":
                show_month_stats(data)
            elif choice == "7":
                data = save_current(data, path)
            elif choice == "8":
                data = load_current(data, path)
            else:
                print("Ошибка: некорректный пункт меню.")
    except (EOFError, KeyboardInterrupt):
        print("\nЗавершение работы.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
