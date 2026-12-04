# Basiubins Addons

Blender extension repository (Blender 4.2+) with auto-update support.

## Подключение в Blender

1. **Edit → Preferences → Get Extensions → Repositories** (выпадающее меню справа сверху) → **+** → **Add Remote Repository**
2. URL: `https://basubz.github.io/basiubins-addons/index.json`
3. Включить **Check for Updates on Startup**
4. Во вкладке **Get Extensions** найти аддон и нажать **Install**

После этого Blender сам будет предлагать обновления при запуске.

## Аддоны

| Аддон | Описание |
|---|---|
| [Bone Custom Shape from Mesh](addons/bone_custom_shape_from_mesh) | Назначить меш кастом шейпом на кость с сохранением положения, быстрый вход в эдит шейпа и возврат к кости, Symmetrize Custom Shape — зеркалит шейп с .L на .R и обратно (Pose Mode → ПКМ / Pose / Bone → Custom Shape) |
| [Copy Only Selected](addons/copy_only_selected) | Ctrl/Cmd+C в Object Mode копирует только выделенные объекты — без родителей, целей констрейнтов и объектов из модификаторов (если они не выделены). Опции в настройках аддона |
| [Bone Gradient](addons/bone_gradient) | Градиент веса от тела кости (капсулы) во все стороны, режим Weight Paint |
| [Rigify Color L/R](addons/rigify_color_lr) | Кнопка «Generate & Color» для Rigify: цвета костей, фикс DEF, глаза, asset-механизм, IK/FK-переключатели, эмоции бровей, формы root/torso; при перегенерации сохраняет ручные правки рига (виджеты, цвета, слои, констрейнты, драйверы, добавленные кости), а изменения метарига и генератора (паренты, констрейнты, драйверы) доходят до нового рига |
| [KK Simple Limbs (Rigify feature set)](addons/kk_simple_limbs_fs) | Фьючер-сет Rigify KK Simple Limbs (ноги, руки, глаза, рты, брови степлера и антистеплера). При включении и каждом обновлении сам кладёт фьючер-сет в папку Rigify и обновляет типы ригов — без zip и Install Feature Set from File. Правки фьючер-сета делаются в `addons/kk_simple_limbs_fs/feature_set/kk_simple_limbs/` |
| [Reset Bone Custom Properties](addons/reset_bone_custom_props) | Сброс кастом проперти костей к дефолтным значениям (Pose Mode, Alt+T или Pose → Clear Transform) |
| [Sculpt Frames](addons/sculpt_frames) | Покадровый скульпт шейпкеями: в Sculpt Mode жмёшь **+** (клавиша =) — на текущем кадре появляется новый шейп-кей с копией видимой формы, ключи ставятся ступенькой, активный шейп-кей сам переключается при смене кадра, так что скульптишь всегда видимый кадр. **−** удаляет кадр. Панель: 3D View → N → Sculpt Frames (список кадров, переходы, пустой кадр от Basis) |
| [Startup File Sync](addons/startup_file_sync) | Один startup.blend на всех компах через GitHub: при установке и каждом обновлении аддон сам кладёт startup.blend из репозитория в конфиг Blender (старый — в startup.blend.bak). Отправить свой: File → Defaults → Save Startup File, затем File → Defaults → Publish Startup File to GitHub — копирует файл в локальный клон репо, поднимает версию, коммитит и пушит. На другом компе прилетает как обычное обновление аддона, новый старт ап — со следующего запуска или File → New |
| [WIP Playblast Look](addons/wip_playblast_look) | Вид «сермат» для WIP-плейбластов в один клик: матcап + кавити + контур + лёгкий wireframe, толстые контролы рига без In Front, светлый фон вместо чёрного; кнопка рендера плейбласта по пути из файла и полный откат вьюпорта, костей, мира и темы (3D View → N-панель → WIP Look) |

## Как выпустить обновление

1. Изменить код в `addons/<addon>/`
2. Поднять `version` в `addons/<addon>/blender_manifest.toml` (например `1.2.0` → `1.2.1`)
3. `git commit` + `git push`

GitHub Action соберёт zip, обновит `index.json` и опубликует на GitHub Pages (~1 мин). Без повышения версии Blender обновление не увидит.

Новый аддон: создать папку `addons/<id>/` с `__init__.py` и `blender_manifest.toml`.

Проверить локально: `python3 build.py` (результат в `dist/`).
