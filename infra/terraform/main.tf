terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "aws_s3_bucket" "fraud_lake" {
  bucket = "${var.project_name}-${var.environment}-lake"
}

resource "aws_s3_bucket_versioning" "fraud_lake" {
  bucket = aws_s3_bucket.fraud_lake.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "fraud_lake" {
  bucket = aws_s3_bucket.fraud_lake.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

resource "aws_kinesis_stream" "transactions" {
  name             = "${var.project_name}-${var.environment}-transactions"
  shard_count      = var.kinesis_shard_count
  retention_period = 24
  encryption_type  = "KMS"
  kms_key_id       = aws_kms_key.fraud.arn
  stream_mode_details { stream_mode = "PROVISIONED" }
}

resource "aws_dynamodb_table" "online_features" {
  name         = "${var.project_name}-${var.environment}-online-features"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "entity_id"
  attribute { name = "entity_id" type = "S" }
  point_in_time_recovery { enabled = true }
  server_side_encryption {
    enabled     = true
    kms_key_arn = aws_kms_key.fraud.arn
  }
}

resource "aws_iam_role" "sagemaker" {
  name = "${var.project_name}-${var.environment}-sagemaker"
  assume_role_policy = jsonencode({
    Version = "2012-10-17",
    Statement = [{
      Effect = "Allow",
      Principal = { Service = "sagemaker.amazonaws.com" },
      Action = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "sagemaker_artifacts" {
  role = aws_iam_role.sagemaker.id
  policy = jsonencode({
    Version = "2012-10-17",
    Statement = [{
      Effect = "Allow",
      Action = ["s3:GetObject", "s3:ListBucket"],
      Resource = [aws_s3_bucket.fraud_lake.arn, "${aws_s3_bucket.fraud_lake.arn}/*"]
    }]
  })
}

resource "aws_sagemaker_model" "fraud_model" {
  name               = "${var.project_name}-${var.environment}-model"
  execution_role_arn = coalesce(var.sagemaker_execution_role_arn, aws_iam_role.sagemaker.arn)
  primary_container {
    image          = var.inference_image
    model_data_url = var.model_data_url
    environment = {
      MODEL_VERSION = var.model_version
    }
  }
}

resource "aws_sagemaker_endpoint_configuration" "fraud" {
  name = "${var.project_name}-${var.environment}-endpoint-config"
  production_variants {
    variant_name           = "AllTraffic"
    model_name             = aws_sagemaker_model.fraud_model.name
    initial_instance_count = var.sagemaker_initial_instance_count
    instance_type           = var.sagemaker_instance_type
    initial_variant_weight  = 1
  }
}

resource "aws_sagemaker_endpoint" "fraud" {
  name                 = "${var.project_name}-${var.environment}"
  endpoint_config_name = aws_sagemaker_endpoint_configuration.fraud.name
}

resource "aws_cloudwatch_log_group" "fraud" {
  name              = "/aws/${var.project_name}/${var.environment}"
  retention_in_days = 30
  kms_key_id        = aws_kms_key.fraud.arn
}

resource "aws_cloudwatch_metric_alarm" "endpoint_5xx" {
  alarm_name          = "${var.project_name}-${var.environment}-endpoint-5xx"
  namespace           = "AWS/SageMaker"
  metric_name         = "Invocation5XXErrors"
  dimensions          = { EndpointName = aws_sagemaker_endpoint.fraud.name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_metric_alarm" "endpoint_latency" {
  alarm_name          = "${var.project_name}-${var.environment}-endpoint-latency"
  namespace           = "AWS/SageMaker"
  metric_name         = "ModelLatency"
  dimensions          = { EndpointName = aws_sagemaker_endpoint.fraud.name }
  statistic           = "p95"
  period              = 300
  evaluation_periods  = 2
  threshold           = var.latency_alarm_ms
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}
