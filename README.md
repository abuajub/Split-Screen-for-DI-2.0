# Split-Screen for Disney Infinity 2.0

[English](README.en.md)

Патч для **Disney Infinity 2.0 Gold Edition на Windows**, который добавляет локальную игру вдвоём на одном экране. В репозитории хранятся скрипты сборки. Для сборки нужны файлы вашей копии игры.

## Как играть вдвоём

1. Запустите игру и загрузите мир. Начните с Toy Box.
2. Удерживайте **Start / Menu** на геймпаде второго игрока примерно одну секунду.
3. Если игра попросит установить фигурку, выберите персонажа гостя в виртуальной базе.

Первый игрок может играть с клавиатурой и мышью или с отдельным геймпадом. Если подключено несколько геймпадов, второй игрок входит со свободного устройства с поддержкой XInput. Патч также дорабатывает камеры, управление меню и редактором Toy Box, выбор фигурок и дисков силы для гостя.

Если геймпад один, удерживайте **Start / Menu** примерно секунду. Первый игрок автоматически перейдёт на клавиатуру и мышь, а геймпад перейдёт второму.

В **Настройках** главного меню можно выбрать язык игры. После подтверждения игра закроется и применит выбранный язык при следующем запуске.

В том же меню можно отдельно задать **Имя игрока 1** и **Имя игрока 2**. Имена появляются в списках игроков, применяются сразу и сохраняются для следующих запусков.

## Известные ошибки

- В режиме общего экрана игроки не могут принять приглашения друг друга.
- Когда подключён второй игрок, при открытии меню «Подвиги» выкидывает из игры.

## Установка и восстановление

Если у вас есть готовая папка `Split Screen for DI 2.0 v63`, закройте игру, запустите `Install.cmd` и укажите папку с `DisneyInfinity2.exe`. Установщик сначала сохраняет и проверяет копии трёх файлов в `Split-Screen Backups` внутри папки игры, затем заменяет файлы. При ошибке замены он пытается восстановить уже заменённые файлы из копий.

Для ручной установки сначала скопируйте перечисленные файлы из папки игры в резервную папку, сохранив структуру каталогов. Затем скопируйте туда, где установлена игра, одноимённые файлы из папки сборки.

- `DisneyInfinity2.exe`
- `assets/controls/controls.zip`
- `assets/presentation/presentation.zip`

Чтобы вернуть состояние до установки, закройте игру и скопируйте эти файлы из нужной резервной копии обратно в папку игры с заменой.

## Сборка из исходников

Понадобятся Python 3.10 или новее, пакеты `pefile` и `keystone-engine`, а также исходные файлы совместимой сборки игры. Скрипты сверяют SHA-256 исполняемого файла и архивов, для которых зафиксирована исходная версия. Собирать патч следует из чистых файлов или их резервных копий.

Для обработки игровых архивов используются вспомогательные модули из проекта [Restored Multiplayer for Disney Infinity 1.0 Gold Edition](https://github.com/accountrev/infinity-restored-mp). Папка `infinity-restored-mp-main` должна находиться в `Downloads` вашего профиля Windows. Если она расположена в другом месте, поправьте путь `REFERENCE` в [build_collection_assets.py](build_collection_assets.py).

Выполните из корня этого репозитория в PowerShell. Если папка `infinity-restored-mp-main` уже есть в `Downloads`, пропустите `git clone`.

```powershell
py -m pip install pefile keystone-engine
git clone https://github.com/accountrev/infinity-restored-mp.git "$env:USERPROFILE\Downloads\infinity-restored-mp-main"
```

В `$stock` укажите путь к папке с чистыми файлами игры, а для `$out` выберите новую выходную папку. Скрипты создают новые файлы и останавливаются, если выходной файл с таким именем уже существует.

```powershell
$stock = 'C:\Games\Disney Infinity 2.0 Gold Edition'
$out = 'build\split-screen'

py .\build_toybox_test.py "$stock\DisneyInfinity2.exe" "$out\DisneyInfinity2.exe" --arenas-and-discs --language-settings --player-name-settings

py .\build_collection_assets.py `
  "$stock\assets\presentation\presentation.zip" "$out\intermediate\presentation.zip" `
  --guest-discs --language-settings --player-name-settings `
  --reader-controls "$stock\assets\controls\controls.zip" "$out\intermediate\controls.zip"

py .\build_collection_assets.py `
  "$out\intermediate\presentation.zip" "$out\assets\presentation\presentation.zip" `
  --shared-editor-ui `
  --editor-controls "$out\intermediate\controls.zip" "$out\assets\controls\controls.zip"
```

Для установки используйте три файла из корня `$out` и его каталога `assets`. Папка `intermediate` нужна для этапов сборки.

## Дополнительные скрипты

- [build_collection_assets.py](build_collection_assets.py) поддерживает сборку дополнительных архивов окна виртуальной базы и игровых предупреждений. Доступные параметры выводит `py .\build_collection_assets.py --help`.
- [restore_playset_pvp.py](restore_playset_pvp.py) восстанавливает записи PvP-испытаний в архивах Avengers и Guardians of the Galaxy.
- [restore_waterfront.py](restore_waterfront.py) восстанавливает PvP-испытания Waterfront и Statue of Liberty в наборе Spider-Man.
