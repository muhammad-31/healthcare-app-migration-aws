# Healthcare e-prescription app: on-prem to AWS migration

Sanitized reproduction of a one-server Python web app (app + MySQL on one box), migrated in stages: on-prem VM -> AWS (rehost with MGN + DMS, infra as code with Terraform) -> EKS with GitOps. Synthetic patient data only (no real PHI).
