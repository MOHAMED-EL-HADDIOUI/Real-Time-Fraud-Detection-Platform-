variable "aws_region" {
  type    = string
  default = "eu-west-1"
}

variable "project_name" {
  type    = string
  default = "fraud-detection"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "kinesis_shard_count" {
  type    = number
  default = 1
}

variable "sagemaker_execution_role_arn" {
  type        = string
  default     = null
  description = "Optional existing IAM role ARN; if omitted, a least-privilege role is created."
  nullable    = true
}

variable "inference_image" {
  type        = string
  description = "ECR image URI for the inference container."
}

variable "model_data_url" {
  type        = string
  description = "S3 URI of the model artifact."
}

variable "model_version" {
  type    = string
  default = "baseline-v1"
}

variable "sagemaker_initial_instance_count" {
  type    = number
  default = 1
}

variable "sagemaker_instance_type" {
  type    = string
  default = "ml.m5.large"
}

variable "latency_alarm_ms" {
  type    = number
  default = 200
}
