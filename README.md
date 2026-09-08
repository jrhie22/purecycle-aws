# Pure-Cycle: Ghost Fiber Laundry Analyzer

## The Problem
Synthetic textiles shed microfibers during washing, and a significant share of ocean microplastics comes from textiles.
Most people have no simple way to understand a garment’s shedding risk from the care label.

## Why it matters
Small, practical behavior changes (cold wash, gentle cycle, fiber capture) can meaningfully reduce microfiber pollution).

## The Solution
An AWS supported serverless application that identifies high shedding fabrics from a simple photo of a care label, estimates an
"Ocean Impact Score," and tracks each user's cumulative microplastic reduction over time.

## Domain Knowledge and Assumption for Microplastic Calculations

The "microplastic reduction" estimate shown in the app is an approximate estimate for quick prototyping, not a scientifically validated measurement. 

It works as follows:

1. AI assigns an "Ocean Impact Score" (1–10) based on the garment's material
   composition, as a proxy for synthetic-fiber content.
2. That score linearly scales a baseline shedding estimate, capped at 900mg per
   wash for a fully synthetic garment.
3. AI also estimates a reduction percentage (e.g., "35–50%") from the
   recommended wash changes, based on general research trends it has learned
   during training which is an LLM-generated estimate.
4. Final reduction (mg) = baseline shedding × reduction percentage.

**Limitations**
This model is meant to make the concept of microfiber reduction tangible and motivating, not to
serve as a scientifically precise measurement. A production version of this
idea would need calibration against real experimental shedding data.


## Architecture

```
[User] → [Streamlit (runs locally)] → HTTPS → [API Gateway] → [Lambda]
                                                                    │
                            ┌───────────────────────────────────────┼──────────────────────┐
                            ▼                                       ▼                       ▼
                    [S3: raw label image]           [Bedrock: Claude image analysis]  [DynamoDB: scans + cumulative totals]
```

The backend is defined as code with **AWS SAM** (`template.yaml`) — `sam build && sam deploy`
reproduces the whole stack (Lambda, API Gateway, IAM role) from scratch. 

Streamlit is a local demo client only; it just calls the API Gateway URL and does not hold AWS credentials, Bedrock prompt, or the model ID 

## Technical Stack
- **Frontend**: Streamlit (Python) — local demo client
- **AI Engine**: Amazon Bedrock (Claude)
- **Compute**: AWS Lambda (Python 3.12), split into `handler` / `services` / `repositories` / `schemas`
- **API**: Amazon API Gateway (HTTP API)
- **Storage**: Amazon S3 (raw images) + Amazon DynamoDB (scan history + per-user cumulative totals, single-table design)
- **IaC**: AWS SAM(CloudFormation)
- **SDK**: Boto3

## Project structure

```
app.py                   # Streamlit client (local demo only, not deployed)
lambda/
  handler.py              # Lambda entry point — request parsing + response assembly
  services.py             # BedrockAnalyzer, MicroplasticCalculator (business logic)
  repositories.py         # S3Repository, DynamoRepository (storage access)
  schemas.py               # Request validation
template.yaml             # AWS SAM infrastructure definition
samconfig.toml            # Saved `sam deploy` parameters
```

## Running locally

```bash
pip install streamlit boto3 requests pillow python-dotenv
cp .env.example .env   # fill in AWS_REGION, DYNAMODB_TABLE_NAME, API_GATEWAY_URL
streamlit run app.py
```

No AWS credentials are needed on your machine to run the client. Only the deployed API Gateway
URL, since all AWS access happens inside Lambda under its own least-privilege IAM role.

## Deploying the backend

Requires the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
and an existing S3 bucket + DynamoDB table (partition key `user_id`, sort key `scan_id`).

```bash
sam build
sam deploy --guided
```

Note the `ApiUrl` output and put it in `.env` as `API_GATEWAY_URL`.

## Sustainability Impact
By shifting user behavior toward cold water washing for synthetic blends, Pure-Cycle is expected to reduce microplastic leakage.

## Additional Features
- Instead of shaming users, this app provides a leaderboard so people can celebrate the effort they've made to save the ocean from microplastics.
- Per-user identity (name/email) with cumulative microplastic reduction tracked in DynamoDB across sessions.

## Future improvements
- Real authentication (e.g., AWS Cognito) in place of the current name/email text field
- FastAPI + Mangum on top of the existing Lambda for request validation and auto-generated API docs
- Event-driven processing via SQS for decoupled, asynchronous analysis

## Others
This project was awarded 3rd place in AWS Micro Hackathon for building an application on environmental sustainability
This Hackathon was held in partnership with GWU SITA (Students in Tech Association), GW WiCS (Women in Computer Science), GW NSBE (National Society of Black Engineers), and the GMU AWS Cloud Club.

<img width="439" height="287" alt="image" src="https://github.com/user-attachments/assets/d0f9b6db-f181-419c-abdd-909126e34278" />
