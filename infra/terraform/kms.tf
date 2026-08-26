# Customer-managed key for at-rest encryption of the Kinesis transaction
# stream, the DynamoDB online-features table, and the CloudWatch log group.
resource "aws_kms_key" "fraud" {
  description             = "Encryption key for ${var.project_name}-${var.environment} (Kinesis, DynamoDB, CloudWatch Logs)"
  deletion_window_in_days = 7
  enable_key_rotation     = true
}

resource "aws_kms_alias" "fraud" {
  name          = "alias/${var.project_name}-${var.environment}"
  target_key_id = aws_kms_key.fraud.id
}
