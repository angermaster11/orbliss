"""
AWS Adapter.

Provides AWS capabilities, checks live resource states using boto3,
and uses Tavily for docs fallback.
"""

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

from . import Adapter, AdapterResult


class AWSAdapter(Adapter):
    
    @property
    def name(self) -> str:
        return "aws"
        
    def get_capabilities(self) -> list[str]:
        return [
            "check_aws_credentials",
            "list_ec2_instances",
            "check_s3_bucket",
            "check_resource_state"
        ]
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """
        Check state based on a query like 'ec2:i-12345' or 's3:my-bucket'.
        """
        try:
            # Parse query
            if ":" not in resource_query:
                return AdapterResult(False, "", "Query must be in format 'service:resource_id' (e.g. 'ec2:i-1234')")
                
            service, resource_id = resource_query.split(":", 1)
            
            if service == "ec2":
                ec2 = boto3.client("ec2")
                resp = ec2.describe_instances(InstanceIds=[resource_id])
                if not resp["Reservations"]:
                    return AdapterResult(False, "", f"EC2 instance {resource_id} not found.")
                instance = resp["Reservations"][0]["Instances"][0]
                state = instance["State"]["Name"]
                ip = instance.get("PublicIpAddress", "No Public IP")
                return AdapterResult(True, {"state": state, "public_ip": ip})
                
            elif service == "s3":
                s3 = boto3.client("s3")
                try:
                    s3.head_bucket(Bucket=resource_id)
                    return AdapterResult(True, {"exists": True})
                except ClientError as e:
                    error_code = e.response['Error']['Code']
                    if error_code == '404':
                        return AdapterResult(False, "", f"Bucket {resource_id} does not exist.")
                    elif error_code == '403':
                        return AdapterResult(False, "", f"Bucket {resource_id} is private/forbidden.")
                    raise
                    
            return AdapterResult(False, "", f"Unsupported service '{service}' in state check.")
            
        except NoCredentialsError:
            return AdapterResult(False, "", "AWS credentials not configured. Run 'orbliss aws setup'.")
        except Exception as e:
            return AdapterResult(False, "", str(e))
            
    def get_docs(self, topic: str) -> AdapterResult:
        """
        AWS SDK/CLI docs. Delegates to Tavily for live examples.
        """
        from .tavily import TavilyAdapter
        tavily = TavilyAdapter()
        return tavily.get_docs(f"AWS python boto3 {topic} tutorial example")
