import json
import os
import re
from math import sqrt
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Integer, String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from insurance_common.app_factory import build_app
from insurance_common.auth import CurrentUser, optional_user, require_service_token
from insurance_common.db import get_db


class Base(DeclarativeBase):
    pass


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    text: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


STATIC_DOCS = [
    ("faq:coverage", "Coverage", "An insurance plan may show a deductible, out-of-pocket maximum, coinsurance percentage, primary-care copay, and a list of included benefits. In this demo, all prices and coverage details are illustrative synthetic data."),
    ("faq:deductible", "Coverage", "A deductible is the amount listed for cost-sharing before the plan's illustrative coverage terms apply. Lower deductibles may be paired with higher monthly prices."),
    ("faq:quote", "Quotes", "An illustrative quote uses a plan, age band, coverage type, and region. The Quote service calculates the price using the plan base monthly rate and configured age, coverage, and region factors."),
    ("faq:application", "Applications", "A client submits an application from a valid, unexpired quote. Staff can then start review, request synthetic information, or record an explicit demo approval or decline."),
    ("faq:payment", "Payments", "A demo payment is simulated and never charges a card or real account. Policy issuance occurs only after a successful sandbox payment and an approved demo application."),
    ("faq:claim", "Claims", "A claim must use an active, owned demo policy and be within the policy period. Staff update claim status manually; there is no automated claims adjudication."),
    ("faq:status", "Applications", "Application statuses are SUBMITTED, UNDER_REVIEW, INFO_REQUESTED, APPROVED, DECLINED, or ISSUED."),
]


class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=100)


class Citation(BaseModel):
    source: str
    category: str
    text: str
    source_url: str | None = None


class ChatOut(BaseModel):
    answer: str
    citations: list[Citation]
    mode: str
    disclaimer: str = "Synthetic demo data only. This assistant is advisory and does not make insurance decisions."


WORD_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def vector(text: str) -> dict[str, float]:
    counts: dict[str, float] = {}
    for word in tokens(text):
        counts[word] = counts.get(word, 0) + 1
    length = sqrt(sum(value * value for value in counts.values()))
    return {word: value / length for word, value in counts.items()} if length else {}


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    smaller = left if len(left) < len(right) else right
    larger = right if smaller is left else left
    return sum(value * larger.get(word, 0.0) for word, value in smaller.items())


def public_service_url(service: str) -> str:
    ports = {"identity": 8001, "catalog": 8002, "quote": 8003, "application": 8004,
             "underwriting": 8005, "payment": 8006, "policy": 8007, "claims": 8008}
    return os.getenv(f"{service.upper()}_SERVICE_URL", f"http://127.0.0.1:{ports[service]}")


def get_json(service: str, path: str, authorization: str | None = None) -> list | dict | None:
    headers = {"Authorization": authorization} if authorization else {}
    try:
        with httpx.Client(base_url=public_service_url(service), timeout=5.0) as client:
            response = client.get(path, headers=headers)
            if response.status_code == 200:
                return response.json()
    except httpx.HTTPError:
        pass
    return None


def seed(db: Session) -> None:
    if db.scalar(select(DocumentChunk).limit(1)) is None:
        for source_id, category, text in STATIC_DOCS:
            db.add(DocumentChunk(source_id=source_id, category=category, text=text, metadata_json={"scope": "public"}))
        db.commit()
    try:
        reindex_blob_documents(db)
    except Exception:
        pass


