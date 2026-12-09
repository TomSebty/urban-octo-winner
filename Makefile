.PHONY: install-backend

install-backend:
	cd backend && uv sync --extra dev
