# Arcana AI

Рабочая версия для локальной разработки. До приёма реальных платежей см. PROJECT_STATUS.md. Полный исходный запрос и статусы находятся в TASKS.md.

## Локальная проверка

Linux x86-64, Python 3.12 с venv, Node 24, npm. Выполняйте от непривилегированного пользователя из корня. Не используйте рабочую .env или рабочую БД для тестов.

```bash
bash setup.sh
MODE=test .venv/bin/python worker.py
MODE=test ADMIN_IDS='[1]' .venv/bin/uvicorn api:app --port 8000
```

В другом терминале выполните `curl -fsS http://127.0.0.1:8000/api/health` и `python smoke.py` (нужны системный Python с Playwright и /usr/bin/chromium). Ожидаются ready=true и девять снимков в screenshots. Тестовый режим даёт каждому доступ к одной учётной записи и отключает платежи. Не выставляйте его наружу. Локальные PostgreSQL и Redis используют закрытый каталог .local. При повторном запуске достаточно bash services.sh и запуска uvicorn. После изменения фронтенда выполните (cd web && npm run build).

## Стенд на Ubuntu 24.04

1. На чистом сервере установите python3.12-venv, git, postgresql, redis-server, nginx, certbot и python3-certbot-nginx через apt. Установите Node 24 с npm и PM2 через npm install -g pm2. Закройте внешние порты БД и Redis. Оставьте SSH, 80 и 443. Создайте системного пользователя arcana с домашним каталогом. Включите службы PostgreSQL, Redis и nginx.
2. Выполните от администратора `sudo -u postgres createuser arcana` и `sudo -u postgres createdb -O arcana arcana`. Шаблон использует peer-аутентификацию через Unix-сокет. Настройте pg_dump и проверьте восстановление в отдельной базе до обновления.
3. Поместите исходники в /home/arcana/app с владельцем arcana. От его имени в корне выполните `cp -n .env.example .env && chmod 600 .env`. Заполните параметры ниже. Оставьте MODE=production. Не копируйте .local. Для staging используйте отдельные БД, бота и ключи.
4. Направьте DNS A на сервер. Замените домен в nginx.conf и установите файл в /etc/nginx/sites-enabled/arcana. Выполните `sudo nginx -t && sudo systemctl reload nginx`, затем `sudo certbot --nginx -d ВАШ_ДОМЕН --redirect`. Проверьте продление сертификата. Не включайте рабочие данные по HTTP.
5. От arcana выполните `bash deploy.sh`. Проверьте pm2 status, pm2 logs, /api/health и установите автозагрузку по выводу pm2 startup. Не запускайте второй polling-процесс с тем же токеном. Для остановки используйте pm2 stop ecosystem.config.cjs. Скрипт не проверялся на внешнем VPS.

## Подключения

- В @BotFather через /newbot задайте имя и username. В BOT_NAME запишите username без @. BOT_TOKEN нужен процессу напрямую для проверки подписи initData. APP_URL должен содержать HTTPS-адрес корня сайта. В /mybots выберите бота, настройте Main Mini App и Menu Button на этот адрес. Проверьте /start и открытие профиля. Подпись действительна час.
- Для OpenAI задайте AI_KEY и AI_MODEL, при необходимости FALLBACK_MODEL. Для OpenRouter смените AI_URL на https://openrouter.ai/api/v1, ключ и идентификатор модели. Поддерживается общий формат /chat/completions. Не отправляйте персональные данные до согласования политики обработки. Не используйте ключ одного провайдера на другом домене.
- Для изолированной проверки Stars в тестовой инфраструктуре Telegram задайте STARS как JSON с ключами BASIC, PREMIUM, VIP и целыми суммами XTR. Пустой объект отключает продажу. Указанная цена в рублях служит ориентиром. Счёт разовый на 30 дней. Другой тариф заменяет текущий без зачёта остатка. До реализации возвратов, сверки и поддержки оставьте продажи отключёнными.
- Для Keitaro укажите HTTPS-адрес postback без query в KEITARO_URL. Администратор передаёт POST /api/admin/track с заголовком Authorization из Telegram initData и JSON с subid и параметрами кампании. Используйте полученную ссылку для одного клика. Worker передаёт subid, status (lead или sale) и tid. Настройте дедупликацию на стороне получателя и проверьте журнал на тестовом клике.
- В ADMIN_IDS задайте JSON-массив числовых Telegram ID. В разделе «Управление» доступны счётчики событий, редакторы каталога вопросов и тарифов. Сохраните исходный JSON перед изменением. Для тарифов меняйте limit и rub. Цена Stars задаётся отдельно. Обращения /paysupport сохраняются в events с kind=support, автоматического ответа оператора нет.
- BRAND меняет название в шапке и боте. Оформление находится в web/style.css. После смены параметров перезапустите процессы.

Внешние справочники для сверки перед выпуском — https://core.telegram.org/bots/webapps, https://core.telegram.org/bots/payments-stars, https://platform.openai.com/docs/api-reference/chat и https://openai.com/api/pricing/.
