output "ecs_cluster_arn" {
  description = "ARN of the ECS Fargate cluster running the FinOps Model Router"
  value       = aws_ecs_cluster.router.arn
}

output "ecs_service_name" {
  description = "Name of the ECS Fargate service"
  value       = aws_ecs_service.router.name
}

output "bedrock_task_role_arn" {
  description = "Least-privilege IAM role ARN granted scoped Amazon Bedrock InvokeModel access"
  value       = aws_iam_role.ecs_task.arn
}

output "cloudwatch_log_group" {
  description = "CloudWatch log group capturing structured router telemetry"
  value       = aws_cloudwatch_log_group.router.name
}
