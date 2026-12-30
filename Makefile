.PHONY: setup demo reset-demo test stop

# First time: build, prepare the data and start
setup:
	@test -f .env || cp .env.example .env
	docker compose build app
	docker compose run --rm app python -m app.setup
	@$(MAKE) --no-print-directory demo

# Start the app. It also picks up changes in .env
demo:
	docker compose up -d --wait app
	@echo "Open http://localhost:$$(docker compose port app 8000 | cut -d: -f2)"

# Put the demo back to its starting point
reset-demo:
	docker compose run --rm app python -m app.setup --reset

# Run all tests
test:
	docker compose build test
	docker compose run --rm test

# Stop everything and keep the data
stop:
	docker compose down
