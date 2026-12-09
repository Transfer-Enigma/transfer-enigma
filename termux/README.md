# Запуск Transfer Enigma на Termux (Android)

Порт docker-инфраструктуры на нативный Termux. Docker-демона на Android быть не может,
поэтому все сервисы из `docker-compose*.yml` заменены на **runit-сервисы** (`termux-services`),
а nginx используется обычным пакетом из `pkg`.

**Область порта:** код порта живёт **внутри `termux/`** — этот файл (гайд),
`termux/AGENTS.md` (память агентов по порту), `termux/scripts/`, `termux/sv/`,
`termux/nginx/`. Команды запуска — из **корневого `Makefile`**: он сам определяет
платформу (`uname` → `PLATFORM=termux|desktop`, по умолчанию `auto`) и на Android
вызывает `termux/scripts/*`, поэтому здесь работают обычные `make install` /
`make start` / `make lint` без суффиксов. Файлы вне `termux/`, которые добавила
ветка `feature/stack-generator` (закреплены в `termux/AGENTS.md`): корневые
`Makefile` (диспетчер платформ), `.gitignore` (`/generated/`,
`/docker-compose.generated*.yml`), `AGENTS.md`, плюс общий генератор
`tools/stackgen/` и лаунчер `scripts/stack-up.sh` (присоединки `Stack:`/`Scripts:`).
Два исключения порта прежних веток — `Python/apps/shared/logger.py` +
`Python/apps/shared/config.py`: каталог логов читается из `Settings.LOG_DIR`
(env `LOG_DIR`, по умолчанию прежний `/var/log/app`, создать который на Termux
без root нельзя).

Ветка: `feature/stack-generator` (на базе `feature/termux-support`).

---

## Что изменилось по сравнению с docker

| В docker | На Termux |
|---|---|
| `docker compose up` | `termux/scripts/start.sh` (сам выдерживает порядок `depends_on`) |
| контейнеры с общим DNS (`auth`, `calculator`, `backadmin`, `redis`) | петля `127.0.0.1`, DNS не нужен |
| `env_file:` в compose | `termux/.env.termux`, который подмешивается к корневому `.env` в каждом скрипте |
| entrypoint-`envsubst` для `config/nginx/conf/*.template` | `termux/scripts/generate.sh` → `tools/stackgen` (плейсхолдеры `@VAR@`, не `${VAR}` — в nginx-конфиге полно собственных `$uri`) |
| образ mariadb создавал БД/пользователя из `MYSQL_*` | `termux/scripts/db-provision.sh` (идемпотентный `CREATE DATABASE/USER/GRANT`) |
| `dbmigrator` (отдельный контейнер) | `termux/scripts/migrate.sh`, вызывается из `start.sh` |
| образ builder собирал фронтенды | `termux/scripts/build-front.sh` |
| `restart: always` | runit (`sv enable/disable`), one-shot'и в runit **не** заводятся |
| nginx слушает `:80` | **`:8090`** (Android без root не даёт порты <1024) |
| `valkey/valkey:alpine` | пакет **`redis`** — в репозитории Termux сервера valkey больше нет, только `valkey-static` |

### Порты

| Сервис | Docker | Termux |
|---|---|---|
| nginx (entry point) | 80 | **8090** |
| calculator | 8080 | 8080, только `127.0.0.1` |
| auth | 8081 | 8081, только `127.0.0.1` |
| backadmin | 8082 | 8082, только `127.0.0.1` |
| MariaDB | 3306 | 3306 |
| redis (valkey-замена) | 6379 | 6379, только `127.0.0.1` |
| vite user (dev) | 5173 | 5173 |
| vite admin (dev) | 3001 | 3001 |
| apache2 `httpd` из пакета | — | держим **`down`**: его `Listen 8080` занят calculator'ом |

---

## Первичная установка

```bash
# 1. Системные пакеты (nginx, redis, python-pandas) + venv + фронтенды + runit-сервисы
make install                     # == termux/scripts/install.sh
make install ARGS=--skip-frontends
termux/scripts/install.sh --skip-apt --skip-python   # только фронтенды

# 1.5. Группа dev + линтеры (ipython, black, pre-commit, isort, flake8)
make install-dev                 # == termux/scripts/install-dev.sh

# 2. Поднять весь стек в правильном порядке
make start                       # == termux/scripts/start.sh
make start ARGS=--dev            # dev: vite-серверы + nginx проксирует на них
make dev                         # то же самое, каноничное имя (работает и на ПК)

# 3. Контроль
make status
make stop
```

