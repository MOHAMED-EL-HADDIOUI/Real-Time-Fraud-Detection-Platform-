output "lake_bucket" {
  value = aws_s3_bucket.fraud_lake.id
}

output "transaction_stream_name" {
  value = aws_kinesis_stream.transactions.name
}

output "online_feature_table" {
  value = aws_dynamodb_table.online_features.name
}

output "sagemaker_endpoint_name" {
  value = aws_sagemaker_endpoint.fraud.name
}

output "sagemaker_role_arn" {
  value = aws_iam_role.sagemaker.arn
}

output "log_group" {
  value = aws_cloudwatch_log_group.fraud.name
}
