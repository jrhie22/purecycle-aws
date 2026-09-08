"""
Pure-Cycle: Ghost Fiber Analyzer - Lambda entry point.

Thin layer: parse the request -> call services/repositories -> assemble the response.
Business logic lives in services.py, external storage access in repositories.py.

Expects to be invoked via API Gateway (Lambda proxy integration), with a
JSON body of the form:
    {
      "user_id": "abc123",
      "image_base64": "<base64 webp/jpeg/png bytes>",
      "media_type": "image/webp"   # optional, defaults to image/webp
    }

Environment variables (set in Lambda console -> Configuration):
    S3_BUCKET_NAME       - bucket to store uploaded label images
    TABLE_NAME           - DynamoDB table for scan history + cumulative totals
    BEDROCK_MODEL_ID     - Bedrock model (or inference profile) ID to invoke
    AWS_REGION_NAME      - optional, defaults to the Lambda's own region
"""

import base64
import json
import time
import uuid
from datetime import datetime, timezone

from repositories import DynamoRepository, S3Repository
from schemas import AnalyzeRequest
from services import AnalysisError, BedrockAnalyzer, MicroplasticCalculator

s3_repo = S3Repository()
dynamo_repo = DynamoRepository()
bedrock_analyzer = BedrockAnalyzer()
calculator = MicroplasticCalculator()


def _cors_response(status_code, payload):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(payload, default=str),
    }


def lambda_handler(event, context):
    try:
        raw_body = event.get("body", "{}") or "{}"
        if event.get("isBase64Encoded"):
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        payload = json.loads(raw_body)

        try:
            req = AnalyzeRequest.from_payload(payload)
        except ValueError as e:
            return _cors_response(400, {"error": str(e)})

        image_bytes = base64.b64decode(req.image_base64)

        timestamp = datetime.now(timezone.utc).isoformat()
        scan_id = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}"
        ext = req.media_type.split("/")[-1] if "/" in req.media_type else "webp"
        s3_key = f"uploads/{req.user_id}/{scan_id}.{ext}"

        # 1. Save image to S3
        s3_repo.save_image(s3_key, image_bytes, req.media_type)

        # 2. Call Bedrock for the washing recommendation
        data = bedrock_analyzer.analyze(req.image_base64, req.media_type)

        # 3. Calculate microplastic reduction
        impact = calculator.calculate(data)

        # 4. Save scan + cumulative total to DynamoDB
        summary = dynamo_repo.save_scan_and_update_totals(
            req.user_id, scan_id, timestamp, data, impact
        )

        return _cors_response(
            200,
            {
                "scan_id": scan_id,
                "s3_key": s3_key,
                "analysis": data,
                "impact": impact,
                "cumulative_reduction_mg": float(summary.get("cumulative_reduction_mg", 0)),
                "scan_count": int(summary.get("scan_count", 0)),
            },
        )

    except AnalysisError as e:
        return _cors_response(502, {"error": str(e)})
    except Exception as e:  # noqa: BLE001 - surface any failure to the client
        return _cors_response(500, {"error": f"Analysis failed: {e}"})