Приложение: `http://127.0.0.1:8090/` (с телефона — `http://<ip-телефона>:8090/`,
nginx по умолчанию слушает все интерфейсы).

После первого `start.sh` автозапуск в новых сессиях Termux включается так:

```bash
termux/scripts/setup-services.sh --autostart   # снимает маркер `down`
termux/scripts/setup-services.sh --autostart --dev
```

### Требования

- Termux из F-Droid/GitHub (не Google Play), `pkg install` работает.
- Пакеты: `python`, `uv`, `nodejs-lts` + `npm`, `mariadb`, `nginx`, `redis`, `python-pandas`, `git`, `clang`, `make`, `rust` (rustc/cargo нужны для сборки `pydantic-core`).
- Корневой `.env` существует (`.env.example` → `.env`), пароли БД — любые.
- `pkg install termux-services` и запущенный `runsvdir` (обычно уже есть).

### Что делает `install.sh`

1. `apt-get update` + `apt-get install -y nginx redis python-pandas`.
2. Проверяет наличие `mariadbd`, `uv`, `node`, `npm`, `nginx`, `redis-server`.
3. `uv venv --clear --system-site-packages .venv` — venv видит **системные** `numpy`/`pandas`
   из `pkg` (см. ниже, зачем это критично).
4. `uv export --frozen --no-hashes --group tests` → в цикле
   `uv pip install --no-deps <каждый пакет>` — **по одному**.
5. `build-front.sh` — `npm ci` + сборка обоих фронтендов.
6. `setup-services.sh` — раскладывает сервисы в `$PREFIX/var/service`.

Идемпотентен: можно гонять после `pkg upgrade` или смены lock-файла.
Флаги: `--skip-apt`, `--skip-python`, `--skip-frontends`.

Почему не `uv sync` (как в `Python/Dockerfile`): он строит **все** sdist'ы
параллельно, а ninja берёт все 8 ядер. Пиковая память — гигабайты, и ядро убивает
Termux по SIGKILL **без единого сообщения в логе**. Поштучная установка ограничивает
пик одной сборкой, а всё уже скомпилированное берётся из `~/.cache/uv`.

### Что делает `start.sh`

Воспроизводит порядок `depends_on` из compose:

```
mysqld ─► db-provision ─► redis ─► alembic upgrade head ─► initializer
        ─► [dev] frontend + adminfront ─► calculator/auth/backadmin ─► nginx
```

Одноразовые шаги (`db-provision`, `migrate`, `initializer`) выполняются **из скрипта**,
а не из runit: иначе `runsv` перезапускал бы их бесконечно (это эквивалент
`condition: service_completed_successfully`).

`start.sh` дополнительно пишет маркер `termux/.runtime-mode` (`dev`/`prod`) —
по нему `run-uvicorn.sh` решает, добавлять ли `--reload` (и только если
`watchfiles` импортируется — см. п. 10).

---

## Режимы

| | prod (`make start`) | dev (`make start ARGS=--dev`) |
|---|---|---|
| nginx | отдаёт `Node/apps/*/dist` напрямую | проксирует на vite `5173`/`3001` |
| сервисы | `redis`, `calculator`, `auth`, `backadmin`, `nginx` | + `frontend`, `adminfront` |
| uvicorn | обычный | с `--reload` |
| конфиг nginx | `termux/nginx/nginx.conf` | `termux/nginx/nginx-dev.conf` |

Переключение: остановить (`make stop`), запустить с другим флагом — `generate.sh`
перерисует `$PREFIX/etc/nginx/nginx.conf` и проверит его через `nginx -t`.

Проверка конфига без записи:

```bash
termux/scripts/generate.sh --dev --check
```

---

## Особенности и известные проблемы Termux

### 1. apt-зеркало может быть осиротевшим

Симптом: `apt-cache policy nginx` → `Candidate: (none)`, `apt-cache stats` показывает
~760 пакетов вместо ~5100. Причина: в `sources.list` одно зеркало, а файлы списков
лежат от другого (`mirror.mwt.me_*`), apt их не переиспользует.

Лечение (бэкапы делаются автоматически):

