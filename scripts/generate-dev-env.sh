#!/bin/bash
if [ ! -f .env ]; then
  cp .env.example .env
  SECRET=$(openssl rand -hex 32)
  sed -i "s/change_me_in_production/$SECRET/" .env
  echo ".env created with generated INTERNAL_CALLBACK_SECRET"
else
  echo ".env already exists — skipping"
fi
