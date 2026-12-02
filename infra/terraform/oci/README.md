# infra/terraform/oci — module optionnel

VM Oracle Cloud « Always Free » (forme `VM.Standard.E2.1.Micro`) avec
règles de sécurité ouvrant uniquement les ports 22 (SSH), 80 (HTTP) et
443 (HTTPS), pour héberger la pile Groundtruth hors machine locale.

**Ce module n'est jamais appliqué automatiquement.** La CI ne lance que
`terraform fmt -check` et `terraform validate` (voir
`.github/workflows/ci.yml`). Un `terraform apply` ne doit être lancé que
manuellement, après accord explicite, par une personne disposant de
vraies clés API OCI (jamais commitées).

## Utiliser ce module (manuellement, hors CI)

```bash
cd infra/terraform/oci
cp terraform.tfvars.example terraform.tfvars   # puis renseigner de vraies valeurs
terraform init
terraform plan                                  # à relire avant toute décision
# terraform apply                                # uniquement après accord explicite
```
