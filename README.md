# OpenSpec: работа с изменениями

Кирилл, здесь подготовлен локальный набор русских скиллов для OpenSpec `spec-driven`. Структура создана установленным CLI версии 2.1.1. Скиллы проекта находятся в `.agents/skills/`, настройки — в `openspec/config.yaml`.

## Начало работы

Вызови нужный скилл в чате Codex или выбери его в меню скиллов:

```text
$openspec-explore Исследуй варианты решения моей задачи.
$openspec-propose Подготовь изменение для экспорта отчета в CSV.
$openspec-continue-change add-report-export
$openspec-update-change add-report-export: добавь обработку пустого отчета.
$openspec-apply-change add-report-export
$openspec-verify-change add-report-export
$openspec-sync-specs add-report-export
$openspec-archive-change add-report-export
```

Имена в примере условные: изменений и требований продукта пока нет.

- Propose готовит весь комплект, continue-change создает следующий недостающий артефакт.
- Sync нужен только для отдельного слияния до архивирования; обычный archive сам переносит дельты.
- Вызовы с `$` относятся к чату, а не к PowerShell.
- Если новые скиллы не появились в текущем сеансе, открой новый сеанс проекта.

## Структура

```text
.agents/skills/openspec-*/     Русские инструкции и подписи скиллов
AGENTS.md                     Правила агента и обращение по имени
openspec/
  config.yaml                 Схема, язык и правила артефактов
  WORKFLOW.md                 Общие правила и форматы
  specs/                      Согласованное поведение по возможностям
  changes/                    Активные изменения
    archive/                  Завершенные изменения
```

CLI добавляет `changes/<имя>/.openspec.yaml`, затем агент готовит `proposal.md`, `specs/<возможность>/spec.md`, при необходимости `design.md`, затем `tasks.md`. Шаблоны поступают из `openspec instructions`; отдельная копия схемы в проекте не нужна.

## Команды PowerShell

```powershell
openspec --version
openspec list
openspec list --specs
openspec status --change add-report-export --json
openspec validate add-report-export --type change --strict --no-interactive
openspec validate --all --strict --no-interactive
```

В пустом проекте последняя команда может сообщить, что проверять нечего: это не подтверждение корректности будущих изменений. Проверка CLI оценивает документы; поведение программы проверяется отдельно.

`openspec init` и `openspec update` могут перезаписать адаптированные скиллы стандартными инструкциями. Перед обновлением сохрани локальные правки и проверь различия после него. Глобальные настройки OpenSpec для работы с проектом менять не требуется.

## Основание

- [Схема spec-driven](https://openspec.dev/docs/schemas/spec-driven)
- [Глоссарий OpenSpec](https://github.com/Fission-AI/OpenSpec/blob/main/docs/glossary.md)
- [Концепции OpenSpec](https://github.com/Fission-AI/OpenSpec/blob/main/docs/concepts.md)
- [Справочник CLI](https://openspec.dev/docs/cli)

Документация сверена 10 декабря 2026 года. При расхождении версий проверяй параметры через `openspec <команда> --help` и инструкции установленной схемы.
