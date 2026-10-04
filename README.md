# Mini-Wishlist — прототип для лабораторной работы № 2

Минимальный рабочий прототип по ТЗ: FastAPI, PostgreSQL, SQLAlchemy, Alembic, серверный веб-интерфейс. Реализованы товары, категории, цена, количество, ссылка, приоритет, статус «Куплено», редактирование и удаление.

## Роли трёх виртуальных машин

- `test` — сюда по пункту 4 клонируется удалённый Git-репозиторий и здесь первым запускается прототип.
- `stage` — стенд для проверки версии, которая уже прошла тестирование.
- `prod` — стенд для итоговой стабильной версии.

Отдельный Git-сервер среди этих трёх ВМ не требуется. Удалённым репозиторием может быть GitHub, GitLab или другой внешний Git-сервис. Все три ВМ являются клиентами этого репозитория; в текущей лабораторной клонирование явно требуется только на `test`.

## 1. Подготовить репозиторий на основном компьютере

Создайте пустой удалённый репозиторий и выполните из каталога проекта:

```bash
git init
git add .
git commit -m "Initial Mini-Wishlist prototype"
git branch -M main
git remote add origin <URL_ВАШЕГО_РЕПОЗИТОРИЯ>
git push -u origin main
```

## 2. Установить средства на ВМ (Ubuntu)

Ниже приведён вариант для Ubuntu 22.04/24.04/26.04. На каждой ВМ (`test`, `stage`, `prod`) выполните:

```bash
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

После добавления в группу выйдите из SSH-сеанса и подключитесь заново. Проверка:

```bash
git --version
docker --version
docker compose version
```

Эта установка следует официальному репозиторию Docker. Контейнер приложения содержит Python, FastAPI, SQLAlchemy и Alembic; контейнер базы данных содержит PostgreSQL. Поэтому одинаковая среда воспроизводится на всех трёх стендах.

## 3. Пункт 4 — получить проект на test

Только на ВМ `test`:

```bash
git clone <URL_ВАШЕГО_РЕПОЗИТОРИЯ> mini-wishlist
cd mini-wishlist
git remote -v
git log -1 --oneline
```

Для отчёта сделайте скриншот вывода этих команд и `ls -la`.

## 4. Пункт 5 — запустить прототип на test

На ВМ `test`, из каталога `mini-wishlist`:

```bash
cp .env.example .env
nano .env
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

В `.env` замените `wishlist_change_me` на свой пароль в обеих строках; значения должны совпадать.

Ожидаемый ответ проверки:

```json
{"status":"ok","database":"connected"}
```

Узнайте IP тестовой ВМ:

```bash
hostname -I
```

Откройте на основном компьютере `http://IP_TEST:8000`. Если включён UFW:

```bash
sudo ufw allow 8000/tcp
```

Для буквального показа пункта 5 на всех трёх стендах достаточно на `stage` и `prod` повторить клонирование и запуск из разделов 3–4. У каждого стенда будет собственный адрес `http://IP_ВМ:8000` и собственная база. Для минимального выполнения лабораторной прототип обязательно запускается на `test`, а `stage` и `prod` демонстрируются как подготовленные отдельные среды.

## Полезные команды

```bash
docker compose logs --tail=100 app
docker compose restart app
docker compose down
docker compose up -d --build
git pull
```

Обновление после нового коммита:

```bash
cd ~/mini-wishlist
git pull
docker compose up -d --build
```

Миграции Alembic автоматически выполняются при старте контейнера приложения. Данные PostgreSQL сохраняются в именованном Docker volume и не исчезают после обычного `docker compose down`.

## Что показать в отчёте

1. Три запущенные ВМ с именами `test`, `stage`, `prod`.
2. IP-адреса и взаимный `ping`.
3. На `test`: `git remote -v`, последний коммит и файлы проекта.
4. На каждой ВМ: версии Git и Docker/Compose.
5. На `test`: успешные `docker compose ps` и `curl /health`.
6. Открытый веб-интерфейс и операции: добавить товар, изменить его, отметить купленным, удалить.
7. Перезапуск `docker compose restart app` и сохранность ранее добавленных данных.

