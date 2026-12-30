import hashlib
import re
from importlib import import_module

from django.conf import settings


def load_service(setting_name):
    module_path, class_name = getattr(settings, setting_name).rsplit(".", 1)
    return getattr(import_module(module_path), class_name)()


def is_safe_rpm_part(value, max_length=128):
    return len(value) <= max_length and re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9.+_~^-]*", value
    ) is not None


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_alpha(character):
    return bool(character) and character.isascii() and character.isalpha()


def _is_digit(character):
    return bool(character) and character.isascii() and character.isdigit()


def _is_alnum(character):
    return _is_alpha(character) or _is_digit(character)


def rpmvercmp(left, right):
    if left == right:
        return 0
    left_index = 0
    right_index = 0
    while left_index < len(left) or right_index < len(right):
        while (
            left_index < len(left)
            and not _is_alnum(left[left_index])
            and left[left_index] not in "~^"
        ):
            left_index += 1
        while (
            right_index < len(right)
            and not _is_alnum(right[right_index])
            and right[right_index] not in "~^"
        ):
            right_index += 1

        left_character = left[left_index] if left_index < len(left) else ""
        right_character = right[right_index] if right_index < len(right) else ""

        if "~" in (left_character, right_character):
            if left_character != "~":
                return 1
            if right_character != "~":
                return -1
            left_index += 1
            right_index += 1
            continue

        if "^" in (left_character, right_character):
            if not left_character:
                return -1
            if not right_character:
                return 1
            if left_character != "^":
                return 1
            if right_character != "^":
                return -1
            left_index += 1
            right_index += 1
            continue

        if not left_character or not right_character:
            break

        left_numeric = _is_digit(left_character)
        right_numeric = _is_digit(right_character)
        if left_numeric != right_numeric:
            return 1 if left_numeric else -1
        numeric = left_numeric
        left_start = left_index
        right_start = right_index
        if numeric:
            while left_index < len(left) and _is_digit(left[left_index]):
                left_index += 1
            while right_index < len(right) and _is_digit(right[right_index]):
                right_index += 1
        else:
            while left_index < len(left) and _is_alpha(left[left_index]):
                left_index += 1
            while right_index < len(right) and _is_alpha(right[right_index]):
                right_index += 1

        if left_index == left_start:
            return -1
        if right_index == right_start:
            return 1

        left_segment = left[left_start:left_index]
        right_segment = right[right_start:right_index]
        if numeric:
            left_segment = left_segment.lstrip("0") or "0"
            right_segment = right_segment.lstrip("0") or "0"
            if len(left_segment) != len(right_segment):
                return 1 if len(left_segment) > len(right_segment) else -1
        if left_segment != right_segment:
            return 1 if left_segment > right_segment else -1

    if left_index >= len(left) and right_index >= len(right):
        return 0
    return -1 if left_index >= len(left) else 1


def compare_evr(left, right):
    if left[0] != right[0]:
        return 1 if left[0] > right[0] else -1
    version_result = rpmvercmp(left[1], right[1])
    if version_result:
        return version_result
    return rpmvercmp(left[2], right[2])
