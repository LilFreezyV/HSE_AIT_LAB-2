import json
import os
import tempfile

import finance


class StorageError(Exception):
    """Ошибка чтения или проверки файла данных."""


def load_data(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
    except FileNotFoundError:
        raise
    except UnicodeDecodeError as exc:
        raise StorageError("Файл данных повреждён или имеет неверную кодировку.") from exc
    except OSError:
        raise

    try:
        data = json.loads(content)
    except (json.JSONDecodeError, ValueError) as exc:
        raise StorageError("Файл данных повреждён: некорректный JSON.") from exc

    try:
        return finance.validate_data(data)
    except ValueError as exc:
        raise StorageError(f"Файл данных имеет неверную структуру: {exc}") from exc


def save_data(path, data):
    try:
        validated = finance.validate_data(data)
    except ValueError as exc:
        raise StorageError(f"Некорректные данные для сохранения: {exc}") from exc

    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp_path = tempfile.mkstemp(prefix=".finance-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(validated, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
