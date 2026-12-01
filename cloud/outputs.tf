output "aws_region" {
  description = "Region used by the deployment."
  value       = var.aws_region
}

output "state_machine_arn" {
  description = "Standard Step Functions state machine ARN."
  value       = aws_sfn_state_machine.takeoff.arn
}

output "table_name" {
  description = "DynamoDB page-result table name."
  value       = aws_dynamodb_table.page_results.name
}

output "worker_name" {
  description = "Lambda worker function name."
  value       = aws_lambda_function.worker.function_name
}

output "state_machine_name" {
  description = "Step Functions state machine name."
  value       = aws_sfn_state_machine.takeoff.name
}

output "worker_log_group_name" {
  description = "Terraform-managed Lambda log group."
  value       = aws_cloudwatch_log_group.worker.name
}

output "worker_role_name" {
  description = "Lambda execution role name."
  value       = aws_iam_role.worker.name
}

output "state_machine_role_name" {
  description = "Step Functions execution role name."
  value       = aws_iam_role.state_machine.name
}