def chunk_text(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= size:
        return [normalized] if normalized else []
    chunks = []
    start = 0
    while start < len(normalized):
        chunks.append(normalized[start:start + size])
        start += size - overlap
    return chunks


def extract_blob_text(name: str, data: bytes) -> str:
    lower = name.lower()
    if lower.endswith(".pdf"):
        try:
            from io import BytesIO
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            return ""
    if lower.endswith(".html") or lower.endswith(".htm"):
        return re.sub(r"<[^>]+>", " ", data.decode("utf-8", errors="replace"))
    if lower.endswith((".txt", ".md", ".json", ".csv", ".xml")):
        return data.decode("utf-8", errors="replace")
    return ""


def blob_container_client():
    from azure.storage.blob import BlobServiceClient, ContainerClient

    sas_url = os.getenv("AZURE_STORAGE_SAS_URL", "").strip()
    if sas_url:
        return ContainerClient.from_container_url(sas_url)

    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    if connection_string:
        return BlobServiceClient.from_connection_string(connection_string).get_container_client(
            os.getenv("AZURE_STORAGE_CONTAINER", "")
        )

    account_url = os.getenv("AZURE_STORAGE_ACCOUNT_URL", "").strip()
    container = os.getenv("AZURE_STORAGE_CONTAINER", "").strip()
    if not account_url or not container:
        return None

    auth = os.getenv("AZURE_STORAGE_AUTH", "managed_identity").lower()
    if auth in ("key", "account_key") and os.getenv("AZURE_STORAGE_ACCOUNT_KEY", "").strip():
        credential = os.getenv("AZURE_STORAGE_ACCOUNT_KEY", "").strip()
    elif auth in ("sas", "container_sas"):
        credential = os.getenv("AZURE_STORAGE_SAS_URL", "").strip()
    else:
        try:
            from azure.identity import DefaultAzureCredential
            credential = DefaultAzureCredential()
        except Exception:
            credential = None
    if credential is None:
        return None
    return BlobServiceClient(account_url=account_url, credential=credential).get_container_client(container)


def reindex_blob_documents(db: Session) -> int:
    container = blob_container_client()
    if container is None:
        return 0

    indexed = 0
    for blob in container.list_blobs():
        if blob.name.endswith("/") or not blob.name.lower().endswith((".txt", ".md", ".json", ".csv", ".xml", ".html", ".htm", ".pdf")):
            continue
        blob_client = container.get_blob_client(blob.name)
        data = blob_client.download_blob().readall()
        text = extract_blob_text(blob.name, data)
        if not text:
            continue

        db.query(DocumentChunk).filter(DocumentChunk.source_id.like(f"blob:{blob.name}:chunk:%")).delete(synchronize_session=False)
        source_url = getattr(blob_client, "url", None)
        for index, chunk in enumerate(chunk_text(text)):
            db.add(DocumentChunk(
                source_id=f"blob:{blob.name}:chunk:{index + 1}",
                category="Blob document",
                text=chunk,
                metadata_json={"source_url": source_url, "blob_name": blob.name, "scope": "public"},
            ))
        indexed += 1
    db.commit()
    return indexed


def build_live_docs(user: CurrentUser | None, authorization: str | None) -> list[dict]:
    docs: list[dict] = []
    plans = get_json("catalog", "/api/v1/plans", authorization)
    if isinstance(plans, list):
        for plan in plans:
            docs.append({
                "source": f"catalog:plan:{plan.get('code')}",
                "category": "Plans",
                "text": (
                    f"{plan.get('name')} is a {plan.get('tier')} plan. {plan.get('summary')} "
                    f"Base monthly rate: ${plan.get('base_monthly_rate')} illustrative. "
                    f"Deductible: ${plan.get('deductible')}. "
                    f"Out-of-pocket maximum: ${plan.get('out_of_pocket_max')}. "
                    f"Coinsurance: {plan.get('coinsurance_pct')}%. "
                    f"Primary-care copay: ${plan.get('primary_care_copay')}. "
                    f"Benefits: {', '.join(plan.get('benefits') or [])}."
                ),
            })

    if not user:
        return docs

    if user.role in ("client", "agent", "admin"):
        applications = get_json("application", "/api/v1/applications", authorization)
        if isinstance(applications, list):
            for app in applications:
                docs.append({
                    "source": f"application:{app.get('id')}",
                    "category": "Applications",
                    "text": (
                        f"Application {app.get('id')} for {app.get('plan_name')} is {app.get('status')}. "
                        f"Coverage: {app.get('coverage')}. Region: {app.get('region')}. "
                        f"Illustrative monthly premium: ${app.get('monthly_premium')}."
                    ),
                })

        policies = get_json("policy", "/api/v1/policies", authorization)
        if isinstance(policies, list):
            for policy in policies:
                docs.append({
                    "source": f"policy:{policy.get('policy_number')}",
                    "category": "Policies",
                    "text": (
                        f"Policy {policy.get('policy_number')} is for {policy.get('plan_name')}, "
                        f"with status {policy.get('status')} and coverage {policy.get('coverage')}."
                    ),
                })

        claims = get_json("claims", "/api/v1/claims", authorization)
        if isinstance(claims, list):
            for claim in claims:
                docs.append({
                    "source": f"claim:{claim.get('claim_number')}",
                    "category": "Claims",
                    "text": (
                        f"Claim {claim.get('claim_number')} is {claim.get('status')}. "
                        f"Provider: {claim.get('provider_name')}. "
                        f"Service date: {claim.get('service_date')}. "
                        f"Description: {claim.get('description')}. "
                        f"Claimed amount: ${claim.get('amount_claimed')}."
                    ),
                })
    return docs


def fallback_answer(query: str, matches: list[dict]) -> str:
    if not matches:
        return "I could not find enough information in the available synthetic insurance documents to answer that."
    excerpts = [match["text"].rstrip(".") + "." for match in matches[:3]]
    return "Based on the available demo records: " + " ".join(excerpts)


async def generate_answer(query: str, matches: list[dict]) -> tuple[str, str]:
    endpoint = os.getenv("FOUNDRY_ENDPOINT", os.getenv("OPENAI_API_BASE", "")).strip().rstrip("/")
    api_key = os.getenv("FOUNDRY_API_KEY", os.getenv("OPENAI_API_KEY", "")).strip()
    deployment = os.getenv("FOUNDRY_DEPLOYMENT", os.getenv("RAG_MODEL", "gpt-4.1-nano")).strip()
    model = os.getenv("FOUNDRY_MODEL", deployment).strip()
    api_version = os.getenv("FOUNDRY_API_VERSION", "2024-10-21").strip()
    if not endpoint:
        return fallback_answer(query, matches), "retrieval"

    context = "\n\n".join(f"[{m['source']}] {m['text']}" for m in matches)
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": (
                "You are the Harbor Health demo insurance assistant. Answer only from the supplied context. "
                "The data is synthetic. Never calculate authoritative premiums or make underwriting, payment, "
                "policy, or claims decisions. Cite sources as [source]. Say when the context is insufficient."
            )},
            {"role": "user", "content": f"Question: {query}\n\nContext:\n{context}"},
        ],
    }

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["api-key"] = api_key
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        try:
            from azure.identity import DefaultAzureCredential
            token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token
            headers["Authorization"] = f"Bearer {token}"
        except Exception:
            return fallback_answer(query, matches), "retrieval"

    urls = [
        f"{endpoint}/openai/v1/chat/completions",
        f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={api_version}",
        f"{endpoint}/chat/completions",
    ]
    async with httpx.AsyncClient(timeout=30.0) as client:
        for url in urls:
            try:
                response = await client.post(url, headers=headers, json=payload)
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                result = response.json()
                choices = result.get("choices")
                if choices:
                    content = choices[0].get("message", {}).get("content")
                    if content:
                        return content.strip(), "retrieval-plus-foundry"
                content = result.get("output_text")
                if content:
                    return content.strip(), "retrieval-plus-foundry"
            except (httpx.HTTPError, json.JSONDecodeError):
                continue
    return fallback_answer(query, matches), "retrieval-foundry-fallback"


