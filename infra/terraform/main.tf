terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
      Component   = "finops-llm-router"
    }
  }
}

data "aws_caller_identity" "current" {}

# ------------------------------------------------------------------------------
# CloudWatch Logs
# ------------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "router" {
  name              = "/ecs/${var.project_name}-${var.environment}"
  retention_in_days = 30
}

# ------------------------------------------------------------------------------
# Least-Privilege IAM Roles (ECS Execution + Scoped Bedrock Task Role)
# ------------------------------------------------------------------------------
data "aws_iam_policy_document" "ecs_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "ecs_execution" {
  name               = "${var.project_name}-${var.environment}-exec-role"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume_role.json
}

resource "aws_iam_role_policy_attachment" "ecs_execution_managed" {
  role       = aws_iam_role.ecs_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role" "ecs_task" {
  name               = "${var.project_name}-${var.environment}-task-role"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume_role.json
}

data "aws_iam_policy_document" "bedrock_least_privilege" {
  statement {
    sid    = "AllowScopedBedrockModelInvocation"
    effect = "Allow"
    actions = [
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream"
    ]
    resources = [
      for model_id in var.allowed_bedrock_model_ids :
      "arn:aws:bedrock:${var.aws_region}::foundation-model/${model_id}"
    ]
  }

  statement {
    sid       = "AllowRouterCustomMetrics"
    effect    = "Allow"
    actions   = ["cloudwatch:PutMetricData"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "cloudwatch:namespace"
      values   = ["FinOpsModelRouter/${var.environment}"]
    }
  }
}

resource "aws_iam_role_policy" "bedrock_least_privilege" {
  name   = "${var.project_name}-${var.environment}-bedrock-policy"
  role   = aws_iam_role.ecs_task.id
  policy = data.aws_iam_policy_document.bedrock_least_privilege.json
}

# ------------------------------------------------------------------------------
# Network Security Group (Private ECS Task Ingress + HTTPS Egress Only)
# ------------------------------------------------------------------------------
resource "aws_security_group" "ecs_tasks" {
  name        = "${var.project_name}-${var.environment}-ecs-sg"
  description = "Security group for FinOps Model Router ECS Fargate tasks"
  vpc_id      = var.vpc_id

  egress {
    description = "HTTPS egress to AWS Bedrock, Vertex AI, OpenAI, and OTLP collectors"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ------------------------------------------------------------------------------
# ECS Fargate Cluster, Task Definition & Service
# ------------------------------------------------------------------------------
resource "aws_ecs_cluster" "router" {
  name = "${var.project_name}-${var.environment}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "router" {
  family                   = "${var.project_name}-${var.environment}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([
    {
      name                   = "finops-router-api"
      image                  = var.container_image
      essential              = true
      readonlyRootFilesystem = false
      portMappings = [
        {
          containerPort = 8000
          hostPort      = 8000
          protocol      = "tcp"
        }
      ]
      environment = [
        { name = "ENVIRONMENT", value = var.environment },
        { name = "AWS_REGION", value = var.aws_region },
        { name = "SIMULATION_MODE", value = "false" }
      ]
      healthCheck = {
        command     = ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')\""]
        interval    = 30
        timeout     = 5
        retries     = 3
        startPeriod = 15
      }
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.router.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "api"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "router" {
  name            = "${var.project_name}-${var.environment}-svc"
  cluster         = aws_ecs_cluster.router.id
  task_definition = aws_ecs_task_definition.router.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  deployment_minimum_healthy_percent = 50
  deployment_maximum_percent         = 200

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.ecs_tasks.id]
    assign_public_ip = false
  }
}

# ------------------------------------------------------------------------------
# CloudWatch Alarms (429 Burst Rate, p95 Latency SLA, ECS CPU Utilization)
# ------------------------------------------------------------------------------
resource "aws_cloudwatch_metric_alarm" "provider_429_burst" {
  alarm_name          = "${var.project_name}-${var.environment}-429-burst"
  alarm_description   = "Triggers when multi-provider 429 rate-limit bursts exceed threshold"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  evaluation_periods  = 1
  metric_name         = "ProviderRateLimit429Count"
  namespace           = "FinOpsModelRouter/${var.environment}"
  period              = 300
  statistic           = "Sum"
  threshold           = var.throttle_429_alarm_threshold
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_metric_alarm" "p95_workflow_latency" {
  alarm_name          = "${var.project_name}-${var.environment}-p95-latency"
  alarm_description   = "Triggers when workflow p95 latency breaches enterprise SLA"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "WorkflowLatencyMs"
  namespace           = "FinOpsModelRouter/${var.environment}"
  period              = 300
  extended_statistic  = "p95"
  threshold           = var.p95_latency_alarm_threshold_ms
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_metric_alarm" "ecs_high_cpu" {
  alarm_name          = "${var.project_name}-${var.environment}-ecs-cpu-high"
  alarm_description   = "Triggers when ECS Fargate router CPU exceeds 80%"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/ECS"
  period              = 300
  statistic           = "Average"
  threshold           = 80

  dimensions = {
    ClusterName = aws_ecs_cluster.router.name
    ServiceName = aws_ecs_service.router.name
  }
}
