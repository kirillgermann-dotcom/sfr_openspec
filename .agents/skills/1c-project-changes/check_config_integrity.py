"""Статическая проверка иерархической XML-выгрузки 1С, только чтение."""

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
from uuid import UUID
import xml.etree.ElementTree as ET

FOLDERS = {
    "Language": "Languages",
    "Subsystem": "Subsystems",
    "StyleItem": "StyleItems",
    "CommonPicture": "CommonPictures",
    "SessionParameter": "SessionParameters",
    "Role": "Roles",
    "CommonTemplate": "CommonTemplates",
    "FilterCriterion": "FilterCriteria",
    "CommonModule": "CommonModules",
    "ExchangePlan": "ExchangePlans",
    "XDTOPackage": "XDTOPackages",
    "WebService": "WebServices",
    "HTTPService": "HTTPServices",
    "ScheduledJob": "ScheduledJobs",
    "SettingsStorage": "SettingsStorages",
    "FunctionalOption": "FunctionalOptions",
    "FunctionalOptionsParameter": "FunctionalOptionsParameters",
    "Bot": "Bots",
    "CommonCommand": "CommonCommands",
    "CommandGroup": "CommandGroups",
    "Constant": "Constants",
    "CommonForm": "CommonForms",
    "Catalog": "Catalogs",
    "Document": "Documents",
    "DocumentJournal": "DocumentJournals",
    "Enum": "Enums",
    "Report": "Reports",
    "DataProcessor": "DataProcessors",
    "InformationRegister": "InformationRegisters",
    "AccumulationRegister": "AccumulationRegisters",
    "ChartOfCharacteristicTypes": "ChartsOfCharacteristicTypes",
}

# cfg:<Word>.<Name> -> base kind
TYPE_SUFFIX = {
    "CatalogRef": "Catalog", "CatalogObject": "Catalog", "CatalogManager": "Catalog",
    "CatalogSelection": "Catalog", "CatalogList": "Catalog",
    "DocumentRef": "Document", "DocumentObject": "Document", "DocumentManager": "Document",
    "DocumentSelection": "Document", "DocumentList": "Document",
    "EnumRef": "Enum",
    "ReportRef": "Report", "ReportObject": "Report",
    "DataProcessorRef": "DataProcessor", "DataProcessorObject": "DataProcessor",
    "InformationRegisterRef": "InformationRegister",
    "InformationRegisterRecordSet": "InformationRegister",
    "InformationRegisterManager": "InformationRegister",
    "AccumulationRegisterRef": "AccumulationRegister",
    "AccumulationRegisterRecordSet": "AccumulationRegister",
    "AccumulationRegisterManager": "AccumulationRegister",
    "ExchangePlanRef": "ExchangePlan", "ExchangePlanObject": "ExchangePlan",
    "ChartOfCharacteristicTypesRef": "ChartOfCharacteristicTypes",
    "ChartOfCharacteristicTypesObject": "ChartOfCharacteristicTypes",
    "ConstantRef": "Constant", "ConstantValueManager": "Constant",
    "DocumentJournalRef": "DocumentJournal",
}


ORDERS = {
    "Document": ("Attribute", "Form", "TabularSection", "Template", "Command"),
    "Catalog": ("Attribute", "TabularSection", "Form", "Template", "Command"),
    "FormAttributes": ("Attribute", "ConditionalAppearance"),
}


def order_errors(container, kind):
    """Вернуть нарушения порядка непосредственных дочерних узлов."""
    errors = []
    previous = -1
    conditional_count = 0
    for child in container:
        name = child.tag.rsplit("}", 1)[-1]
        if name not in ORDERS[kind]:
            errors.append(f"Неизвестный элемент {name} в {kind}")
            continue
        position = ORDERS[kind].index(name)
        if position < previous:
            errors.append(f"Неверный порядок: {name} в {kind}")
        previous = position
        if kind == "FormAttributes" and name == "ConditionalAppearance":
            conditional_count += 1
    if conditional_count > 1:
        errors.append("Более одного ConditionalAppearance в Attributes")
    return errors



MD = "http://v8.1c.ru/8.3/MDClasses"
FORM = "http://v8.1c.ru/8.3/xcf/logform"
FOLDERS = dict(FOLDERS, ChartOfAccounts="ChartsOfAccounts",
               ChartOfCalculationTypes="ChartsOfCalculationTypes",
               AccountingRegister="AccountingRegisters", CalculationRegister="CalculationRegisters",
               Sequence="Sequences", IntegrationService="IntegrationServices",
               BusinessProcess="BusinessProcesses", Task="Tasks", DefinedType="DefinedTypes",
               CommonAttribute="CommonAttributes", EventSubscription="EventSubscriptions",
               ExternalDataSource="ExternalDataSources", Interface="Interfaces", Style="Styles")
