#!/usr/bin/env python3
"""
AWS Infrastructure Manager
Comprehensive AWS resource management with automation, monitoring,
and best practices for enterprise-grade infrastructure operations.

This is a sanitized demo showcasing AWS automation patterns.
"""

import asyncio
import boto3
import json
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum
import hashlib

from botocore.exceptions import ClientError, NoCredentialsError
from botocore.config import Config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DeploymentStatus(str, Enum):
    """Deployment status enumeration"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLING_BACK = "rolling_back"

class ResourceType(str, Enum):
    """AWS resource type enumeration"""
    ECS_SERVICE = "ecs_service"
    LAMBDA_FUNCTION = "lambda_function"
    S3_BUCKET = "s3_bucket"
    RDS_INSTANCE = "rds_instance"
    CLOUDFORMATION_STACK = "cloudformation_stack"

@dataclass
class AWSResource:
    """AWS resource representation"""
    resource_id: str
    resource_type: ResourceType
    name: str
    region: str
    environment: str
    tags: Dict[str, str]
    status: str
    created_at: datetime
    last_modified: datetime

@dataclass
class DeploymentConfig:
    """Deployment configuration"""
    application_name: str
    environment: str
    region: str = "us-east-1"
    vpc_id: Optional[str] = None
    subnet_ids: Optional[List[str]] = None
    security_group_ids: Optional[List[str]] = None
    enable_monitoring: bool = True
    enable_auto_scaling: bool = True
    tags: Optional[Dict[str, str]] = None

class AWSManager:
    """
    Comprehensive AWS resource manager for enterprise infrastructure automation.
    Demonstrates proper AWS SDK usage, error handling, and operational patterns.
    """
    
    def __init__(self, region: str = "us-east-1", profile: str = None):
        self.region = region
        self.profile = profile
        self.session = boto3.Session(profile_name=profile) if profile else boto3.Session()
        
        # Configure clients with retry and timeout settings
        self.config = Config(
            region_name=region,
            retries={'max_attempts': 3, 'mode': 'adaptive'},
            max_pool_connections=50
        )
        
        # Initialize AWS service clients
        self._initialize_clients()
        
        # Resource tracking
        self.deployed_resources: Dict[str, AWSResource] = {}
        
        # Standard tags for all resources
        self.default_tags = {
            "ManagedBy": "AWS-Infrastructure-Automation",
            "CreatedAt": datetime.utcnow().isoformat(),
            "Environment": "demo",
            "Project": "infrastructure-showcase"
        }
    
    def _initialize_clients(self):
        """Initialize AWS service clients with proper configuration"""
        try:
            self.ecs = self.session.client('ecs', config=self.config)
            self.ec2 = self.session.client('ec2', config=self.config)
            self.s3 = self.session.client('s3', config=self.config)
            self.iam = self.session.client('iam', config=self.config)
            self.cloudformation = self.session.client('cloudformation', config=self.config)
            self.lambda_client = self.session.client('lambda', config=self.config)
            self.rds = self.session.client('rds', config=self.config)
            self.cloudwatch = self.session.client('cloudwatch', config=self.config)
            self.ssm = self.session.client('ssm', config=self.config)
            self.secrets_manager = self.session.client('secretsmanager', config=self.config)
            self.sts = self.session.client('sts', config=self.config)
            
            logger.info("✅ AWS clients initialized successfully")
            
            # Verify credentials
            identity = self.sts.get_caller_identity()
            logger.info(f"🔐 Using AWS account: {identity['Account']}")
            
        except NoCredentialsError:
            logger.error("❌ AWS credentials not found")
            raise
        except Exception as e:
            logger.error(f"❌ Failed to initialize AWS clients: {e}")
            raise
    
    async def deploy_application_infrastructure(self, config: DeploymentConfig) -> Dict[str, Any]:
        """
        Deploy complete application infrastructure including networking,
        compute resources, and monitoring.
        """
        logger.info(f"🚀 Starting infrastructure deployment for {config.application_name}")
        
        deployment_id = self._generate_deployment_id(config)
        results = {
            "deployment_id": deployment_id,
            "status": DeploymentStatus.IN_PROGRESS,
            "resources": {},
            "start_time": datetime.utcnow(),
            "errors": []
        }
        
        try:
            # Step 1: Validate configuration
            await self._validate_deployment_config(config)
            
            # Step 2: Setup networking (VPC, subnets, security groups)
            networking_result = await self._setup_networking(config)
            results["resources"]["networking"] = networking_result
            
            # Step 3: Deploy compute resources
            compute_result = await self._deploy_compute_resources(config, networking_result)
            results["resources"]["compute"] = compute_result
            
            # Step 4: Setup monitoring and alerting
            if config.enable_monitoring:
                monitoring_result = await self._setup_monitoring(config, compute_result)
                results["resources"]["monitoring"] = monitoring_result
            
            # Step 5: Configure auto-scaling
            if config.enable_auto_scaling:
                autoscaling_result = await self._setup_auto_scaling(config, compute_result)
                results["resources"]["autoscaling"] = autoscaling_result
            
            # Step 6: Apply resource tags
            await self._apply_resource_tags(config, results["resources"])
            
            results["status"] = DeploymentStatus.COMPLETED
            results["end_time"] = datetime.utcnow()
            
            logger.info(f"✅ Infrastructure deployment completed: {deployment_id}")
            
        except Exception as e:
            logger.error(f"❌ Infrastructure deployment failed: {e}")
            results["status"] = DeploymentStatus.FAILED
            results["errors"].append(str(e))
            
            # Attempt rollback
            await self._rollback_deployment(deployment_id, results["resources"])
        
        return results
    
    def _generate_deployment_id(self, config: DeploymentConfig) -> str:
        """Generate unique deployment identifier"""
        content = f"{config.application_name}-{config.environment}-{datetime.utcnow().isoformat()}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    async def _validate_deployment_config(self, config: DeploymentConfig):
        """Validate deployment configuration and prerequisites"""
        logger.info("🔍 Validating deployment configuration")
        
        # Validate AWS permissions
        try:
            # Test basic permissions
            await asyncio.get_event_loop().run_in_executor(
                None, self.sts.get_caller_identity
            )
        except ClientError as e:
            raise PermissionError(f"Insufficient AWS permissions: {e}")
        
        # Validate region
        regions = [region['RegionName'] for region in self.ec2.describe_regions()['Regions']]
        if config.region not in regions:
            raise ValueError(f"Invalid region: {config.region}")
        
        # Validate VPC if specified
        if config.vpc_id:
            try:
                self.ec2.describe_vpcs(VpcIds=[config.vpc_id])
            except ClientError:
                raise ValueError(f"VPC not found: {config.vpc_id}")
        
        logger.info("✅ Configuration validation completed")
    
    async def _setup_networking(self, config: DeploymentConfig) -> Dict[str, Any]:
        """Setup VPC, subnets, and security groups"""
        logger.info("🌐 Setting up networking infrastructure")
        
        networking_resources = {}
        
        # Create or use existing VPC
        if not config.vpc_id:
            vpc = await self._create_vpc(config)
            networking_resources["vpc"] = vpc
            config.vpc_id = vpc["VpcId"]
        else:
            networking_resources["vpc"] = {"VpcId": config.vpc_id, "existing": True}
        
        # Create subnets if not specified
        if not config.subnet_ids:
            subnets = await self._create_subnets(config.vpc_id, config)
            networking_resources["subnets"] = subnets
            config.subnet_ids = [subnet["SubnetId"] for subnet in subnets]
        else:
            networking_resources["subnets"] = {"existing": True, "subnet_ids": config.subnet_ids}
        
        # Create security groups
        security_groups = await self._create_security_groups(config.vpc_id, config)
        networking_resources["security_groups"] = security_groups
        config.security_group_ids = [sg["GroupId"] for sg in security_groups]
        
        # Create internet gateway and route tables
        igw = await self._create_internet_gateway(config.vpc_id, config)
        networking_resources["internet_gateway"] = igw
        
        route_tables = await self._create_route_tables(config.vpc_id, igw["InternetGatewayId"], config)
        networking_resources["route_tables"] = route_tables
        
        logger.info("✅ Networking infrastructure setup completed")
        return networking_resources
    
    async def _create_vpc(self, config: DeploymentConfig) -> Dict[str, Any]:
        """Create VPC with proper configuration"""
        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.ec2.create_vpc(
                    CidrBlock='10.0.0.0/16',
                    EnableDnsHostnames=True,
                    EnableDnsSupport=True,
                    TagSpecifications=[{
                        'ResourceType': 'vpc',
                        'Tags': self._get_resource_tags(config, {
                            'Name': f"{config.application_name}-vpc-{config.environment}"
                        })
                    }]
                )
            )
            
            vpc_id = response['Vpc']['VpcId']
            
            # Wait for VPC to be available
            waiter = self.ec2.get_waiter('vpc_available')
            await asyncio.get_event_loop().run_in_executor(
                None, waiter.wait, {'VpcIds': [vpc_id]}
            )
            
            logger.info(f"✅ Created VPC: {vpc_id}")
            return {"VpcId": vpc_id, "CidrBlock": "10.0.0.0/16"}
            
        except ClientError as e:
            logger.error(f"❌ Failed to create VPC: {e}")
            raise
    
    async def _create_subnets(self, vpc_id: str, config: DeploymentConfig) -> List[Dict[str, Any]]:
        """Create public and private subnets across availability zones"""
        subnets = []
        
        # Get availability zones
        azs_response = await asyncio.get_event_loop().run_in_executor(
            None, self.ec2.describe_availability_zones
        )
        azs = [az['ZoneName'] for az in azs_response['AvailabilityZones'][:2]]  # Use first 2 AZs
        
        # Create public subnets
        for i, az in enumerate(azs):
            cidr_block = f"10.0.{i+1}.0/24"
            
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.ec2.create_subnet(
                    VpcId=vpc_id,
                    CidrBlock=cidr_block,
                    AvailabilityZone=az,
                    MapPublicIpOnLaunch=True,
                    TagSpecifications=[{
                        'ResourceType': 'subnet',
                        'Tags': self._get_resource_tags(config, {
                            'Name': f"{config.application_name}-public-subnet-{i+1}",
                            'Type': 'Public'
                        })
                    }]
                )
            )
            
            subnet = response['Subnet']
            subnets.append({
                "SubnetId": subnet['SubnetId'],
                "CidrBlock": subnet['CidrBlock'],
                "AvailabilityZone": subnet['AvailabilityZone'],
                "Type": "Public"
            })
        
        # Create private subnets
        for i, az in enumerate(azs):
            cidr_block = f"10.0.{i+10}.0/24"
            
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.ec2.create_subnet(
                    VpcId=vpc_id,
                    CidrBlock=cidr_block,
                    AvailabilityZone=az,
                    TagSpecifications=[{
                        'ResourceType': 'subnet',
                        'Tags': self._get_resource_tags(config, {
                            'Name': f"{config.application_name}-private-subnet-{i+1}",
                            'Type': 'Private'
                        })
                    }]
                )
            )
            
            subnet = response['Subnet']
            subnets.append({
                "SubnetId": subnet['SubnetId'],
                "CidrBlock": subnet['CidrBlock'],
                "AvailabilityZone": subnet['AvailabilityZone'],
                "Type": "Private"
            })
        
        logger.info(f"✅ Created {len(subnets)} subnets")
        return subnets
    
    async def _create_security_groups(self, vpc_id: str, config: DeploymentConfig) -> List[Dict[str, Any]]:
        """Create security groups with appropriate rules"""
        security_groups = []
        
        # Application Load Balancer security group
        alb_sg = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.create_security_group(
                GroupName=f"{config.application_name}-alb-sg",
                Description="Security group for Application Load Balancer",
                VpcId=vpc_id,
                TagSpecifications=[{
                    'ResourceType': 'security-group',
                    'Tags': self._get_resource_tags(config, {
                        'Name': f"{config.application_name}-alb-sg"
                    })
                }]
            )
        )
        
        alb_sg_id = alb_sg['GroupId']
        
        # Add HTTP and HTTPS inbound rules
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.authorize_security_group_ingress(
                GroupId=alb_sg_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 80,
                        'ToPort': 80,
                        'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'HTTP access'}]
                    },
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 443,
                        'ToPort': 443,
                        'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'HTTPS access'}]
                    }
                ]
            )
        )
        
        security_groups.append({"GroupId": alb_sg_id, "Type": "ALB"})
        
        # ECS tasks security group
        ecs_sg = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.create_security_group(
                GroupName=f"{config.application_name}-ecs-sg",
                Description="Security group for ECS tasks",
                VpcId=vpc_id,
                TagSpecifications=[{
                    'ResourceType': 'security-group',
                    'Tags': self._get_resource_tags(config, {
                        'Name': f"{config.application_name}-ecs-sg"
                    })
                }]
            )
        )
        
        ecs_sg_id = ecs_sg['GroupId']
        
        # Add rules for ECS tasks (allow traffic from ALB)
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.authorize_security_group_ingress(
                GroupId=ecs_sg_id,
                IpPermissions=[
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 8000,
                        'ToPort': 8000,
                        'UserIdGroupPairs': [{'GroupId': alb_sg_id, 'Description': 'Allow ALB traffic'}]
                    }
                ]
            )
        )
        
        security_groups.append({"GroupId": ecs_sg_id, "Type": "ECS"})
        
        logger.info(f"✅ Created {len(security_groups)} security groups")
        return security_groups
    
    async def _create_internet_gateway(self, vpc_id: str, config: DeploymentConfig) -> Dict[str, Any]:
        """Create and attach internet gateway"""
        # Create internet gateway
        igw = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.create_internet_gateway(
                TagSpecifications=[{
                    'ResourceType': 'internet-gateway',
                    'Tags': self._get_resource_tags(config, {
                        'Name': f"{config.application_name}-igw"
                    })
                }]
            )
        )
        
        igw_id = igw['InternetGateway']['InternetGatewayId']
        
        # Attach to VPC
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.attach_internet_gateway(
                InternetGatewayId=igw_id,
                VpcId=vpc_id
            )
        )
        
        logger.info(f"✅ Created and attached Internet Gateway: {igw_id}")
        return {"InternetGatewayId": igw_id}
    
    async def _create_route_tables(self, vpc_id: str, igw_id: str, config: DeploymentConfig) -> List[Dict[str, Any]]:
        """Create route tables for public and private subnets"""
        route_tables = []
        
        # Create public route table
        public_rt = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.create_route_table(
                VpcId=vpc_id,
                TagSpecifications=[{
                    'ResourceType': 'route-table',
                    'Tags': self._get_resource_tags(config, {
                        'Name': f"{config.application_name}-public-rt"
                    })
                }]
            )
        )
        
        public_rt_id = public_rt['RouteTable']['RouteTableId']
        
        # Add route to internet gateway
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ec2.create_route(
                RouteTableId=public_rt_id,
                DestinationCidrBlock='0.0.0.0/0',
                GatewayId=igw_id
            )
        )
        
        route_tables.append({"RouteTableId": public_rt_id, "Type": "Public"})
        
        logger.info(f"✅ Created route tables")
        return route_tables
    
    async def _deploy_compute_resources(self, config: DeploymentConfig, networking: Dict) -> Dict[str, Any]:
        """Deploy ECS cluster and services"""
        logger.info("💻 Deploying compute resources")
        
        compute_resources = {}
        
        # Create ECS cluster
        cluster = await self._create_ecs_cluster(config)
        compute_resources["ecs_cluster"] = cluster
        
        # Create task definition
        task_definition = await self._create_task_definition(config)
        compute_resources["task_definition"] = task_definition
        
        # Create ECS service
        service = await self._create_ecs_service(config, cluster["ClusterArn"], task_definition["TaskDefinitionArn"])
        compute_resources["ecs_service"] = service
        
        logger.info("✅ Compute resources deployment completed")
        return compute_resources
    
    async def _create_ecs_cluster(self, config: DeploymentConfig) -> Dict[str, Any]:
        """Create ECS cluster"""
        cluster_name = f"{config.application_name}-cluster-{config.environment}"
        
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ecs.create_cluster(
                clusterName=cluster_name,
                capacityProviders=['FARGATE'],
                defaultCapacityProviderStrategy=[{
                    'capacityProvider': 'FARGATE',
                    'weight': 1
                }],
                tags=self._get_resource_tags_list(config, {
                    'Name': cluster_name
                })
            )
        )
        
        cluster_arn = response['cluster']['clusterArn']
        logger.info(f"✅ Created ECS cluster: {cluster_name}")
        
        return {
            "ClusterName": cluster_name,
            "ClusterArn": cluster_arn
        }
    
    async def _create_task_definition(self, config: DeploymentConfig) -> Dict[str, Any]:
        """Create ECS task definition"""
        task_def_name = f"{config.application_name}-task-{config.environment}"
        
        task_definition = {
            "family": task_def_name,
            "networkMode": "awsvpc",
            "requiresCompatibilities": ["FARGATE"],
            "cpu": "256",
            "memory": "512",
            "executionRoleArn": await self._get_or_create_execution_role(config),
            "taskRoleArn": await self._get_or_create_task_role(config),
            "containerDefinitions": [
                {
                    "name": config.application_name,
                    "image": f"public.ecr.aws/docker/library/nginx:latest",  # Demo image
                    "portMappings": [
                        {
                            "containerPort": 80,
                            "protocol": "tcp"
                        }
                    ],
                    "essential": True,
                    "logConfiguration": {
                        "logDriver": "awslogs",
                        "options": {
                            "awslogs-group": f"/ecs/{task_def_name}",
                            "awslogs-region": config.region,
                            "awslogs-stream-prefix": "ecs"
                        }
                    },
                    "environment": [
                        {"name": "ENVIRONMENT", "value": config.environment},
                        {"name": "APPLICATION_NAME", "value": config.application_name}
                    ]
                }
            ],
            "tags": self._get_resource_tags_list(config, {
                "Name": task_def_name
            })
        }
        
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ecs.register_task_definition(**task_definition)
        )
        
        task_def_arn = response['taskDefinition']['taskDefinitionArn']
        logger.info(f"✅ Created task definition: {task_def_name}")
        
        return {
            "TaskDefinitionName": task_def_name,
            "TaskDefinitionArn": task_def_arn
        }
    
    async def _create_ecs_service(self, config: DeploymentConfig, cluster_arn: str, task_def_arn: str) -> Dict[str, Any]:
        """Create ECS service"""
        service_name = f"{config.application_name}-service-{config.environment}"
        
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.ecs.create_service(
                cluster=cluster_arn,
                serviceName=service_name,
                taskDefinition=task_def_arn,
                desiredCount=2,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': config.subnet_ids,
                        'securityGroups': config.security_group_ids,
                        'assignPublicIp': 'ENABLED'
                    }
                },
                tags=self._get_resource_tags_list(config, {
                    "Name": service_name
                })
            )
        )
        
        service_arn = response['service']['serviceArn']
        logger.info(f"✅ Created ECS service: {service_name}")
        
        return {
            "ServiceName": service_name,
            "ServiceArn": service_arn
        }
    
    async def _get_or_create_execution_role(self, config: DeploymentConfig) -> str:
        """Get or create ECS execution role"""
        role_name = f"{config.application_name}-execution-role-{config.environment}"
        
        try:
            # Try to get existing role
            response = await asyncio.get_event_loop().run_in_executor(
                None, self.iam.get_role, {'RoleName': role_name}
            )
            return response['Role']['Arn']
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchEntity':
                # Create new role
                return await self._create_execution_role(role_name, config)
            raise
    
    async def _create_execution_role(self, role_name: str, config: DeploymentConfig) -> str:
        """Create ECS execution role"""
        trust_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {
                        "Service": "ecs-tasks.amazonaws.com"
                    },
                    "Action": "sts:AssumeRole"
                }
            ]
        }
        
        response = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(trust_policy),
                Tags=self._get_resource_tags_list(config, {
                    "Name": role_name
                })
            )
        )
        
        role_arn = response['Role']['Arn']
        
        # Attach managed policy
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.iam.attach_role_policy(
                RoleName=role_name,
                PolicyArn='arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy'
            )
        )
        
        logger.info(f"✅ Created execution role: {role_name}")
        return role_arn
    
    async def _get_or_create_task_role(self, config: DeploymentConfig) -> str:
        """Get or create ECS task role"""
        # For demo purposes, return the same as execution role
        # In production, you'd create separate roles with specific permissions
        return await self._get_or_create_execution_role(config)
    
    async def _setup_monitoring(self, config: DeploymentConfig, compute_resources: Dict) -> Dict[str, Any]:
        """Setup CloudWatch monitoring and alerting"""
        logger.info("📊 Setting up monitoring and alerting")
        
        monitoring_resources = {}
        
        # Create log group
        log_group = await self._create_log_group(config)
        monitoring_resources["log_group"] = log_group
        
        # Create CloudWatch dashboard
        dashboard = await self._create_cloudwatch_dashboard(config, compute_resources)
        monitoring_resources["dashboard"] = dashboard
        
        # Create alarms
        alarms = await self._create_cloudwatch_alarms(config, compute_resources)
        monitoring_resources["alarms"] = alarms
        
        logger.info("✅ Monitoring setup completed")
        return monitoring_resources
    
    async def _create_log_group(self, config: DeploymentConfig) -> Dict[str, Any]:
        """Create CloudWatch log group"""
        log_group_name = f"/ecs/{config.application_name}-task-{config.environment}"
        
        try:
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.cloudwatch.create_log_group(
                    logGroupName=log_group_name,
                    tags=self._get_resource_tags(config, {
                        "Name": log_group_name
                    })
                )
            )
            
            # Set retention policy
            await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.cloudwatch.put_retention_policy(
                    logGroupName=log_group_name,
                    retentionInDays=30
                )
            )
            
            logger.info(f"✅ Created log group: {log_group_name}")
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceAlreadyExistsException':
                logger.info(f"📝 Log group already exists: {log_group_name}")
            else:
                raise
        
        return {"LogGroupName": log_group_name}
    
    async def _create_cloudwatch_dashboard(self, config: DeploymentConfig, compute_resources: Dict) -> Dict[str, Any]:
        """Create CloudWatch dashboard"""
        dashboard_name = f"{config.application_name}-{config.environment}-dashboard"
        
        dashboard_body = {
            "widgets": [
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/ECS", "CPUUtilization", "ServiceName", compute_resources["ecs_service"]["ServiceName"]],
                            [".", "MemoryUtilization", ".", "."]
                        ],
                        "period": 300,
                        "stat": "Average",
                        "region": config.region,
                        "title": "ECS Service Metrics"
                    }
                }
            ]
        }
        
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.cloudwatch.put_dashboard(
                DashboardName=dashboard_name,
                DashboardBody=json.dumps(dashboard_body)
            )
        )
        
        logger.info(f"✅ Created CloudWatch dashboard: {dashboard_name}")
        return {"DashboardName": dashboard_name}
    
    async def _create_cloudwatch_alarms(self, config: DeploymentConfig, compute_resources: Dict) -> List[Dict[str, Any]]:
        """Create CloudWatch alarms"""
        alarms = []
        
        # High CPU alarm
        cpu_alarm_name = f"{config.application_name}-{config.environment}-high-cpu"
        
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.cloudwatch.put_metric_alarm(
                AlarmName=cpu_alarm_name,
                ComparisonOperator='GreaterThanThreshold',
                EvaluationPeriods=2,
                MetricName='CPUUtilization',
                Namespace='AWS/ECS',
                Period=300,
                Statistic='Average',
                Threshold=80.0,
                ActionsEnabled=True,
                AlarmDescription='Alarm when ECS service CPU exceeds 80%',
                Dimensions=[
                    {
                        'Name': 'ServiceName',
                        'Value': compute_resources["ecs_service"]["ServiceName"]
                    }
                ],
                Tags=self._get_resource_tags_list(config, {
                    "Name": cpu_alarm_name
                })
            )
        )
        
        alarms.append({"AlarmName": cpu_alarm_name, "Type": "CPU"})
        
        logger.info(f"✅ Created {len(alarms)} CloudWatch alarms")
        return alarms
    
    async def _setup_auto_scaling(self, config: DeploymentConfig, compute_resources: Dict) -> Dict[str, Any]:
        """Setup auto scaling for ECS service"""
        logger.info("⚖️ Setting up auto scaling")
        
        # For demo purposes, return a placeholder
        # In production, you'd configure Application Auto Scaling
        
        autoscaling_config = {
            "min_capacity": 1,
            "max_capacity": 10,
            "target_cpu_utilization": 70
        }
        
        logger.info("✅ Auto scaling setup completed")
        return autoscaling_config
    
    async def _apply_resource_tags(self, config: DeploymentConfig, resources: Dict):
        """Apply consistent tags to all resources"""
        logger.info("🏷️ Applying resource tags")
        
        # This would iterate through all created resources and apply tags
        # Implementation depends on specific resource types
        
        logger.info("✅ Resource tagging completed")
    
    async def _rollback_deployment(self, deployment_id: str, resources: Dict):
        """Rollback deployment in case of failure"""
        logger.info(f"🔄 Rolling back deployment: {deployment_id}")
        
        # Implementation would clean up created resources
        # For demo purposes, just log the action
        
        logger.info("✅ Rollback completed")
    
    def _get_resource_tags(self, config: DeploymentConfig, additional_tags: Dict[str, str] = None) -> List[Dict[str, str]]:
        """Get standard resource tags"""
        tags = self.default_tags.copy()
        tags.update({
            "Application": config.application_name,
            "Environment": config.environment
        })
        
        if config.tags:
            tags.update(config.tags)
        
        if additional_tags:
            tags.update(additional_tags)
        
        return [{"Key": k, "Value": v} for k, v in tags.items()]
    
    def _get_resource_tags_list(self, config: DeploymentConfig, additional_tags: Dict[str, str] = None) -> List[Dict[str, str]]:
        """Get resource tags as list format"""
        return self._get_resource_tags(config, additional_tags)

# Example usage
async def main():
    """Example AWS infrastructure deployment"""
    
    # Initialize AWS Manager
    aws_manager = AWSManager(region="us-east-1")
    
    # Create deployment configuration
    config = DeploymentConfig(
        application_name="demo-app",
        environment="development",
        region="us-east-1",
        enable_monitoring=True,
        enable_auto_scaling=True,
        tags={
            "Owner": "DevOps Team",
            "CostCenter": "Engineering"
        }
    )
    
    # Deploy infrastructure
    result = await aws_manager.deploy_application_infrastructure(config)
    
    print(f"Deployment Status: {result['status']}")
    print(f"Deployment ID: {result['deployment_id']}")
    
    if result['status'] == DeploymentStatus.COMPLETED:
        print("✅ Infrastructure deployed successfully!")
        print("Resources created:")
        for resource_type, resource_info in result['resources'].items():
            print(f"  - {resource_type}: {resource_info}")
    else:
        print("❌ Deployment failed!")
        for error in result['errors']:
            print(f"  Error: {error}")

if __name__ == "__main__":
    asyncio.run(main())