```bash
printf 'deb https://packages-cf.termux.dev/apt/termux-main stable main\n' > $PREFIX/etc/apt/sources.list
printf 'deb https://packages-cf.termux.dev/apt/termux-x11 x11 main\n'        > $PREFIX/etc/apt/sources.list.d/x11.list
apt-get update
```

### 2. `valkey` больше нет — ставится `redis`

`apt-cache policy valkey` → `Candidate: (none)`; есть только `valkey-static` (библиотеки).
`docker-compose.yml` использует `valkey/valkey:alpine`, но протокол RESP одинаков, а `redis-py`
не различает серверы — поэтому сервис `redis` запускает `redis-server` с флагами из compose
(`--appendonly yes --maxmemory 512mb --maxmemory-policy volatile-lru --save …`),
данные лежат **вне репозитория**, в `$PREFIX/var/lib/termux-redis`
(`termux/sv/redis/run`); `config/redis/data/` в репо остался только для docker-раскладки.

### 3. Пакеты собираются из исходников — и убивают Termux по OOM

PyPI отдаёт теги только `android_*` — `manylinux`-колёса не ставятся. Из lock-файла
нативными оказываются `numpy`, `pandas`, `cryptography`, `pydantic-core`, `uvloop`,
`watchfiles`, `bcrypt`, `httptools`, `aiohttp` и ещё несколько.

**Две защиты, обе обязательны:**

1. **`uv sync` не используется.** Он строит все sdist'ы одновременно, а ninja берёт
   все 8 ядер; при этом изоляционная сборка `pandas` запускает **собственную** сборку
   `numpy` параллельно с `pydantic-core` (Rust). Пик — несколько гигабайт, и ядро
   убивает Termux по SIGKILL **без единой строки в логе**. `install.sh` вместо этого
   крутит цикл `uv pip install --no-deps` по одному требованию: максимум одна
   тяжёлая сборка за раз, всё готовое берётся из `~/.cache/uv`.
2. **`numpy` и `pandas` берутся из `pkg`** (`python-pandas`, 8 МБ, готовые бинарники;
   `python-numpy` уже стоит). Иначе пришлось бы компилировать оба. venv создаётся с
   `--system-site-packages`, чтобы видеть их.

Дополнительно `lib.sh` экспортирует `UV_NO_SYNC=1`: без этого любой `uv run`
(а это каждый старт сервиса и каждый вызов alembic) запускает фоновый `uv sync` —
то самое параллельное строение, которое нас и убивало.

Если сборка всё же упала **без сообщения** — это OOM. Просто перезапустите: готовые
wheel'ы остаются в `~/.cache/uv`, прогресс не теряется. Ничего параллельно в это
время не запускать (даже `apt-get update`).

### 4. `ANDROID_API_LEVEL` не задан

Termux не экспортирует `ANDROID_API_LEVEL`, но `maturin` (сборка `watchfiles`,
`pydantic-core`) отказывается строить wheel:

```
maturin failed: Failed to determine Android API level. Please set the ANDROID_API_LEVEL environment variable.
```

`termux/scripts/lib.sh` → `export_android_api_level()` выводит уровень из интерпретатора
(`sysconfig.get_platform()` → `android-24-arm64_v8a`) и экспортирует его; `install.sh`
вызывает её перед любой сборкой.

Значение должно быть **ровно тем, что принимает pip** — `python -m pip debug --verbose`
перечисляет теги `cp314-cp314-android_24_arm64_v8a` … `android_20_arm64_v8a`:
колесо, собранное для `android_31`, установка отвергнет как несовместимое.

### 5. `<complex.h>` на API 24 не содержит длинных комплексных функций

Termux-clang целится в `aarch64-linux-android24`, а bionic прячет `csinl`, `cpowl`,
`cexpl`, `cpow` и т. п. за `__BIONIC_AVAILABILITY_GUARD(26)`. Сборка numpy из
исходников падает так:

```
../numpy/_core/src/npymath/npy_math_complex.c.src:1775:12:
    error: call to undeclared library function 'csinl' ...
    note: include the header <complex.h>
```

При этом meson на этапе проверок отвечает `Has header "complex.h" : YES` — заголовок
на месте, его подавляет `__ANDROID_API__=24`. Флаг `-D__ANDROID_API__=26` не помогает
(clang переопределяет макрос из target-тройки), помогает только смена цели компиляции:

