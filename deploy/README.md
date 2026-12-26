# Deployment

Docker Compose deployment configuration is kept in this directory.

## Start the stack

```sh
docker compose -f deploy/docker-compose.yml up --build
```

The web app is available on port 8080 and the API on port 8000. The `migrate`
service applies `deploy/migrations/001_initial.sql` once for each successful
run of the stack. Stop and start Compose to preserve database data in the
`postgres-data` volume.
