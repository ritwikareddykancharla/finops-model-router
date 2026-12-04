variable "aws_region" {
  description = "Primary AWS region for ECS Fargate and Amazon Bedrock"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "project_name" {
  description = "Resource naming prefix"
  type        = string
  default     = "finops-model-router"
}

variable "vpc_id" {
  description = "VPC ID where ECS Fargate tasks are deployed"
  type        = string
}

variable "private_subnet_ids" {
  description = "Private subnet IDs for ECS Fargate tasks (no public IP exposure)"
  type        = list(string)
}

variable "container_image" {
  description = "Immutable ECR image URI with digest for the FinOps Router backend"
  type        = string
}

variable "desired_count" {
  description = "Number of ECS Fargate tasks"
  type        = number
  default     = 2
}

variable "allowed_bedrock_model_ids" {
  description = "Least-privilege allowlist of Amazon Bedrock foundation model IDs"
  type        = list(string)
  default = [
    "anthropic.claude-3-7-sonnet-20250219-v1:0",
    "anthropic.claude-3-5-haiku-20241022-v1:0"
  ]
}

variable "p95_latency_alarm_threshold_ms" {
  description = "CloudWatch p95 latency SLA alarm threshold in milliseconds"
  type        = number
  default     = 3500
}

variable "throttle_429_alarm_threshold" {
  description = "Threshold of 429 rate-limit bursts per 5-minute window before alerting"
  type        = number
  default     = 10
}
