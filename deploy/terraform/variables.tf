variable "region" {
  type    = string
  default = "us-east-1"
}
variable "env" {
  type    = string
  default = "prod"
}
variable "image" {
  description = "API, worker and runner image (Dockerfile)"
  type        = string
}
variable "image_web" {
  description = "Dashboard image (web/Dockerfile)"
  type        = string
}
variable "certificate_arn" {
  type = string
}
variable "crawl_schedule" {
  description = "When scheduled crawls run (EventBridge expression)"
  type        = string
  default     = "cron(0 3 * * ? *)"
}
