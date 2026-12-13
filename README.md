# Анализ access-логов Nginx в OpenSearch

Logstash читает [JSON-логи из Elastic Examples](https://github.com/elastic/examples/tree/master/Common%20Data%20Formats/nginx_json_logs), разбирает запрос на метод, URL и версию HTTP, переводит исходное время в `@timestamp` и записывает события в дневные индексы `nginx-access-YYYY.MM.dd` по UTC. Ошибки разбора JSON, времени и строки запроса попадают в `nginx-rejected-*`.

[System_metrics_opensearch](https://github.com/Sonya2411/System_metrics_opensearch) послужил примером для связки Logstash, OpenSearch и OpenSearch Dashboards. В этом проекте Logstash сам читает файл `data/nginx-access.jsonl`. Стек запускается через Docker Compose и доступен локально на портах 9200 и 5601.

## Дашборд

Графики полной выборки можно посмотреть прямо на GitHub. Ниже общий вид дашборда, а в разделе «Проверка и результаты» приведены числа из OpenSearch.

![Общий вид дашборда Nginx](docs/nginx-dashboard.png)

[Крупный план диаграмм HTTP-ответов и объёма данных по URL](docs/nginx-dashboard-charts.png)

## Запуск

Понадобятся Docker с Compose и `curl`. На Linux для OpenSearch требуется `vm.max_map_count` не ниже `262144`.

Из корня проекта скачайте исходную выборку и запустите контейнеры.

```bash
mkdir -p data
curl -fL --retry 3 \
  'https://raw.githubusercontent.com/elastic/examples/79848a10658bd8a272ea24dab36f75cfd92ed0cf/Common%20Data%20Formats/nginx_json_logs/nginx_json_logs' \
  -o data/nginx-access.jsonl
docker compose up -d --build
docker compose logs -f logstash
```

Когда Dashboards запустится и запрос `_count` из раздела проверки вернёт 51 462 документа, импортируйте дашборд из корня проекта.

```bash
curl -fsS -H 'osd-xsrf: true' \
  -F file=@dashboards/nginx-access.ndjson \
  'http://localhost:5601/api/saved_objects/_import?overwrite=true'
```

Откройте [Nginx Access Logs](http://localhost:5601/app/dashboards#/view/nginx-access-overview). Дашборд сохраняет абсолютный диапазон с 17 мая по 5 июня 2015 года, чтобы охватить все события. На нём видны количество запросов и ответов 404, сумма байтов, дневной трафик по классам HTTP, распределение кодов и URL с 404. Кольцевая диаграмма показывает доли классов HTTP-ответов, столбчатая — объём отправленных данных по URL. Для просмотра отдельных запросов откройте Discover, выберите `nginx-access-*` и выставьте тот же диапазон.

## Проверка и результаты

```bash
curl -fsS 'http://localhost:9200/nginx-access-*/_count'
curl -fsS 'http://localhost:9200/nginx-access-*/_search' \
  -H 'Content-Type: application/json' \
  -d '{"size":0,"aggs":{"http_codes":{"terms":{"field":"nginx.response"}},"bytes_sent":{"sum":{"field":"nginx.bytes"}}}}'
```

| Код HTTP | Запросы |
| --- | ---: |
| 404 | 33 876 |
| 304 | 13 330 |
| 200 | 4 028 |
| 206 | 186 |
| 403 | 38 |
| 416 | 4 |
| **Всего** | **51 462** |

- **65,8% запросов получили 404.** Из них 20 790 пришлись на `/downloads/product_1`, ещё 13 086 — на `/downloads/product_2`.
- **Самый загруженный день — 23 мая**, 2 892 запроса по UTC.
- **Отправлено 33 939 678 630 байт** по полю `bytes`. Ответов 5xx в выборке нет.

Сервисы в Compose привязаны к localhost и используют настройки для локального стенда с отключённым плагином безопасности. Каталог `data/` исключён из Git. Дополнительный пайплайн `journal` читает `data/system-no-k3s.log`, если этот файл есть локально.

Logstash хранит позицию чтения файла в томе `logstash-data` и при обычном перезапуске продолжает с сохранённой позиции.

## Демонстрация CI в GitHub Actions

GitHub Actions запускает интеграционный тест при push и при изменениях в pull request. Результат и журнал доступны на вкладке **Actions** в разделе **Nginx log pipeline**. Для ручного запуска выберите **Run workflow**.

На странице успешного запуска в **Summary** видны проверки индексации запроса, перевода времени в UTC и обработки трёх ошибок разбора. CI выполняет их на четырёх тестовых записях из репозитория.

Перед сборкой шаг **Lint Logstash Dockerfile** проверяет `logstash/Dockerfile` с помощью Hadolint. Предупреждение или ошибка останавливают сборку и публикацию релиза. Конфигурацию `compose.yaml` отдельно проверяет команда `docker compose config --quiet` в тестовом скрипте.

Чтобы показать CI в действии, откройте pull request с изменением фильтра Logstash. На вкладке **Checks** откройте задание **Logstash and OpenSearch integration test** и шаг **Build and test log ingestion**. При успехе Python выводит `Verified field types, UTC index and all three rejection paths.`

Для демонстрации сбоя в отдельной ветке временно измените в `tests/fixtures/nginx-access.jsonl` код ответа первой записи с `200` на `500`. Проверка ожидает `200` и класс `2xx`, поэтому в журнале появится ошибка сравнения с фактическим документом. Верните значение `200` следующим коммитом в том же pull request и сравните результаты двух запусков.

На Linux с Python 3, Docker Compose v2+ и настроенным выше `vm.max_map_count` запустите из корня проекта:

```bash
./scripts/test-stack.sh
```

Скрипт собирает образ с конфигурацией Logstash, проверяет оба pipeline и поднимает отдельный экземпляр OpenSearch со случайным локальным портом. Python проверяет документы из четырёх строк в `tests/fixtures`: типы и значения полей, удаление query string из пути, переход даты при переводе в UTC и маршрутизацию ошибок JSON, даты и HTTP-запроса. После проверки скрипт удаляет тестовые контейнеры и тома. После изменения фильтров для обычного локального стенда повторите `docker compose up -d --build`.

## Публикация образа в GitHub Packages

После успешной проверки коммита в `main` создайте тег версии на этом коммите и отправьте тег на GitHub:

```bash
git tag v1.0.0
git push origin v1.0.0
```

В запуске для тега вида `v1.0.0` задание `integration` проверяет образ и сохраняет его. Затем `publish` загружает тот же образ в GHCR с номером версии. Откройте итоговую страницу запуска в **Actions**, чтобы скопировать команду `docker pull` с адресом пакета. Авторизация использует встроенный токен GitHub Actions. Для доступа работодателя к образу без авторизации выберите видимость **Public** в настройках пакета.

## Развёртывание через GitLab и Ansible (дополнительно)

1. В проекте GitLab включите Container Registry и подключите выделенный Linux Runner с executor `shell` и тегом `elk-shell`. На runner нужны Bash, Git, Python 3, Docker с Compose v2+, доступ к Docker и `ansible-playbook` (ansible-core). Настройте на нём тот же минимум `vm.max_map_count`. Такой runner предназначен для доверенных участников проекта: доступ к Docker даёт контроль над его хостом.
2. Подготовьте отдельную VM с Ubuntu Server 24.04, Python 3, SSH и пользователем с беспарольным sudo. Runner должен видеть её по SSH, а VM — иметь доступ к репозиториям Ubuntu, реестрам образов и датасету на GitHub. Playbook установит Docker из пакетов Ubuntu, настроит ядро и развернёт сервисы в `/opt/nginx-monitor`.
3. В GitLab CI/CD Variables создайте три **protected** переменные типа **File** с областью `staging`: `STAGING_INVENTORY` по образцу `ansible/inventory.example` с адресом VM, `STAGING_SSH_KEY` с закрытым ключом пользователя и `STAGING_KNOWN_HOSTS` с проверенным публичным SSH-ключом хоста в формате known_hosts. Для доступа VM к Container Registry задание использует временные учётные данные GitLab.
4. Защитите шаблон тегов `v*` в GitLab. Создайте merge request и дождитесь зелёного `verify`. После слияния создайте тег, например `v0.1.0`. В pipeline защищённого тега GitLab проверит и опубликует собранный образ. В артефакте `release-image` сохранится точная ссылка по SHA-256.
5. Запустите ручное задание `deploy-staging` в pipeline тега. Playbook скачает выборку с проверкой контрольной суммы, запустит релиз, дождётся пайплайна Logstash и индексации выборки, импортирует дашборд. Для просмотра откройте SSH-туннель `ssh -L 15601:127.0.0.1:5601 deploy@АДРЕС_VM`, затем [дашборд через туннель](http://localhost:15601/app/dashboards#/view/nginx-access-overview).
6. Для проверки повторного развёртывания повторите задание того же тега. Для отката запустите `deploy-staging` в pipeline предыдущего успешного релиза, пока доступны его образ и артефакт (артефакт хранится 90 дней). Задание применит Compose и дашборд из соответствующего коммита, сохранив тома с уже загруженными событиями. Для отката версии самого OpenSearch нужна отдельная процедура восстановления данных.