```
CFLAGS="--target=aarch64-linux-android31"
```

`termux/scripts/lib.sh` → `export_android_cflags()` выставляет `CFLAGS`/`CXXFLAGS`
(уровень — 31, как у устройства: `getprop ro.build.version.sdk`); `install.sh` вызывает
её перед любой сборкой. Это *только* флаг компиляции — линковка идёт со стандартной
цели и резолвит символы из `$PREFIX/lib`.

Сейчас `numpy`/`pandas` берутся из `pkg`, так что на этот фикс случай не выпадает,
но он остаётся включённым: любое C-расширение (aiohttp, cryptography, httptools)
компилируется с тем же `CFLAGS`.

Отдельно: в режиме C++ `csinl` не объявлен ни на одном уровне API, потому что
`<complex.h>` перекрывает libc++ (`#include <complex>`). На сборку не влияет — нужный
файл (`npy_math_complex.c`) компилируется как C.

### 6. Группа `dev` ставится отдельным скриптом

`uv export` в `install.sh` идёт с `--no-default-groups --group tests`: у uv
группа `dev` включена **по умолчанию**, и она тянет `ipython`, который тянет `psutil`:

```
Failed to build `psutil==7.2.2` — "platform android is not supported"
```

(без `--no-default-groups` пакет `psutil` появляется в requirements и роняет
установку примерно на 65-м пакете из 76).

Поэтому все команды используют `--no-dev --group tests`, как продовый Dockerfile.

Саму группу ставит **`termux/scripts/install-dev.sh`** (`make install-dev`):
та же поштучная схема, но со списком исключений — `psutil` (невыполним на Android),
плюс `numpy`/`pandas`/`cryptography`/`watchfiles`, которые уже закрыты `pkg`
или намеренно отсутствуют. Остальные 96 требований встают, включая `traitlets`,
`virtualenv` (нужен `pre-commit` для хуков) и `pynacl` — для него скрипт заранее
`pkg install libsodium`, а падение сборки `pynacl` только предупреждает: это
dev-only пакет, ничего его в рантайме не использует. Проверка в конце: `ipython`,
`black`, `pre-commit`, `isort`, `flake8`, импорты `traitlets`/`virtualenv`.

Следствие: **`make lint-backend` на Termux не работает** (pre-commit тянет группу `dev`
через `ipython → psutil` и строит изолированные окружения по хуку) — вместо него
**`make lint`** (`termux/scripts/lint.sh`, корневой Makefile сам диспетчеризует на Android):

| Инструмент | Статус |
|---|---|
| `isort --check-only` (profile=black, py314) | ✅ работает, версия пинована как rev в `.pre-commit-config.yaml` |
| `flake8` + 8 плагинов из `.pre-commit-config.yaml` | ✅ работает, конфиг — корневой `.flake8` |
| `mypy` | ❌ нет ни в `pkg`, ни колёс под Android (sdist — Rust-сборка) → в выводе `skipped`, гонять на ПК/CI |
| `black` | ⚠️ **намеренно не в линте**: его нет в `.pre-commit-config.yaml`, CI его не запускает — он бы заругался на 84 файла, которые CI считает нормальными. В venv стоит, ручной запуск: `Python/.venv/bin/black` |

`lint.sh` принимает `--fix` (isort переписывает файлы), `--only isort|flake8` и
произвольные пути. Перед коммитом на Termux гоняйте `make lint` — это
ровно те проверки Python, которые сделает CI.

### 7. `sass-embedded` не работает на Android

`user-frontend` зависит от `sass-embedded`, у которого бинарь только под glibc, а
`process.platform` на Termux равен `android` — npm не может выбрать пригодный вариант.
`build-front.sh` заменяет пакет на чистый JS `sass` **только внутри `node_modules`**
(`package.json`/`package-lock.json` не трогаются): vite сам падает обратно на `sass`,
когда `sass-embedded` отсутствует. `admin-frontend` и так использует чистый `sass`.

### 8. Android убивает фоновые процессы (signal 9)

`start.sh` держит `termux-wake-lock` (снимается в `stop.sh`). Для автозапуска после
перезагрузки нужен пакет `Termux:Boot` со скриптом, вызывающим
`termux/scripts/start.sh`. Строка `termux-wake-lock` в `start.sh` безобидна, если
пакет `termux-api` не установлен — скрипт подавляет ошибку.

