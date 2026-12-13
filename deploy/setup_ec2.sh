#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/var/www/dinesphere"

echo "=== 1. Adding 1GB Swap (Prevents Out-of-Memory on 1GB Free-Tier Instances) ==="
if [ ! -f /swapfile ]; then
    sudo fallocate -l 1G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

echo "=== 2. Installing Free Open-Source Server Packages ==="
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-pip nginx ufw fail2ban sqlite3

echo "=== 3. Setting Up Application Directory ==="
sudo mkdir -p "$APP_DIR"
sudo cp -r ./* "$APP_DIR/"
if [ -f .env ]; then
    sudo cp .env "$APP_DIR/.env"
    sudo chmod 600 "$APP_DIR/.env"
else
    echo "A configured .env file must be present before deployment."
    exit 1
fi
sudo chown -R ubuntu:www-data "$APP_DIR"
sudo chmod -R 750 "$APP_DIR"

echo "=== 4. Creating Python Virtual Environment ==="
cd "$APP_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "=== 5. Validating Environment Configuration ==="
grep -q '^SECRET_KEY=' "$APP_DIR/.env"
grep -q '^ADMIN_USERNAME=' "$APP_DIR/.env"
grep -q '^ADMIN_PASSWORD_HASH=' "$APP_DIR/.env"
if grep -Eq 'replace-this|replace-with|replace_with' "$APP_DIR/.env"; then
    echo "The .env file contains placeholder credentials or secrets."
    exit 1
fi

echo "=== 6. Configuring Gunicorn & Nginx ==="
sudo cp "$APP_DIR/deploy/restaurant.service" /etc/systemd/system/restaurant.service
sudo systemctl daemon-reload
sudo systemctl enable restaurant
sudo systemctl restart restaurant

sudo cp "$APP_DIR/deploy/nginx_restaurant.conf" /etc/nginx/sites-available/restaurant
sudo ln -sf /etc/nginx/sites-available/restaurant /etc/nginx/sites-enabled/restaurant
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo "=== 7. Configuring UFW Firewall & Fail2Ban ==="
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw --force enable
sudo systemctl enable fail2ban
sudo systemctl start fail2ban

echo "=== 100% Free-Tier Deployment Complete! ==="