router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


@router.post("/chat", response_model=ChatOut)
async def chat(
    body: ChatIn,
    request: Request,
    user: CurrentUser | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    authorization = request.headers.get("Authorization")
    docs = []
    for row in db.scalars(select(DocumentChunk)):
        docs.append({
            "source": row.source_id,
            "category": row.category,
            "text": row.text,
            "source_url": (row.metadata_json or {}).get("source_url"),
        })
    docs.extend(build_live_docs(user, authorization))

    query_vector = vector(body.message)
    ranked = sorted(
        docs,
        key=lambda doc: cosine(query_vector, vector(doc["text"])),
        reverse=True,
    )
    matches = [doc for doc in ranked if cosine(query_vector, vector(doc["text"])) > 0][:5]
    if not matches:
        matches = ranked[:3]

    answer, mode = await generate_answer(body.message, matches)
    citations = [
        Citation(
            source=m["source"],
            category=m["category"],
            text=m["text"][:500],
            source_url=m.get("source_url"),
        )
        for m in matches[:5]
    ]
    return ChatOut(answer=answer, citations=citations, mode=mode)


@router.get("/health")
def assistant_health():
    if os.getenv("FOUNDRY_API_KEY") or os.getenv("FOUNDRY_ENDPOINT") or os.getenv("OPENAI_API_KEY"):
        return {"status": "ok", "mode": "retrieval-plus-foundry"}
    return {"status": "ok", "mode": "retrieval-only"}


@router.post("/reindex", dependencies=[Depends(require_service_token)])
def reindex(request: Request, db: Session = Depends(get_db)):
    try:
        indexed = reindex_blob_documents(db)
    except Exception as exc:
        if exc.__class__.__name__ == "ResourceNotFoundError":
            raise HTTPException(
                422,
                "The Azure Blob container configured in AZURE_STORAGE_CONTAINER does not exist. "
                "Create the container or verify its exact lowercase name.",
            )
        raise HTTPException(502, "Could not connect to Azure Blob Storage") from exc
    return {"status": "ok", "blob_files_indexed": indexed}


def create_app(database_url: str | None = None):
    return build_app("knowledge", Base, [router], database_url, seed)


app = create_app()
