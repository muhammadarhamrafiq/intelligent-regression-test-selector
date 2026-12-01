.PHONY: dc-local

dc-local:
	docker-compose --env-file .env --env-file .env.local $(filter-out $@,$(MAKECMDGOALS))

%:
	@: