import json
import os
from typing import Any

import boto3
from botocore.config import Config
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

DEFAULT_BEDROCK_REGION = (
    os.getenv("AWS_REGION")
    or os.getenv("AWS_DEFAULT_REGION")
    or "us-east-1"
)
DEFAULT_BEDROCK_CLAUDE_MODEL = (
    os.getenv("BEDROCK_CLAUDE_MODEL_ID")
    or os.getenv("BEDROCK_MODEL_ID")
    or "global.anthropic.claude-sonnet-5-5"
)

DEFAULT_OPENAI_MODEL = (
    os.getenv("DESK_MODEL_1")
    or os.getenv("OPENAI_MODEL")
    or "gpt-4o-mini"
)


def get_openai_client(
    api_key: str | None = None,
    base_url: str | None = None,
) -> OpenAI:
    """Return an OpenAI-compatible client using explicit args or env vars."""
    resolved_key = api_key or os.getenv("API_KEY") 
    resolved_url = base_url or os.getenv("END_POINT")
    kwargs: dict[str, Any] = {}
    if resolved_key:
        kwargs["api_key"] = resolved_key
    if resolved_url:
        kwargs["base_url"] = resolved_url
    return OpenAI(**kwargs)


def get_bedrock_claude_client(
    region: str | None = None,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    session_token: str | None = None,
):
    """Return a boto3 bedrock-runtime client using IAM user keys from args or .env."""
    resolved_region = region or DEFAULT_BEDROCK_REGION
    key = access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
    secret = secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
    token = session_token or os.getenv("AWS_SESSION_TOKEN")

    if not (key and secret):
        raise ValueError(
            "Missing AWS credentials. Set AWS_ACCESS_KEY_ID and "
            "AWS_SECRET_ACCESS_KEY in your .env file."
        )

    session_kwargs: dict[str, Any] = {
        "aws_access_key_id": key,
        "aws_secret_access_key": secret,
        "region_name": resolved_region,
    }
    if token:  # only needed for temporary credentials
        session_kwargs["aws_session_token"] = token

    session = boto3.Session(**session_kwargs)
    return session.client(
        "bedrock-runtime",
        config=Config(
            retries={"max_attempts": 5, "mode": "adaptive"},
            read_timeout=120,
            connect_timeout=10,
        ),
    )

def get_llm_client(
    provider: str = "bedrock",
    *,
    region: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
):
    """Common entry point to get either a 'bedrock' (Claude) or 'openai' client."""
    normalized = (provider or "bedrock").strip().lower()
    if normalized in ("bedrock", "claude", "aws"):
        return get_bedrock_claude_client(region=region)
    if normalized in ("openai", "openai_compatible"):
        return get_openai_client(api_key=api_key, base_url=base_url)
    raise ValueError(f"Unsupported LLM provider: '{provider}'. Use 'bedrock' or 'openai'.")


def _extract_bedrock_text(response_payload: dict[str, Any]) -> str:
    # Handle Converse API response shape
    output_msg = response_payload.get("output", {}).get("message", {})
    converse_parts = [
        block["text"]
        for block in output_msg.get("content", [])
        if isinstance(block, dict) and "text" in block
    ]
    if converse_parts:
        return "\n".join(converse_parts).strip()

    # Handle InvokeModel native Anthropic JSON response shape
    invoke_parts = [
        block["text"]
        for block in response_payload.get("content", [])
        if isinstance(block, dict) and block.get("type") == "text" and "text" in block
    ]
    return "\n".join(invoke_parts).strip()


def call_llm(
    prompt: str,
    *,
    provider: str = "bedrock",
    model: str | None = None,
    system_prompt: str | None = None,
    max_tokens: int = 1024,
    region: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    use_converse: bool = False,
) -> str:
    """Single helper to call either AWS Bedrock Claude or an OpenAI-compatible model."""
    normalized = (provider or "bedrock").strip().lower()
    client = get_llm_client(
        normalized,
        region=region,
        api_key=api_key,
        base_url=base_url,
    )

    if normalized in ("bedrock", "claude", "aws"):
        model_id = model or DEFAULT_BEDROCK_CLAUDE_MODEL
        if use_converse:
            kwargs: dict[str, Any] = {
                "modelId": model_id,
                "messages": [{"role": "user", "content": [{"text": prompt}]}],
                "inferenceConfig": {"maxTokens": max_tokens},
            }
            if system_prompt:
                kwargs["system"] = [{"text": system_prompt}]
            resp = client.converse(**kwargs)
            return _extract_bedrock_text(resp)

        body: dict[str, Any] = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt

        resp = client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(body),
        )
        payload = json.loads(resp["body"].read())
        return _extract_bedrock_text(payload)

    if normalized in ("openai", "openai_compatible"):
        openai_model = model or DEFAULT_OPENAI_MODEL
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            completion = client.chat.completions.create(
                model=openai_model,
                messages=messages,
                max_completion_tokens=max_tokens,
            )
        except Exception:
            completion = client.chat.completions.create(
                model=openai_model,
                messages=messages,
                max_tokens=max_tokens,
            )
        return (completion.choices[0].message.content or "").strip()

    raise ValueError(f"Unsupported LLM provider: '{provider}'.")