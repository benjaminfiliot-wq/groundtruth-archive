# Module Terraform OPTIONNEL : une VM Oracle Cloud « Always Free » pour
# héberger la pile Groundtruth hors machine locale. Voir docs/ARCHITECTURE.md
# §8 : « jamais appliqué sans accord ». Ce module n'est JAMAIS exécuté par la
# CI au-delà de `terraform fmt -check` et `terraform validate` (pas d'`apply`,
# pas d'identifiants réels dans le dépôt — voir ../../.env.example et
# terraform.tfvars.example).

data "oci_identity_availability_domain" "ad" {
  compartment_id = var.tenancy_ocid
  ad_number      = var.availability_domain_number
}

# Image Ubuntu la plus récente compatible avec la forme Always Free choisie.
data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = "22.04"
  shape                    = var.instance_shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_vcn" "groundtruth" {
  compartment_id = var.compartment_ocid
  display_name   = "groundtruth-vcn"
  cidr_blocks    = ["10.0.0.0/16"]
  dns_label      = "groundtruth"
}

resource "oci_core_internet_gateway" "groundtruth" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.groundtruth.id
  display_name   = "groundtruth-igw"
  enabled        = true
}

resource "oci_core_route_table" "groundtruth" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.groundtruth.id
  display_name   = "groundtruth-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.groundtruth.id
  }
}

# Règles de sécurité : SSH (22), HTTP (80), HTTPS (443) en entrée, tout en sortie.
resource "oci_core_security_list" "groundtruth" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.groundtruth.id
  display_name   = "groundtruth-seclist"

  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
  }

  ingress_security_rules {
    source   = var.ssh_allowed_cidr
    protocol = "6" # TCP
    tcp_options {
      min = 22
      max = 22
    }
  }

  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6"
    tcp_options {
      min = 80
      max = 80
    }
  }

  ingress_security_rules {
    source   = "0.0.0.0/0"
    protocol = "6"
    tcp_options {
      min = 443
      max = 443
    }
  }
}

resource "oci_core_subnet" "groundtruth" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.groundtruth.id
  display_name               = "groundtruth-subnet"
  cidr_block                 = "10.0.1.0/24"
  dns_label                  = "gtsubnet"
  route_table_id             = oci_core_route_table.groundtruth.id
  security_list_ids          = [oci_core_security_list.groundtruth.id]
  prohibit_public_ip_on_vnic = false
}

resource "oci_core_instance" "groundtruth" {
  compartment_id      = var.compartment_ocid
  availability_domain = data.oci_identity_availability_domain.ad.name
  display_name        = var.instance_display_name
  shape               = var.instance_shape

  shape_config {
    ocpus         = var.instance_ocpus
    memory_in_gbs = var.instance_memory_in_gbs
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.groundtruth.id
    assign_public_ip = true
  }

  source_details {
    source_type = "image"
    source_id   = data.oci_core_images.ubuntu.images[0].id
  }

  metadata = {
    ssh_authorized_keys = var.ssh_public_key
  }
}
