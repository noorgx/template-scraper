resource "aws_db_instance" "main" {
  identifier                   = "ts-${var.env}"
  engine                       = "postgres"
  engine_version               = "17"
  instance_class               = "db.t4g.small"
  allocated_storage            = 20
  max_allocated_storage        = 100
  db_name                      = "ts"
  username                     = "ts"
  manage_master_user_password  = true
  db_subnet_group_name         = module.vpc.database_subnet_group_name
  vpc_security_group_ids       = [aws_security_group.db.id]
  multi_az                     = var.env == "prod"
  storage_encrypted            = true
  backup_retention_period      = 7
  deletion_protection          = var.env == "prod"
  skip_final_snapshot          = var.env != "prod"
  performance_insights_enabled = true
}

# Extracted records, one JSONL object per run; older runs move to cheaper storage.
resource "aws_s3_bucket" "records" {
  bucket_prefix = "ts-records-${var.env}-"
}

resource "aws_s3_bucket_public_access_block" "records" {
  bucket                  = aws_s3_bucket.records.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "records" {
  bucket = aws_s3_bucket.records.id
  rule {
    id     = "age-out"
    status = "Enabled"
    filter {}
    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }
    expiration { days = 365 }
  }
}

# DATABASE_URL and ANTHROPIC_API_KEY are set outside Terraform (aws secretsmanager put-secret-value).
resource "aws_secretsmanager_secret" "app" {
  name = "ts/${var.env}/app"
}
