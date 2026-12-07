data "archive_file" "worker" {
  type        = "zip"
  source_file = "${path.module}/lambda/worker.py"
  output_path = "${path.module}/worker.zip"
}

locals {
  table_name         = "${var.name_prefix}-results"
  worker_name        = "${var.name_prefix}-worker"
  state_machine_name = "${var.name_prefix}-workflow"
  worker_log_group   = "/aws/lambda/${local.worker_name}"
}

resource "aws_dynamodb_table" "page_results" {
  name         = local.table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "job_id"
  range_key    = "page_no"

  attribute {
    name = "job_id"
    type = "S"
  }

  attribute {
    name = "page_no"
    type = "N"
  }

  tags = {
    Project   = "revailo-takeoff-demo"
    ManagedBy = "Terraform"
  }
}

resource "aws_cloudwatch_log_group" "worker" {
  name              = local.worker_log_group
  retention_in_days = 3

  tags = {
    Project   = "revailo-takeoff-demo"
    ManagedBy = "Terraform"
  }
}

resource "aws_iam_role" "worker" {
  name = "${var.name_prefix}-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "worker" {
  name = "${var.name_prefix}-worker-policy"
  role = aws_iam_role.worker.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "WriteAndReadOnlyThisJobTable"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:GetItem"]
        Resource = aws_dynamodb_table.page_results.arn
      },
      {
        Sid      = "WriteOnlyThisFunctionsLogGroup"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.worker.arn}:*"
      }
    ]
  })
}

resource "aws_lambda_function" "worker" {
  function_name    = local.worker_name
  role             = aws_iam_role.worker.arn
  runtime          = "python3.12"
  handler          = "worker.lambda_handler"
  filename         = data.archive_file.worker.output_path
  source_code_hash = data.archive_file.worker.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.page_results.name
    }
  }

  depends_on = [
    aws_iam_role_policy.worker,
    aws_cloudwatch_log_group.worker,
  ]

  tags = {
    Project   = "revailo-takeoff-demo"
    ManagedBy = "Terraform"
  }
}

resource "aws_iam_role" "state_machine" {
  name = "${var.name_prefix}-sfn-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "state_machine" {
  name = "${var.name_prefix}-invoke-worker-policy"
  role = aws_iam_role.state_machine.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "InvokeOnlyThePageWorker"
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = aws_lambda_function.worker.arn
    }]
  })
}

resource "aws_sfn_state_machine" "takeoff" {
  name     = local.state_machine_name
  role_arn = aws_iam_role.state_machine.arn
  type     = "STANDARD"

  definition = jsonencode({
    Comment = "Fan out page measurements to one Lambda invocation per page."
    StartAt = "MeasurePages"
    States = {
      MeasurePages = {
        Type           = "Map"
        ItemsPath      = "$.pages"
        MaxConcurrency = 3
        ItemSelector = {
          "job_id.$"  = "$$.Execution.Input.job_id"
          "page_no.$" = "$$.Map.Item.Value"
        }
        Iterator = {
          StartAt = "MeasurePage"
          States = {
            MeasurePage = {
              Type     = "Task"
              Resource = "arn:aws:states:::lambda:invoke"
              Parameters = {
                FunctionName = aws_lambda_function.worker.arn
                "Payload.$"  = "$"
              }
              OutputPath     = "$.Payload"
              TimeoutSeconds = 15
              Retry = [{
                ErrorEquals = [
                  "Lambda.ServiceException",
                  "Lambda.AWSLambdaException",
                  "Lambda.SdkClientException",
                  "Lambda.TooManyRequestsException",
                  "States.Timeout",
                ]
                IntervalSeconds = 1
                BackoffRate     = 2.0
                MaxAttempts     = 3
              }]
              End = true
            }
          }
        }
        End = true
      }
    }
  })

  depends_on = [aws_iam_role_policy.state_machine]

  tags = {
    Project   = "revailo-takeoff-demo"
    ManagedBy = "Terraform"
  }
}
