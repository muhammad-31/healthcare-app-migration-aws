# Healthcare e-prescription app: on-prem to AWS migration

Sanitized reproduction of a small healthcare web app (e-prescriptions, refill reminders, pharmacy home delivery) that runs as a monolith with its database on one on-prem server. The project migrates it in stages: **on-prem VM -> AWS (rehost with MGN + DMS, infra as code with Terraform) -> EKS with GitOps**. All data is fake (generated with Faker).

## Stage 1: the legacy on-prem server

One Ubuntu 24.04 machine runs everything:

| Component | What it does | Listens on |
|---|---|---|
| Nginx | Front door, serves CSS and uploaded files | 0.0.0.0:80 |
| Gunicorn (`rxportal-web`) | Runs the Django web app | 127.0.0.1:8000 |
| Celery worker (`rxportal-worker`) | Background jobs (sends orders to pharmacies) | - |
| Celery beat (`rxportal-beat`) | Scheduler (refill reminders every 5 min), must run once | - |
| MySQL 8 | Database `rxportal` | 127.0.0.1:3306 |
| Redis | Job queue and cache | 127.0.0.1:6379 |

Important paths on the server:

| Path | Content |
|---|---|
| `/opt/rxportal/code` | Git checkout of this repo |
| `/opt/rxportal/code/app/.env` | Config and secrets (mode 640, root:rxportal), not in Git |
| `/opt/rxportal/code/app/media` | Uploaded prescription scans (state) |
| `/opt/rxportal/venv` | Python virtualenv |
| `/etc/systemd/system/rxportal-*.service` | The three app services |

### Operate

~~~bash
systemctl status rxportal-web rxportal-worker rxportal-beat   # are the services running?
journalctl -u rxportal-worker -f                              # follow the worker logs
curl http://127.0.0.1/healthz                                 # 200 = database and Redis reachable
~~~

## Migration discovery notes

What has to move, and the plan for each:

| Item | On-prem today | Target on AWS |
|---|---|---|
| Server | One VM, everything on it | Rehost with AWS MGN, then split |
| Database | Local MySQL 8, binlog ROW (DMS-ready) | Amazon RDS for MySQL via DMS full load + CDC |
| Uploads | Local folder `app/media` | Amazon S3 |
| Secrets | `.env` file on the server | AWS Secrets Manager |
| Scheduler | One `celery beat` process | Exactly one replica (or a CronJob on EKS) |
| Health check | `/healthz` | ALB target group / Kubernetes readiness probe |

Known risks of the current setup: single point of failure, no backups yet, no TLS, manual deployments.
