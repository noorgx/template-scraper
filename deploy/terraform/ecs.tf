resource "aws_ecs_cluster" "main" {
  name = "ts-${var.env}"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ts/${var.env}"
  retention_in_days = 30
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name               = "ts-exec-${var.env}"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Least privilege: only this app's secrets.
resource "aws_iam_role_policy" "secrets" {
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.app.arn]
    }]
  })
}

locals {
  env = [
    { name = "TS_LLM", value = "claude" },
    { name = "TS_MODEL", value = "claude-opus-5-5" },
    { name = "RECORDS_BUCKET", value = aws_s3_bucket.records.bucket },
  ]
  secrets = [for n in ["DATABASE_URL", "ANTHROPIC_API_KEY"] : { name = n, valueFrom = "${aws_secretsmanager_secret.app.arn}:${n}::" }]
  log = {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.app.name
      awslogs-region        = var.region
      awslogs-stream-prefix = "ts"
    }
  }
}

resource "aws_iam_role" "task" {
  name               = "ts-task-${var.env}"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

# Runs write their records to the bucket; nothing else.
resource "aws_iam_role_policy" "records" {
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = ["s3:PutObject"], Resource = ["${aws_s3_bucket.records.arn}/*"] }]
  })
}

resource "aws_ecs_task_definition" "api" {
  family                   = "ts-api-${var.env}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 2048
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([
    { name = "api", image = var.image, portMappings = [{ containerPort = 8000 }], environment = local.env, secrets = local.secrets, logConfiguration = local.log },
    { name = "web", image = var.image_web, portMappings = [{ containerPort = 80 }], environment = [{ name = "API_UPSTREAM", value = "http://127.0.0.1:8000" }], logConfiguration = local.log },
  ])
}

resource "aws_ecs_task_definition" "worker" {
  family                   = "ts-worker-${var.env}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([{
    name        = "worker", image = var.image, command = ["python", "-m", "template_scraper.worker"],
    environment = local.env, secrets = local.secrets, logConfiguration = local.log, stopTimeout = 30
  }])
}

# Nightly crawl of every site with its active template (Rust runner inside the same image).
resource "aws_ecs_task_definition" "crawl" {
  family                   = "ts-crawl-${var.env}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 2048
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([{
    name        = "crawl", image = var.image, command = ["python", "-m", "template_scraper.crawl_all"],
    environment = local.env, secrets = local.secrets, logConfiguration = local.log
  }])
}

resource "aws_ecs_service" "api" {
  name            = "api"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = 2
  launch_type     = "FARGATE"
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 80
  }
}

resource "aws_ecs_service" "worker" {
  name            = "worker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = 1
  launch_type     = "FARGATE"
  network_configuration {
    subnets         = module.vpc.private_subnets
    security_groups = [aws_security_group.app.id]
  }
}

resource "aws_iam_role" "scheduler" {
  name = "ts-scheduler-${var.env}"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "scheduler.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecs:RunTask"], Resource = [aws_ecs_task_definition.crawl.arn] },
      { Effect = "Allow", Action = ["iam:PassRole"], Resource = [aws_iam_role.execution.arn, aws_iam_role.task.arn] },
    ]
  })
}

resource "aws_scheduler_schedule" "crawl" {
  name                = "ts-crawl-${var.env}"
  schedule_expression = var.crawl_schedule
  flexible_time_window { mode = "OFF" }
  target {
    arn      = aws_ecs_cluster.main.arn
    role_arn = aws_iam_role.scheduler.arn
    ecs_parameters {
      task_definition_arn = aws_ecs_task_definition.crawl.arn
      launch_type         = "FARGATE"
      network_configuration {
        subnets         = module.vpc.private_subnets
        security_groups = [aws_security_group.app.id]
      }
    }
    retry_policy { maximum_retry_attempts = 2 }
  }
}

resource "aws_cloudwatch_log_metric_filter" "drift" {
  name           = "ts-drift-${var.env}"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "\"repair failed\""
  metric_transformation {
    name      = "RepairFailures"
    namespace = "TemplateScraper"
    value     = "1"
  }
}

resource "aws_cloudwatch_metric_alarm" "repair_failed" {
  alarm_name          = "ts-repair-failed-${var.env}"
  namespace           = "TemplateScraper"
  metric_name         = "RepairFailures"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}
