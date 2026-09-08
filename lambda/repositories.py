"""Access to external storage: S3 (images) and DynamoDB (scan history + totals)."""

import os
from decimal import Decimal

import boto3

S3_BUCKET_NAME = os.environ["S3_BUCKET_NAME"]
TABLE_NAME = os.environ["TABLE_NAME"]
REGION = os.environ.get("AWS_REGION")

_s3 = boto3.client("s3", region_name=REGION)
_dynamodb = boto3.resource("dynamodb", region_name=REGION)
_table = _dynamodb.Table(TABLE_NAME)


class S3Repository:
    def save_image(self, key: str, image_bytes: bytes, media_type: str) -> None:
        _s3.put_object(
            Bucket=S3_BUCKET_NAME,
            Key=key,
            Body=image_bytes,
            ContentType=media_type,
        )


class DynamoRepository:
    def save_scan_and_update_totals(self, user_id, scan_id, timestamp, data, impact) -> dict:
        """Persist this scan and atomically update the user's running total."""
        _table.put_item(
            Item={
                "user_id": user_id,
                "scan_id": scan_id,
                "date": timestamp,
                "materials": str(data.get("materials", "")).strip() or "Unknown",
                "score": Decimal(str(data.get("score", -1))),
                "why_it_matters": str(data.get("why_it_matters", "")).strip(),
                "recommended_wash_settings": data.get("recommended_wash_settings", []) or [],
                "microplastic_reduction_actions": data.get("microplastic_reduction_actions", []) or [],
                "estimated_impact_reduction": str(data.get("estimated_impact_reduction", "")).strip(),
                "baseline_shed_mg": Decimal(str(impact["baseline_shed_mg"])),
                "reduction_mg": Decimal(str(impact["reduction_mg"])),
            }
        )

        summary = _table.update_item(
            Key={"user_id": user_id, "scan_id": "SUMMARY"},
            UpdateExpression=(
                "ADD cumulative_reduction_mg :r, scan_count :one "
                "SET last_updated = :t"
            ),
            ExpressionAttributeValues={
                ":r": Decimal(str(impact["reduction_mg"])),
                ":one": 1,
                ":t": timestamp,
            },
            ReturnValues="ALL_NEW",
        )
        return summary["Attributes"]
