variable "aws_region" {
  description = "Region for the short-lived demo stack."
  type        = string
  default     = "us-east-2"
}

variable "name_prefix" {
  description = "Prefix used to name all demo resources."
  type        = string
  default     = "revailo-takeoff-demo"

  validation {
    condition     = can(regex("^[a-zA-Z0-9-]{3,35}$", var.name_prefix))
    error_message = "name_prefix must contain 3-35 letters, digits, or hyphens."
  }
}
