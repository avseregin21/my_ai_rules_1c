"""EDT folder names → 1C qualified type prefixes and Russian category labels."""

from __future__ import annotations

from pathlib import Path

# EDT src subfolder → (qualified prefix, Russian singular, Russian plural for object_type filter)
FOLDER_TYPE_MAP: dict[str, tuple[str, str, str]] = {
    "Catalogs": ("Справочник", "Справочник", "Справочники"),
    "Documents": ("Документ", "Документ", "Документы"),
    "AccumulationRegisters": (
        "РегистрНакопления",
        "Регистр накопления",
        "РегистрыНакопления",
    ),
    "InformationRegisters": (
        "РегистрСведений",
        "Регистр сведений",
        "РегистрыСведений",
    ),
    "AccountingRegisters": (
        "РегистрБухгалтерии",
        "Регистр бухгалтерии",
        "РегистрыБухгалтерии",
    ),
    "CalculationRegisters": (
        "РегистрРасчета",
        "Регистр расчета",
        "РегистрыРасчета",
    ),
    "CommonModules": ("ОбщийМодуль", "Общий модуль", "ОбщиеМодули"),
    "Enums": ("Перечисление", "Перечисление", "Перечисления"),
    "Constants": ("Константа", "Константа", "Константы"),
    "Reports": ("Отчет", "Отчет", "Отчеты"),
    "DataProcessors": ("Обработка", "Обработка", "Обработки"),
    "BusinessProcesses": ("БизнесПроцесс", "Бизнес-процесс", "БизнесПроцессы"),
    "Tasks": ("Задача", "Задача", "Задачи"),
    "ChartsOfCharacteristicTypes": (
        "ПланВидовХарактеристик",
        "План видов характеристик",
        "ПланыВидовХарактеристик",
    ),
    "ChartsOfAccounts": ("ПланСчетов", "План счетов", "ПланыСчетов"),
    "ChartsOfCalculationTypes": (
        "ПланВидовРасчета",
        "План видов расчета",
        "ПланыВидовРасчета",
    ),
    "ExchangePlans": ("ПланОбмена", "План обмена", "ПланыОбмена"),
    "CommonCommands": ("ОбщаяКоманда", "Общая команда", "ОбщиеКоманды"),
    "CommonForms": ("ОбщаяФорма", "Общая форма", "ОбщиеФормы"),
    "CommonTemplates": ("ОбщийМакет", "Общий макет", "ОбщиеМакеты"),
    "CommonPictures": ("ОбщаяКартинка", "Общая картинка", "ОбщиеКартинки"),
    "Roles": ("Роль", "Роль", "Роли"),
    "Subsystems": ("Подсистема", "Подсистема", "Подсистемы"),
    "ScheduledJobs": ("РегламентноеЗадание", "Регламентное задание", "РегламентныеЗадания"),
    "EventSubscriptions": (
        "ПодпискаНаСобытие",
        "Подписка на событие",
        "ПодпискиНаСобытия",
    ),
    "WebServices": ("ВебСервис", "Веб-сервис", "ВебСервисы"),
    "HTTPServices": ("HTTPСервис", "HTTP-сервис", "HTTPСервисы"),
    "DefinedTypes": ("ОпределяемыйТип", "Определяемый тип", "ОпределяемыеТипы"),
    "FunctionalOptions": (
        "ФункциональнаяОпция",
        "Функциональная опция",
        "ФункциональныеОпции",
    ),
    "CommandGroups": ("ГруппаКоманд", "Группа команд", "ГруппыКоманд"),
    "DocumentJournals": ("ЖурналДокументов", "Журнал документов", "ЖурналыДокументов"),
    "DocumentNumerators": (
        "НумераторДокументов",
        "Нумератор документов",
        "НумераторыДокументов",
    ),
    "Sequences": ("Последовательность", "Последовательность", "Последовательности"),
    "FilterCriteria": ("КритерийОтбора", "Критерий отбора", "КритерииОтбора"),
    "SettingsStorages": ("ХранилищеНастроек", "Хранилище настроек", "ХранилищаНастроек"),
    "StyleItems": ("ЭлементСтиля", "Элемент стиля", "ЭлементыСтиля"),
    "Languages": ("Язык", "Язык", "Языки"),
    "SessionParameters": (
        "ПараметрСеанса",
        "Параметр сеанса",
        "ПараметрыСеанса",
    ),
}

# XML root local name (mdclass:Catalog → Catalog) → qualified prefix when folder unknown
ROOT_TAG_TYPE_MAP: dict[str, str] = {
    "Catalog": "Справочник",
    "Document": "Документ",
    "AccumulationRegister": "РегистрНакопления",
    "InformationRegister": "РегистрСведений",
    "AccountingRegister": "РегистрБухгалтерии",
    "CalculationRegister": "РегистрРасчета",
    "CommonModule": "ОбщийМодуль",
    "Enum": "Перечисление",
    "Constant": "Константа",
    "Report": "Отчет",
    "DataProcessor": "Обработка",
    "BusinessProcess": "БизнесПроцесс",
    "Task": "Задача",
    "ChartOfCharacteristicTypes": "ПланВидовХарактеристик",
    "ChartOfAccounts": "ПланСчетов",
    "ChartOfCalculationTypes": "ПланВидовРасчета",
    "ExchangePlan": "ПланОбмена",
    "CommonCommand": "ОбщаяКоманда",
    "CommonForm": "ОбщаяФорма",
    "CommonTemplate": "ОбщийМакет",
    "CommonPicture": "ОбщаяКартинка",
    "Role": "Роль",
    "Subsystem": "Подсистема",
    "ScheduledJob": "РегламентноеЗадание",
    "EventSubscription": "ПодпискаНаСобытие",
    "WebService": "ВебСервис",
    "HTTPService": "HTTPСервис",
    "DefinedType": "ОпределяемыйТип",
    "FunctionalOption": "ФункциональнаяОпция",
    "CommandGroup": "ГруппаКоманд",
    "DocumentJournal": "ЖурналДокументов",
    "DocumentNumerator": "НумераторДокументов",
    "Sequence": "Последовательность",
    "FilterCriterion": "КритерийОтбора",
    "SettingsStorage": "ХранилищеНастроек",
    "StyleItem": "ЭлементСтиля",
    "Language": "Язык",
    "SessionParameter": "ПараметрСеанса",
}


def folder_for_mdo(mdo_path: Path, source_root: Path) -> str | None:
    try:
        rel = mdo_path.relative_to(source_root)
        if rel.parts:
            return rel.parts[0]
    except ValueError:
        pass
    return None


def type_info_for_path(mdo_path: Path, source_root: Path, root_tag: str) -> tuple[str, str, str]:
    """
    Return (qualified_prefix, type_singular_ru, type_plural_ru).
    """
    folder = folder_for_mdo(mdo_path, source_root)
    if folder and folder in FOLDER_TYPE_MAP:
        prefix, singular, plural = FOLDER_TYPE_MAP[folder]
        return prefix, singular, plural

    prefix = ROOT_TAG_TYPE_MAP.get(root_tag, root_tag)
    return prefix, prefix, prefix


def build_full_name(prefix: str, name: str) -> str:
    return f"{prefix}.{name}"


def object_type_matches_filter(type_plural: str, type_prefix: str, filter_value: str) -> bool:
    if not filter_value:
        return True
    normalized = filter_value.strip()
    if not normalized:
        return True
    candidates = {type_plural, type_prefix}
    if normalized in candidates:
        return True
    return normalized.lower() in {c.lower() for c in candidates}
