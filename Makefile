.DEFAULT_GOAL := help

COMPOSE ?= docker compose
SERVICE ?=
TAIL ?= 100
ARGS ?=

.PHONY: help up build stop down restart ps logs config check test migrate shell manage superuser seed-faq seed-demo

help:
	@echo make up          Build and start the stack, then wait for it to be ready
	@echo make build       Build images, optionally with SERVICE=backend or frontend
	@echo make stop        Stop services, optionally with SERVICE=backend
	@echo make down        Remove containers and networks while keeping named volumes
	@echo make restart     Restart services, optionally with SERVICE=backend
	@echo make ps          Show container status, including completed migrations
	@echo make logs        Follow logs, optionally with SERVICE=backend and TAIL=50
	@echo make config      Validate the Compose configuration
	@echo make check       Run Django checks and look for missing migration files
	@echo make test        Run Django tests, optionally with ARGS=apps.tickets
	@echo make migrate     Apply migrations using the running backend
	@echo make shell       Open a shell in the backend container
	@echo make manage      Run a Django management command, e.g. ARGS=showmigrations
	@echo make superuser   Create a Django superuser
	@echo make seed-faq    Seed the public FAQ
	@echo make seed-demo   Seed demo data in Django debug mode

up:
	$(COMPOSE) up --build -d --wait

build:
	$(COMPOSE) build $(SERVICE)

stop:
	$(COMPOSE) stop $(SERVICE)

down:
	$(COMPOSE) down

restart:
	$(COMPOSE) restart $(SERVICE)

ps:
	$(COMPOSE) ps --all

logs:
	$(COMPOSE) logs --follow --tail=$(TAIL) $(SERVICE)

config:
	$(COMPOSE) config --quiet

check:
	$(COMPOSE) exec -T backend python manage.py check
	$(COMPOSE) exec -T backend python manage.py makemigrations --check --dry-run

test:
	$(COMPOSE) exec -T backend python manage.py test $(ARGS)

migrate:
	$(COMPOSE) exec -T backend python manage.py migrate --noinput

shell:
	$(COMPOSE) exec backend sh

manage:
	$(COMPOSE) exec backend python manage.py $(ARGS)

superuser:
	$(COMPOSE) exec backend python manage.py createsuperuser

seed-faq:
	$(COMPOSE) exec -T backend python manage.py seed_faq

seed-demo:
	$(COMPOSE) exec backend python manage.py seed_demo_data