**Симптом:** клиент сообщает «сессия умерла, signal 9», стек лежит,
`sv status` показывает `down` **без** `want up`.

Диагностика с устройства (без root):

```
ro.lmk.kill_heaviest_task = true      # lmkd убивает самую тяжёлую задачу
ro.lmk.use_minfree_levels = true
persist.iaware.mem_emerg_kill = true  # Huawei iAware, экстренная зачистка
init.svc.lmkd = running
```

Механизм: под давлением на память lmkd/iAware выбирает самую тяжёлую задачу
группы — а это **`opencode serve` (~500 МБ RSS, `oom_score` максимальный среди
наших процессов)**, а не наши 375 МБ стека. `dmesg` при этом недоступен
(seccomp, SIGSYS на syscall `klogctl`), лимиты `/dev/memcg/apps/com.termux` —
Permission denied, записей lmkd в logcat для нас нет: ядро не отдаёт свои
kill-записи нерутовому пользователю.

Смягчение:
1. держать Termux на переднем плане (постоянное уведомление) — adj остаётся низким;
2. исключить Termux из оптимизации батареи/iAware в настройх телефона;
3. `setup-services.sh --autostart`, чтобы стек поднимался сам после kill;
4. один тяжёлый job за раз (см. п. 3 и 14).

**После kill `runsvdir` может умереть целиком** (не только сервисы): тогда
`sv status` отвечает `fail: <svc>: runsv not running`, а сами процессы-сироты
(`ppid=1`) ещё живут и держат порты. Восстановление:

```bash
# 1. убить осиротевшие процессы, держащие порты (vite/uvicorn без runsv)
# 2. поднять менеджер сервисов:
$PREFIX/bin/service-daemon start     # == runsvdir $PREFIX/var/service
# 3. штатный подъём:
termux/scripts/start.sh --dev
```

Осиротевший nginx держит свой сокет → новый мастер крутится в цикле
`bind() to 0.0.0.0:8090 failed (98: Address already in use)` в
`$PREFIX/var/log/nginx/error.log`; убить надо именно воркеры с `ppid=1`.

### 9. `/proc/net/tcp` недоступен

`ss`/`netstat` на Android не показывают таблицу соединений. `status.sh` поэтому
проверяет порты пробой через `/dev/tcp`, а не через `ss`.

### 10. abi3-колёса не работают: `cryptography` и `watchfiles`

Termux-бинарник `python3.14` **не экспортирует** C-символы Python API
(`PyBaseObject_Type`, `PyExc_RuntimeError`, …), а экспортирует их только
`$PREFIX/lib/libpython3.14.so`. Колёса, собранные как **abi3**, этих символов
вообще не линкуют: в них нет `NEEDED libpython3.14.so`, поэтому `dlopen` падает:

```
ImportError: dlopen failed: cannot locate symbol "PyBaseObject_Type" referenced by
  .../cryptography/hazmat/bindings/_rust.abi3.so
```

Обычные `cp314`-колёса линкуются с `libpython` и работают — поэтому
`pydantic-core`, `bcrypt`, `uvloop`, `httptools`, `greenlet` встали нормально.

Два пакета из lock-файла попадают в эту категорию, и `install.sh` **не ставит их
намеренно** (в exclusion-списке):

| Пакет | Замена |
|---|---|
| `cryptography` 50.0.2 | `pkg install python-cryptography` — та же версия, работает. venv создаётся с `--system-site-packages`, поэтому системная копия видна, а **сломанная venv-копия удаляется** (`uv pip uninstall`), иначе она перекрывает системную |
| `watchfiles` 1.3.0 | замены нет. Нужен только `uvicorn --reload` → `run-uvicorn.sh` проверяет `import watchfiles` и в dev запускает uvicorn **без** `--reload` (с предупреждением в логе) |

Проверить, что именно сломано, можно так:

```bash
Python/.venv/bin/python -c "import cryptography.hazmat.primitives.asymmetric.ec; print('ok')"
find Python/.venv -name '*.abi3.so'     # вот они, кандидаты
```

### 11. `pgrep -x` не работает в procps-ng 4.0.7

