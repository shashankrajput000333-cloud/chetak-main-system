# CI/CD Pipeline Documentation

## Overview

The project includes a comprehensive CI/CD pipeline for automated testing, building, and deployment to AWS.

## Pipeline Stages

### 1. Test Stage
- **Unit Tests**: Run pytest with coverage
- **Component Tests**: Integration tests
- **Linting**: Code quality checks (ruff, black)
- **Security**: Library vulnerability scanning

### 2. Build Stage
- **Docker Build**: Build Docker image
- **ECR Push**: Push to Amazon ECR
- **Tagging**: Tag with commit SHA and latest

### 3. Deploy Stage
- **ECS Deployment**: Deploy to AWS ECS
- **Service Update**: Update ECS service
- **Health Check**: Wait for service stability

### 4. Security Scan
- **Trivy Scan**: Vulnerability scanning
- **GitHub Security**: Upload results

## GitHub Actions Workflow

### Triggers
- Push to `main` or `develop`
- Pull requests
- Daily schedule (2 AM UTC)

### Environment Variables
- `AWS_REGION`: ap-south-1
- `ECR_REPOSITORY`: trading-system-backend
- `ECS_SERVICE`: trading-system-service
- `ECS_CLUSTER`: trading-system-cluster

### Secrets Required
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`

## Setup Instructions

### 1. Configure AWS Credentials
```bash
# Add secrets to GitHub repository
# Settings > Secrets > Actions
AWS_ACCESS_KEY_ID=<your-key>
AWS_SECRET_ACCESS_KEY=<your-secret>
```

### 2. Create ECR Repository
```bash
aws ecr create-repository --repository-name trading-system-backend --region ap-south-1
```

### 3. Create ECS Cluster
```bash
aws ecs create-cluster --cluster-name trading-system-cluster
```

### 4. Create ECS Task Definition
```bash
# Create task-definition.json
aws ecs register-task-definition --cli-input-json file://task-definition.json
```

### 5. Create ECS Service
```bash
aws ecs create-service \
  --cluster trading-system-cluster \
  --service-name trading-system-service \
  --task-definition trading-system-task \
  --desired-count 1
```

## Manual Testing

### Run Tests Locally
```bash
cd backend
pytest tests/ -v
```

### Build Docker Image
```bash
docker build -t trading-system-backend ./backend
```

### Run Security Scan
```bash
trivy fs .
```

## Monitoring

### GitHub Actions
- View runs in Actions tab
- Check logs for each stage
- Review security alerts

### AWS CloudWatch
- Monitor ECS service logs
- Track deployment metrics
- Set up alarms

## Troubleshooting

### Test Failures
- Check database connection
- Verify environment variables
- Review test logs

### Build Failures
- Check Dockerfile
- Verify dependencies
- Review build logs

### Deployment Failures
- Check ECS task definition
- Verify IAM permissions
- Review CloudWatch logs
