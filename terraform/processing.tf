locals {
  processing_source_dir = "${path.module}/../functions/processing"
  processing_zip        = "${path.module}/../functions/processing.zip"
}

data "archive_file" "processing" {
  type        = "zip"
  source_dir  = local.processing_source_dir
  output_path = local.processing_zip
}

resource "aws_dynamodb_table" "processed_measurements" {
  name         = "${var.project_name}-processed"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "message_id"

  attribute {
    name = "message_id"
    type = "S"
  }
}

resource "aws_dynamodb_table" "sensor_state" {
  name         = "${var.project_name}-sensor-state"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sensor_id"

  attribute {
    name = "sensor_id"
    type = "S"
  }
}

resource "aws_iam_role" "processing" {
  name = "${var.project_name}-processing-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "processing_basic" {
  role       = aws_iam_role.processing.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy_attachment" "processing_vpc" {
  role       = aws_iam_role.processing.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "processing" {
  name = "${var.project_name}-processing-policy"
  role = aws_iam_role.processing.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:GetQueueAttributes"
        ]
        Resource = aws_sqs_queue.measurements.arn
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:GetItem",
          "dynamodb:UpdateItem"
        ]
        Resource = [
          aws_dynamodb_table.processed_measurements.arn,
          aws_dynamodb_table.sensor_state.arn
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.database.arn
      }
    ]
  })
}

resource "aws_lambda_function" "processing" {
  function_name = "${var.project_name}-processing"
  role          = aws_iam_role.processing.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  timeout       = 30
  memory_size   = 128

  filename         = data.archive_file.processing.output_path
  source_code_hash = data.archive_file.processing.output_base64sha256

  environment {
    variables = {
      PROCESSED_TABLE    = aws_dynamodb_table.processed_measurements.name
      SENSOR_STATE_TABLE = aws_dynamodb_table.sensor_state.name
      DB_SECRET_ARN      = aws_secretsmanager_secret.database.arn
    }
  }

  vpc_config {
    subnet_ids         = [aws_subnet.private_a.id, aws_subnet.private_b.id]
    security_group_ids = [aws_security_group.lambda.id]
  }

  depends_on = [
    aws_iam_role_policy_attachment.processing_basic,
    aws_iam_role_policy.processing
  ]
}

resource "aws_lambda_event_source_mapping" "processing" {
  event_source_arn                   = aws_sqs_queue.measurements.arn
  function_name                      = aws_lambda_function.processing.arn
  batch_size                         = 10
  maximum_batching_window_in_seconds = 1
  function_response_types            = ["ReportBatchItemFailures"]
}
