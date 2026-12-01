output "ingest_url" {
  description = "Public HTTP endpoint for sensor ingestion."
  value       = "${aws_apigatewayv2_api.ingest.api_endpoint}/sensors"
}

output "measurements_queue_url" {
  description = "URL of the SQS measurements queue."
  value       = aws_sqs_queue.measurements.id
}

output "measurements_dlq_url" {
  description = "URL of the measurements dead-letter queue."
  value       = aws_sqs_queue.measurements_dlq.id
}

output "history_url" {
  description = "History API URL template."
  value       = "${aws_apigatewayv2_api.ingest.api_endpoint}/sensors/{sensor_id}/history"
}
