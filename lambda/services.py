"""Business logic: Bedrock image analysis and microplastic-reduction estimation."""

import json
import os
import re

import boto3

REGION = os.environ.get("AWS_REGION_NAME") or os.environ.get("AWS_REGION")
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID")

_bedrock = boto3.client("bedrock-runtime", region_name=REGION)

# Rough baseline: fully-synthetic garment sheds ~900mg of microfibers per
# wash (mid-point of commonly cited 600-900mg/wash research figures for
# synthetic textiles). We scale that baseline by the Ocean Impact Score
# (1-10) to approximate how synthetic-heavy a given garment is.
MAX_BASELINE_SHED_MG = 900.0

PROMPT_TEXT = """
<instructions>
You are a Marine Biologist and Textile Scientist. You specialize in microfiber pollution from textiles and evidence-based washing practices that reduce microplastic runoff into aquatic ecosystems.

Base your recommendations on established environmental research regarding microfiber shedding, including factors such as material type (synthetic vs natural), water temperature, agitation level, and spin speed.
</instructions>
<task>
1. Identify all materials listed on the clothing label and their percentages.

2. Classify each material by microplastic shedding risk:
   - High Risk: polyester, nylon, acrylic, elastane/spandex, synthetic blends
   - Medium Risk: rayon/viscose and partial synthetic blends
   - Low Risk: cotton, linen, wool

3. Provide an 'Ocean Impact Score' (1-10), where:
   - 1-3 = low (mostly natural fibers)
   - 4-6 = mixed/blended materials
   - 7-10 = high synthetic content and high shedding potential

4. Generate 2-3 practical washing recommendations that directly reduce microplastic runoff.
   These must:
   - Be easy to follow in a single wash (no multi-step routines)
   - Include specific machine settings where relevant:
     - Cold water (<=30C / 86F)
     - Gentle/Delicate cycle
     - Low to medium spin speed
   - Include at least one microplastic-specific action when synthetics are present (e.g., use of a microfiber bag or filter, washing less frequently)

5. Provide an estimated reduction in microplastic shedding (as a percentage range) if the recommendations are followed.
   - Base estimates on general research trends (e.g., colder water and reduced agitation can reduce shedding by ~20-50%)
   - Adjust estimates depending on material risk level

6. Keep tone action-oriented and informative, not judgmental or alarmist.

7. Output format:
Return ONLY valid JSON. Do not wrap in markdown fences.

Schema:
{
  "materials": "string (all materials + percentages as written)",
  "material_risk": [{"material": "string", "risk": "High|Medium|Low"}],
  "score": 1-10,
  "why_it_matters": "string (1-2 sentences)",
  "recommended_wash_settings": ["string", "string", "string"],
  "microplastic_reduction_actions": ["string", "string"],
  "estimated_impact_reduction": "string (e.g. \\"35-50%\\")"
}
</task>
"""


class AnalysisError(Exception):
    pass


class BedrockAnalyzer:
    def analyze(self, image_b64: str, media_type: str) -> dict:
        """Call Bedrock with the label image and parse the JSON result."""
        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1000,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": image_b64,
                                },
                            },
                            {"type": "text", "text": PROMPT_TEXT},
                        ],
                    }
                ],
            }
        )

        response = _bedrock.invoke_model(modelId=BEDROCK_MODEL_ID, body=body)
        raw_body = response.get("body").read()
        if not raw_body:
            raise AnalysisError("Bedrock returned an empty response body.")

        result = json.loads(raw_body.decode("utf-8", errors="replace"))
        model_text = ""
        try:
            model_text = result["content"][0].get("text", "")
        except (KeyError, IndexError, AttributeError):
            pass

        return self._extract_json(model_text)

    def _extract_json(self, model_text: str) -> dict:
        cleaned = (model_text or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(cleaned[start : end + 1])
            raise AnalysisError(f"Model returned non-JSON output: {cleaned[:500]}")


class MicroplasticCalculator:
    def calculate(self, data: dict) -> dict:
        """Estimate mg of microplastics saved by following the advice."""
        try:
            score = float(data.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        score = max(0.0, min(10.0, score))

        baseline_shed_mg = (score / 10.0) * MAX_BASELINE_SHED_MG
        reduction_pct = self._parse_reduction_pct(data.get("estimated_impact_reduction"))
        reduction_mg = baseline_shed_mg * (reduction_pct / 100.0)

        return {
            "baseline_shed_mg": round(baseline_shed_mg, 1),
            "reduction_pct": round(reduction_pct, 1),
            "reduction_mg": round(reduction_mg, 1),
        }

    def _parse_reduction_pct(self, estimated_impact_reduction) -> float:
        """Parse '35-50%' / '35-50%' / '40%' into a 0-100 midpoint value."""
        if not estimated_impact_reduction:
            return 0.0
        numbers = re.findall(r"\d+(?:\.\d+)?", str(estimated_impact_reduction))
        if not numbers:
            return 0.0
        values = [float(n) for n in numbers[:2]]
        return sum(values) / len(values)
