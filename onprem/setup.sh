#!/bin/bash
# Sets up the legacy "on-prem" server: web app + MySQL + Redis on ONE Ubuntu 24.04 machine.
# First install and every later update use the same command:   sudo bash setup.sh
set -euo pipefail   # stop on the first error

REPO_URL=${REPO_URL:-https://github.com/muhammad-31/healthcare-app-migration-aws.git}
SERVER_IP=$(hostname -I | awk '{print $1}')

echo "==> 1/7 Install packages"
apt-get update
apt-get install -y mysql-server redis-server nginx git curl \
    python3-venv python3-dev build-essential pkg-config default-libmysqlclient-dev
systemctl enable --now mysql redis-server nginx

echo "==> 2/7 App user and code"
id rxportal >/dev/null 2>&1 || useradd --system --shell /usr/sbin/nologin rxportal
if [ -d /opt/rxportal/code/.git ]; then
    git -C /opt/rxportal/code pull
else
    git clone "$REPO_URL" /opt/rxportal/code
fi

echo "==> 3/7 Database and config file (only on the first run)"
if [ ! -f /opt/rxportal/code/app/.env ]; then
    DB_PASSWORD=$(openssl rand -hex 16)
    mysql -e "CREATE DATABASE IF NOT EXISTS rxportal CHARACTER SET utf8mb4;
              CREATE USER IF NOT EXISTS 'rxportal'@'localhost' IDENTIFIED BY '$DB_PASSWORD';
              GRANT ALL PRIVILEGES ON rxportal.* TO 'rxportal'@'localhost';"
    cat > /opt/rxportal/code/app/.env <<ENV
SECRET_KEY=$(openssl rand -hex 32)
DEBUG=False
ALLOWED_HOSTS=$SERVER_IP,localhost,127.0.0.1
DATABASE_URL=mysql://rxportal:$DB_PASSWORD@127.0.0.1:3306/rxportal
REDIS_URL=redis://127.0.0.1:6379/0
ENV
    chown root:rxportal /opt/rxportal/code/app/.env
    chmod 640 /opt/rxportal/code/app/.env      # only root and the app user can read the secrets
fi

echo "==> 4/7 Python packages"
[ -d /opt/rxportal/venv ] || python3 -m venv /opt/rxportal/venv
/opt/rxportal/venv/bin/pip install -r /opt/rxportal/code/app/requirements.txt

echo "==> 5/7 Database migrations, static files, demo data"
mkdir -p /opt/rxportal/code/app/media
chown rxportal /opt/rxportal/code/app/media     # the app writes uploads here
cd /opt/rxportal/code/app
/opt/rxportal/venv/bin/python manage.py migrate --noinput
/opt/rxportal/venv/bin/python manage.py collectstatic --noinput
/opt/rxportal/venv/bin/python manage.py seed_demo

echo "==> 6/7 systemd services: web, worker, scheduler"
cat > /etc/systemd/system/rxportal-web.service <<'UNIT'
[Unit]
Description=RxPortal web app (Gunicorn)
After=network.target mysql.service redis-server.service

[Service]
User=rxportal
WorkingDirectory=/opt/rxportal/code/app
ExecStart=/opt/rxportal/venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/rxportal-worker.service <<'UNIT'
[Unit]
Description=RxPortal background worker (Celery)
After=network.target mysql.service redis-server.service

[Service]
User=rxportal
WorkingDirectory=/opt/rxportal/code/app
ExecStart=/opt/rxportal/venv/bin/celery -A config worker --concurrency 2 --loglevel INFO
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/rxportal-beat.service <<'UNIT'
[Unit]
Description=RxPortal scheduler (Celery beat) - run exactly one
After=network.target redis-server.service

[Service]
User=rxportal
WorkingDirectory=/opt/rxportal/code/app
ExecStart=/opt/rxportal/venv/bin/celery -A config beat --loglevel INFO --schedule /tmp/celerybeat-schedule
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable rxportal-web rxportal-worker rxportal-beat
systemctl restart rxportal-web rxportal-worker rxportal-beat

echo "==> 7/7 Nginx in front of the app"
cat > /etc/nginx/sites-available/rxportal <<'NGINX'
server {
    listen 80 default_server;
    client_max_body_size 10M;

    location /static/ { alias /opt/rxportal/code/app/staticfiles/; }
    location /media/  { alias /opt/rxportal/code/app/media/; }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
NGINX
ln -sf /etc/nginx/sites-available/rxportal /etc/nginx/sites-enabled/rxportal
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx

echo "==> Health check"
sleep 3
curl -fsS http://127.0.0.1/healthz && echo
echo "Done. Open http://$SERVER_IP/ in your browser."