`pgrep -x <name>` на этом устройстве **всегда** возвращает код 1, хотя
`/proc/<pid>/comm` равен паттерну точно (проверено на `runsvdir`, `nginx`,
`redis-server`). Из-за этого `ensure_runit()` решал, что `runsvdir` не запущен,
`service-daemon start` отвечал ошибкой (он видит pidfile), и `set -e` убивал
`start.sh` на первом же шаге — лог обрывался на строке
`Waiting for MariaDB` с `EXIT=1`.

Лечится двумя вещами (обе в `termux/scripts/lib.sh`):

- обёртка `runsvdir_running()` использует обычный `pgrep <name>` (substring по comm);
- `service-daemon start || true` — скрипт возвращает 1, когда считает демон уже
  запущенным, а истина всё равно проверяется циклом ожидания ниже.

### 12. Симлинк `run` ломает `dirname $0`

`setup-services.sh` кладёт в `$PREFIX/var/service/<svc>/` **симлинк** на
`termux/sv/<svc>/run`, а runit запускает сервис именно по этому пути — значит `$0`
равен `$PREFIX/var/service/<svc>/run`, а не файлу в репозитории:

```
$(dirname "$0")/../../scripts/lib.sh
  = $PREFIX/var/service/<svc>/../../scripts/lib.sh
  = $PREFIX/var/scripts/lib.sh        ← не существует
```

Первый признак — сервис мгновенно падает и крутится в цикле (`down: <svc>: 1s, want up`),
лог пустой, а ручной запуск `bash termux/sv/<svc>/run` из репозитория **работает**.

Фикс — резолвить симлинк перед вычислением путей (сделано во всех `termux/sv/*/run`):

```bash
_SELF="$(readlink -f -- "$0")"
. "$(CDPATH='' cd -- "$(dirname -- "$_SELF")/../../scripts" && pwd)/lib.sh"
```

Полезные мелочи:

- Логи сервисов — не `$PREFIX/var/log/<svc>`, а **`$PREFIX/var/log/sv/<svc>/current`**
  (туда пишет упакованный `svlogger`).
- Маркер `down`, который оставляет `setup-services.sh`, **не мешает** `sv up`: runit
  всё равно поднимает сервис (статус становится `normally down, want up`). Маркер
  нужен только для автозапуска после перезапуска `runsvdir` — его снимает
  `setup-services.sh --autostart`.

### 13. `/var/log/app` не существует без root

`Python/apps/shared/logger.py` создавал `RotatingFileHandler` в захардкоженном
`LOG_DIR = "/var/log/app"` (в docker этот каталог делает образ, а compose монтирует
туда `./logs/`). На Termux создать его нельзя — нет root — и все три бэкенда падали
сразу после старта:

```
FileNotFoundError: [Errno 2] No such file or directory: '/var/log/app/backend_user.log'
```

Решение: каталог переехал в настройки — `Settings.LOG_DIR` в `shared/config.py`
(env-переменная `LOG_DIR`, дефолт прежний `/var/log/app`, поведение в docker не
изменилось), `setup_logging()` читает `get_settings().LOG_DIR` и делает `mkdir -p`.
`export_shell_env()` в `lib.sh` выставляет `LOG_DIR=$TERMUX_DIR/logs` — это ровно та же
директория, которую compose монтирует в контейнер, так что логи лежат в привычном месте,
а в репозитории они покрыты паттерном `logs/` из корневого `.gitignore`.

### 14. OOM: стек + тесты не помещались вместе

`free -m` показывает 7.6 ГБ, но **это память устройства целиком**: Android, другие
приложения и агент сидят в тех же самых страницах (`AnonPages` 3 ГБ при ~0.6 ГБ
видимых нам процессов). Наш стек на дефолтах добавлял ~1.5 ГБ поверх — и однажды
OOM-киллер тихо убил `mysqld` и все три uvicorn, пока pytest был зелёным. Симптомы:

- `sv status` показывает `down: <svc>: Ns` **без** `want up` (runit потерял флаг);
- в `logs/backend_user.log` сотни `Can't connect to MySQL server on '127.0.0.1'` —
  калькулятор ретраями наращивал лог до мегабайт;
- `pgrep -a mariadbd` / `pgrep -a python` пусто, при этом `EXIT` скрипта был 0.

Три защиты:

