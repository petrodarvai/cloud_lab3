variable "aws_region" {
  description = "AWS region."
  type        = string
  default     = "eu-central-1"
}

variable "project_name" {
  description = "Prefix used for lab 3 resources."
  type        = string
  default     = "lab3-iot"
}

variable "iot_api_key" {
  description = "API key used by the sensor emulator."
  type        = string
  sensitive   = true
}

variable "db_name" {
  description = "PostgreSQL database name."
  type        = string
  default     = "iot_history"
}

variable "db_username" {
  description = "PostgreSQL administrator username."
  type        = string
  default     = "iot_admin"
}

variable "db_password" {
  description = "PostgreSQL administrator password."
  type        = string
  sensitive   = true
}