NESTED = {"Form": "Forms", "Template": "Templates", "Command": "Commands"}
NO_RIGHTS = {"Enum", "FunctionalOption", "DefinedType", "CommonModule", "CommonPicture",
             "CommonTemplate", "SettingsStorage"}
IDENTIFIER = re.compile(r"[^\W\d]\w*\Z", re.UNICODE)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def child_text(node, name):
    return next(((c.text or "").strip() for c in node if local(c.tag) == name), "")


@dataclass(frozen=True)
class Issue:
    level: str
    code: str
    path: str
    message: str


class Validator:
    def __init__(self, source, base=None, require_standalone=()):
        self.source = Path(source).resolve()
        self.base = Path(base).resolve() if base else None
        self.require_standalone = set(require_standalone)
        self.issues = []
        self.trees = {}
        self.index = {}
        self.objects = {}
        self.registrations = []
        self.uuid_owners = {}
        self.generated = {}
        self.extension = False
        self.external_index = {}

    def issue(self, code, path, message, level="error"):
        rel = Path(path).relative_to(self.source).as_posix() if Path(path).is_absolute() else str(path)
        self.issues.append(Issue(level, code, rel, message))

    def run(self):
        config = self.source / "Configuration.xml"
        if not self.source.is_dir() or not config.is_file():
            self.issue("INPUT", "Configuration.xml", "Не найден корневой файл иерархической выгрузки")
            return self.report(2)
        for path in sorted(self.source.rglob("*")):
            if not path.is_file() or not (path.suffix.lower() == ".xml" or
                                         path.name == "StandaloneConfigurationContent.bin"):
                continue
            try:
                self.trees[path] = ET.parse(path).getroot()
            except (ET.ParseError, OSError, ValueError) as exc:
                self.issue("XML", path, str(exc))
        root = self.trees.get(config)
        if root is None or root.tag != f"{{{MD}}}MetaDataObject" or not any(
                local(c.tag) == "Configuration" for c in root):
            self.issue("FORMAT", config, "Ожидается MetaDataObject/Configuration; поддержана иерархическая XML-выгрузка")
            return self.report(2)
        self.extension = any(local(n.tag) == "ConfigurationExtensionPurpose" for n in root.iter())
        if self.extension:
            self.issue("PARTIAL_ORDER", config,
                       "Порядок ChildObjects расширения не проверяется: заимствованные и собственные объекты могут группироваться отдельно",
                       "warning")
        # Первый проход: все определения, включая вложенные реквизиты и формы.
        for path, tree in self.trees.items():
            if tree.tag == f"{{{MD}}}MetaDataObject":
                self.metadata(path, tree)
        if self.base:
            base_validator = Validator(self.base)
            base_report = base_validator.run()
            self.external_index = base_validator.index
            if base_report["exit_code"]:
                self.issue("BASE", "Configuration.xml", "Основная конфигурация --base имеет ошибки; проверьте ее отдельно")
        # Второй проход: ссылки больше не зависят от порядка чтения файлов.
        registered = set()
        for address, path, expected in self.registrations:
            registered.add(address)
            if address not in self.index:
                self.issue("MISSING_FILE", path, f"Для {address} нет описания: {expected}")
            elif self.index[address] != expected:
                self.issue("OBJECT_PATH", path, f"{address} должен находиться в {expected.relative_to(self.source)}")
        for address, path in self.objects.items():
            if not address.startswith("Configuration.") and address not in registered:
                self.issue("UNREGISTERED", path, f"Файл {address} не зарегистрирован в ChildObjects родителя")
        for path, tree in self.trees.items():
            self.references(path, tree)
            if local(tree.tag) == "Rights":
                self.rights(path, tree)
            if tree.tag == f"{{{FORM}}}Form":
                self.form(path, tree)
            if local(tree.tag) == "StandaloneContent":
                self.standalone(path, tree)
        standalone = self.source / "Ext/StandaloneConfigurationContent.bin"
        if self.require_standalone and standalone not in self.trees:
            self.issue("STANDALONE", standalone, "Не найден XML-файл состава автономной конфигурации")
        return self.report()

    def metadata(self, path, tree):
        if len(tree) != 1:
            self.issue("OBJECT", path, "Ожидается одно описание объекта в MetaDataObject")
            return
        obj = tree[0]
        kind = local(obj.tag)
        if not obj.get("uuid"):
            self.issue("UUID", path, "У описания объекта отсутствует uuid")
        props = obj.find(f"{{{MD}}}Properties")
        name = child_text(props, "Name") if props is not None else ""
        if not IDENTIFIER.fullmatch(name):
            self.issue("NAME", path, f"Некорректное имя объекта: {name!r}")
        parts = path.relative_to(self.source).with_suffix("").parts
        reverse = {v: k for k, v in (FOLDERS | NESTED).items()}
        if path.name == "Configuration.xml":
            address = f"Configuration.{name}"
        elif len(parts) % 2 == 0 and all(parts[i] in reverse for i in range(0, len(parts), 2)):
            address = ".".join(f"{reverse[parts[i]]}.{parts[i+1]}" for i in range(0, len(parts), 2))
            if parts[-1] != name or reverse[parts[-2]] != kind:
                self.issue("NAME_PATH", path, f"Описание {kind}.{name} не соответствует пути файла")
        else:
            self.issue("UNSUPPORTED", path, f"Не распознан путь метаданных {kind}", "warning")
            return
        if address in self.objects:
            self.issue("DUPLICATE_OBJECT", path, f"Повторное описание {address}")
        self.objects[address] = path
        self.index[address] = path
        if kind in {"Form", "CommonForm"}:
            form_type = child_text(props, "FormType") if props is not None else ""
            if form_type == "Managed":
                form_file = path.with_suffix("") / "Ext/Form.xml"
                if not form_file.is_file():
                    self.issue("FORM_FILE", path, f"Нет файла управляемой формы: {form_file.relative_to(self.source)}")
            elif form_type:
                self.issue("UNSUPPORTED", path, f"Содержимое формы {form_type} не проверено", "warning")
        for n in obj.iter():
            if "uuid" in n.attrib:
                self.identifier(path, n.get("uuid"), self.uuid_owners, "UUID")
            if local(n.tag) in {"TypeId", "ValueId"}:
                self.identifier(path, n.text or "", self.generated, "GENERATED_ID")
        self.children(path, obj, address)

    def identifier(self, path, text, owners, code):
        try:
            value = str(UUID(text))
            if UUID(value).int == 0:
                raise ValueError("нулевой UUID")
        except (ValueError, AttributeError):
            self.issue(code, path, f"Некорректный идентификатор: {text!r}")
            return
        if value in owners:
            self.issue(code, path, f"Повторный идентификатор {value}, первое вхождение: {owners[value]}")
        else:
            owners[value] = path.relative_to(self.source).as_posix()

    def children(self, path, obj, address):
        container = obj.find(f"{{{MD}}}ChildObjects")
        if container is None:
            return
        kind = local(obj.tag)
        if kind in ORDERS and not self.extension:
            for error in order_errors(container, kind):
                self.issue("ORDER", path, error)
        seen = set()
        for child in container:
            ck = local(child.tag)
            props = child.find(f"{{{MD}}}Properties")
            name = child_text(props, "Name") if props is not None else (child.text or "").strip()
            if not IDENTIFIER.fullmatch(name):
                self.issue("CHILD_NAME", path, f"Некорректное имя {ck}: {name!r}")
                continue
            ca = f"{address}.{ck}.{name}" if kind != "Configuration" else f"{ck}.{name}"
            if ca in seen:
                self.issue("DUPLICATE_CHILD", path, f"Повторная регистрация {ca}")
            seen.add(ca)
            if props is not None:
                self.index[ca] = path
                self.children(path, child, ca)
            else:
                folder = FOLDERS.get(ck) if kind == "Configuration" else (NESTED | {"Subsystem": "Subsystems"}).get(ck)
                if folder:
                    parent = self.source if kind == "Configuration" else path.with_suffix("")
                    self.registrations.append((ca, path, parent / folder / f"{name}.xml"))
                else:
                    self.issue("UNSUPPORTED", path, f"Не проверена файловая регистрация {ca}", "warning")

    def reference(self, path, address):
        parts = address.split(".")
        if len(parts) < 2 or parts[0] not in FOLDERS or parts[0] == "Configuration":
            return
        index = self.index | self.external_index
        top = ".".join(parts[:2])
        severity = "warning" if self.extension and not self.base else "error"
        if top not in index:
            self.issue("REFERENCE", path, f"Не найден объект {top}", severity)
        elif len(parts) > 2 and parts[2] in {"Form", "Template", "Command", "Attribute", "EnumValue",
                                                         "TabularSection", "Dimension", "Resource", "Subsystem"}:
            # Проверяем явные подчиненные объекты, системные StandardAttribute/EmptyRef пропускаем.
            prefix = ".".join(parts[:4])
            if prefix not in index:
                self.issue("CHILD_REFERENCE", path, f"Не найден подчиненный объект {prefix}", severity)

    def references(self, path, tree):
        refs = set()
        for n in tree.iter():
            text = (n.text or "").strip()
            if len(n) == 0 and text.split(".", 1)[0] in FOLDERS:
                refs.add(text)
            if local(n.tag) == "Type" and text.startswith("cfg:") and "." in text:
                word, name = text[4:].split(".", 1)
                kind = TYPE_SUFFIX.get(word)
                if not kind:
                    kind = next((k for k in FOLDERS if word.startswith(k) and
                                 word[len(k):] in {"Ref", "Object", "Manager", "Selection", "List", "RecordSet", "RecordKey"}), None)
                if kind:
                    refs.add(f"{kind}.{name}")
        for ref in sorted(refs):
            self.reference(path, ref)

    def rights(self, path, root):
        seen = set()
        for obj in root:
            if local(obj.tag) != "object":
                continue
            name = child_text(obj, "name")
            if not name:
                self.issue("RIGHT_OBJECT", path, "Пустое имя объекта прав")
            if name in seen:
                self.issue("RIGHT_OBJECT", path, f"Повторный объект прав {name}")
            seen.add(name)
            if name.split(".", 1)[0] in NO_RIGHTS:
                self.issue("UNSUPPORTED_RIGHTS", path, f"У {name} нет прав в ролях; удалите целый object")
            rights = set()
            for right in obj:
                if local(right.tag) != "right":
                    continue
                rn = child_text(right, "name")
                if not rn or rn in rights or child_text(right, "value") not in {"true", "false"}:
                    self.issue("RIGHT_VALUE", path, f"Некорректное или повторное право {name}: {rn}")
                rights.add(rn)

    def form(self, path, root):
        attributes = root.find(f"{{{FORM}}}Attributes")
        if attributes is not None:
            for error in order_errors(attributes, "FormAttributes"):
                self.issue("ORDER", path, error)
        # ID элементов, реквизитов и команд принадлежат разным областям.
        items = [n for c in root if local(c.tag) in {"ChildItems", "AutoCommandBar"} for n in c.iter()]
        groups = [items]
        for section in ("Attributes", "Commands", "Parameters"):
            container = root.find(f"{{{FORM}}}{section}")
            if container is not None:
                groups.append(list(container))
        for group in groups:
            ids, names = set(), set()
            for n in group:
                value, name = n.get("id"), n.get("name")
                if value is not None:
                    try:
                        value = int(value)
                    except ValueError:
                        self.issue("FORM_ID", path, f"Не целочисленный ID {value!r}")
                    if value in ids:
                        self.issue("FORM_ID", path, f"Повторный ID {value} в одной области формы")
                    ids.add(value)
                if name is not None and value is not None:
                    if name in names:
                        self.issue("FORM_NAME", path, f"Повторное имя {name} в одной области формы")
                    names.add(name)
        if path.parent.name == "Ext" and path.name == "Form.xml":
            module = path.parent / "Form/Module.bsl"
            events = [n for n in root.iter() if local(n.tag) == "Event" and (n.text or "").strip()]
            if events and not module.is_file():
                self.issue("FORM_MODULE", path, "У формы есть события, но нет Form/Module.bsl")

    def standalone(self, path, tree):
        values = [child_text(n, "Metadata") for n in tree if local(n.tag) == "UsedItem"]
        if len(values) != len(set(values)) or "" in values:
            self.issue("STANDALONE", path, "Пустые или повторные записи состава автономной конфигурации")
        for missing in sorted(self.require_standalone - set(values)):
            self.issue("STANDALONE", path, f"В автономной конфигурации отсутствует {missing}")

    def report(self, exit_code=None):
        self.issues = sorted(set(self.issues), key=lambda x: (x.path, x.code, x.message, x.level))
        errors = sum(i.level == "error" for i in self.issues)
        warnings = len(self.issues) - errors
        return {"source": str(self.source), "files": len(self.trees), "objects": len(self.objects),
                "errors": errors, "warnings": warnings, "exit_code": exit_code if exit_code is not None else int(errors > 0),
                "issues": [asdict(i) for i in self.issues]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default=str(Path(__file__).resolve().parents[1] / "configuration"))
    parser.add_argument("--base", help="Основная конфигурация для проверки ссылок расширения")
    parser.add_argument("--json", action="store_true", help="JSON в stdout")
    parser.add_argument("--require-standalone", action="append", default=[], metavar="ADDRESS",
                        help="Обязательный объект автономной конфигурации; параметр можно повторять")
    parser.add_argument("--warnings-as-errors", action="store_true")
    args = parser.parse_args(argv)
    result = Validator(args.source, args.base, args.require_standalone).run()
    if args.warnings_as_errors and result["warnings"] and result["exit_code"] == 0:
        result["exit_code"] = 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for issue in result["issues"]:
            print(f"[{issue['level'].upper()} {issue['code']}] {issue['path']}: {issue['message']}")
        print(f"Файлов XML: {result['files']}; объектов: {result['objects']}; ошибок: {result['errors']}; предупреждений: {result['warnings']}.")
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
