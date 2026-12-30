.PHONY: setup demo reset-demo test stop

# First time: build everything and start it
setup:
	@test -f .env || cp .env.example .env
	docker compose build app
	@$(MAKE) --no-print-directory demo

# Start everything. It also picks up changes in .env
demo:
	docker compose up -d --wait
	@echo "The app:  http://localhost:$$(docker compose port app 8000 | cut -d: -f2)"
	@docker compose port langfuse 3000 2>/dev/null | cut -d: -f2 | sed 's|^|Langfuse: http://localhost:|'

# Delete all runs and start fresh
reset-demo:
	docker compose run --rm app python -m app.setup --reset

# Run all tests
test:
	docker compose build test
	docker compose run --rm test

# Stop everything and keep the data
stop:
	docker compose down
