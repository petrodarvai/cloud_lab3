locals {
  ingest_source_dir = "${path.module}/../functions/ingest"
  ingest_zip        = "${path.module}/../functions/ingest.zip"
}

data "archive_file" "ingest" {
  type        = "zip"
  source_dir  = local.ingest_source_dir
  output_path = local.ingest_zip
}

resource "aws_secretsmanager_secret" "iot_api_key" {
  name                    = "${var.project_name}-iot-api-key"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "iot_api_key" {
  secret_id     = aws_secretsmanager_secret.iot_api_key.id
  secret_string = var.iot_api_key
}

resource "aws_sqs_queue" "measurements" {
  name                       = "${var.project_name}-measurements"
  visibility_timeout_seconds = 30
  message_retention_seconds  = 345600
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.measurements_dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "measurements_dlq" {
  name                      = "${var.project_name}-measurements-dlq"
  message_retention_seconds = 1209600
}

resource "aws_iam_role" "ingest" {
  name = "${var.project_name}-ingest-role"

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

resource "aws_iam_role_policy_attachment" "ingest_basic" {
  role       = aws_iam_role.ingest.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "ingest" {
  name = "${var.project_name}-ingest-policy"
  role = aws_iam_role.ingest.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = aws_sqs_queue.measurements.arn
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.iot_api_key.arn
      }
    ]
  })
}

resource "aws_lambda_function" "ingest" {
  function_name = "${var.project_name}-ingest"
  role          = aws_iam_role.ingest.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  timeout       = 10
  memory_size   = 128

  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256

  environment {
    variables = {
      QUEUE_URL          = aws_sqs_queue.measurements.id
      API_KEY_SECRET_ARN = aws_secretsmanager_secret.iot_api_key.arn
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.ingest_basic,
    aws_iam_role_policy.ingest,
  ]
}

resource "aws_apigatewayv2_api" "ingest" {
  name          = "${var.project_name}-http-api"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "ingest" {
  api_id                 = aws_apigatewayv2_api.ingest.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.ingest.invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "ingest" {
  api_id    = aws_apigatewayv2_api.ingest.id
  route_key = "POST /sensors"
  target    = "integrations/${aws_apigatewayv2_integration.ingest.id}"
}

resource "aws_apigatewayv2_stage" "ingest" {
  api_id      = aws_apigatewayv2_api.ingest.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "api_invoke" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.ingest.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.ingest.execution_arn}/*/*"
}