1. **`termux/mysql/termux-memory.cnf`** (ставит `setup-services.sh` в
   `$PREFIX/etc/my.cnf.d/`) — `performance_schema=OFF`, `innodb_buffer_pool_size=64M`,
   `max_connections=50` и мелкие буферы. Добавка `mysqld`: **81 МБ вместо ~400 МБ**,
   весь стек — **~375 МБ**.
2. **`termux/scripts/test.sh`** (его вызывает `make test`) — перед прогоном
   сообщает, если стек поднят, а флаг `--stop-stack` (`make test ARGS=--stop-stack`)
   останавливает его, чтобы освободить память. Тестам нужен SQLite, MySQL не нужен.
3. Один тяжёлый процесс за раз: не гонять `npm ci`, `pytest` и сборку пакетов одновременно.

После убийства сервисы **не поднимутся сами** — `start.sh` (или `stop.sh` + `start.sh`)
восстановит стек.

---

## Структура

```
termux/
├── README.md              # этот гайд
├── AGENTS.md              # память агентов по порту (корневой AGENTS.md даёт лишь указатель)
├── .gitignore             # пере-инклюз .env.termux + /.runtime-mode
├── .env.termux            # переопределения поверх корневого .env (коммитится)
├── .runtime-mode          # dev|prod, пишет start.sh (gitignored)
├── logs/                  # LOG_DIR бэкендов (gitignored паттерном logs/ из корня)
├── nginx/
│   ├── nginx.conf         # prod: статика из */dist + proxy на 127.0.0.1:808x
│   └── nginx-dev.conf     # dev: proxy на vite 5173/3001
│                         # (оба — золотые эталоны для tools/stackgen, check сверяет
│                         #  их байт-в-байт с шаблонами templates/termux-*.conf)
├── scripts/
│   ├── lib.sh             # TERMUX_DIR/REPO_ROOT, export_shell_env, wait_for_port, режимы
│   ├── install.sh         # пакеты + venv + фронтенды + сервисы
│   ├── install-dev.sh     # группа dev + линтеры (поштучно, с исключениями)
│   ├── lint.sh            # isort + flake8 из venv (замена lint-backend)
│   ├── setup-services.sh  # раскладка сервисов в $PREFIX/var/service
│   ├── generate.sh        # рендер nginx через tools/stackgen → $PREFIX/etc/nginx + nginx -t + reload
│   ├── run-uvicorn.sh     # общий запуск uvicorn (127.0.0.1, --reload в dev)
│   ├── db-provision.sh    # CREATE DATABASE/USER/GRANT из .env
│   ├── migrate.sh         # alembic upgrade head
│   ├── build-front.sh    # npm ci + build (+ ремонт sass-embedded)
│   ├── test.sh           # pytest нативно (варнит про запущенный стек)
│   ├── start.sh           # порядочный подъём стека
│   ├── stop.sh            # остановка
│   └── status.sh          # состояние сервисов + проба портов
├── mysql/
│   └── termux-memory.cnf  # бюджет памяти MariaDB → $PREFIX/etc/my.cnf.d/
└── sv/
    ├── svlogger-run       # общий log-runner (симлинк в <svc>/log/run)
    ├── redis/run
    ├── calculator/run
    ├── auth/run
    ├── backadmin/run
    ├── frontend/run       # только dev
    └── adminfront/run     # только dev
```

`nginx` **не** в `termux/sv/` — пакет nginx сам приносит `$PREFIX/var/service/nginx/run`,
который читает `$PREFIX/etc/nginx/nginx.conf`, как раз и перезаписываемый `generate.sh`.

Сам каталог `$PREFIX/var/service/<svc>/` — настоящий, а `run`/`log/run` внутри него —
симлинки в репозиторий. Так `sv enable/disable` пишет маркер `down` туда, а не в рабочее дерево.

---

## Полезные команды

```bash
make status                         # состояние сервисов + открытые порты
sv status calculator                # один сервис вручную
tail -f $PREFIX/var/log/sv/calculator/current
termux/scripts/generate.sh --check  # проверить конфиг nginx
make test                           # pytest без docker
make lint                           # isort + flake8 (эквивалент lint-backend)
make install-dev                    # добрать группу dev + линтеры
make migrate ARGS="current"         # любой вызов alembic
make stack-check                    # сверка шаблонов tools/stackgen с эталонами
sv disable calculator                    # автозапуск выкл, сервис останется работающим
sv enable  calculator
```
