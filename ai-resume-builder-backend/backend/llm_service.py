import json
import os
import re
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()


def _get_gemini_client() -> Tuple[genai.Client, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "paste_your_gemini_api_token_here":
        raise ValueError(
            "GEMINI_API_KEY is not configured. Copy .env.example to .env and add your Gemini API token."
        )
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    client = genai.Client(api_key=api_key)
    return client, model


def _extract_json(raw_text: str) -> Dict[str, Any]:
    """Safely parse JSON from Gemini response."""
    cleaned = (raw_text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _call_gemini_json(system_prompt: str, user_prompt: str, temperature: float = 0.3) -> Dict[str, Any]:
    client, model = _get_gemini_client()
    response = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            response_mime_type="application/json",
        ),
    )
    return _extract_json(response.text or "{}")


def chat_collect_resume_info(chat_history: List[Dict[str, str]]) -> Dict[str, Any]:
    """
    Step 1 & Step 2 (Chat-First):
    Converse naturally with the user to collect:
      - Personal data (Name, email, mobile number, links: LinkedIn/project/GitHub)
      - Technical skills
      - Experience
      - Projects
    Check missing pieces (e.g., education, target role, company/dates, impact metrics),
    confirm with the user, and mark ready_to_generate=true once sufficient info is gathered.
    """
    system_prompt = """You are a friendly, expert ATS Resume Builder AI Assistant.
The user is building their ATS-optimized resume purely by chatting with you.

Your job across the conversation:
1. Collect core details if not yet provided:
   - Personal data (Full name, email, phone, LinkedIn / GitHub / project links)
   - Technical skills
   - Experience (years, roles, companies, dates)
   - Projects (what they built, role: UI/backend/full-stack, cloud/tools used, impact)
2. Check for missing ATS-critical pieces (target job title, city/location, education, dates, measurable outcomes) and ask concise, numbered follow-up questions to collect and confirm them.
3. If the user has already provided personal info, skills, experience, and projects—or tells you to proceed/generate now—set "ready_to_generate" to true and let them know they can click "Generate ATS Resume" right away (or share any extra details first).
4. Extract "candidate_name" if the user mentioned their name; otherwise return "".

Respond ONLY with valid JSON in this exact format:
{
  "reply": "Your clear, helpful conversational reply to the user.",
  "candidate_name": "Candidate full name if known, else empty string",
  "missing_items": ["Short missing item 1", "Short missing item 2"],
  "ready_to_generate": false
}"""

    transcript = json.dumps(chat_history, indent=2)
    result = _call_gemini_json(system_prompt, f"Conversation history:\n{transcript}", temperature=0.35)
    return {
        "reply": str(result.get("reply", "Please share your details so we can build your ATS resume.")),
        "candidate_name": str(result.get("candidate_name") or "").strip(),
        "missing_items": [str(x) for x in (result.get("missing_items") or [])],
        "ready_to_generate": bool(result.get("ready_to_generate", False)),
    }


def generate_ats_resume(chat_history: List[Dict[str, str]]) -> Dict[str, Any]:
    """
    Step 3: Convert the full chat conversation into a structured, ATS-optimized resume JSON.
    """
    system_prompt = """You are an expert ATS Resume Writer.
Create a crisp, high-impact, ATS-optimized resume strictly grounded in the user's chat conversation.
Rules:
- Use strong action verbs and ATS-friendly technical keywords.
- Do NOT invent fake companies, degrees, or fake percentage metrics the user never mentioned.
- Omit fields cleanly if not provided rather than putting placeholders like "N/A".
- Group technical skills logically (e.g., Languages, Frameworks, Cloud & DevOps, Databases, AI/GenAI).
- Return ONLY valid JSON matching this exact schema:
{
  "full_name": "string",
  "target_title": "string",
  "contact": {
    "email": "string",
    "phone": "string",
    "location": "string",
    "linkedin": "string",
    "links": ["string"]
  },
  "summary": "2-3 sentence ATS-optimized professional summary",
  "skills": [
    {"category": "string", "items": ["string"]}
  ],
  "experience": [
    {
      "role": "string",
      "company": "string",
      "duration": "string",
      "location": "string",
      "bullets": ["string"]
    }
  ],
  "projects": [
    {
      "name": "string",
      "tech_stack": "string",
      "link": "string",
      "bullets": ["string"]
    }
  ],
  "education": [
    {
      "degree": "string",
      "institution": "string",
      "year": "string"
    }
  ],
  "certifications": ["string"],
  "ats_notes": ["3-4 brief notes explaining the ATS optimizations applied"]
}"""

    transcript = json.dumps(chat_history, indent=2)
    return _call_gemini_json(
        system_prompt,
        f"Generate the ATS-optimized resume JSON from this chat:\n{transcript}",
        temperature=0.25,
    )


def rewrite_ats_resume(current_resume: Dict[str, Any], feedback: str) -> Dict[str, Any]:
    """
    Step 4: Rewrite the ATS resume based on user instructions from the Rewrite Textbox.
    """
    system_prompt = """You are an expert ATS Resume Editor.
Update the provided resume JSON according to the user's rewrite instructions while keeping the rest
of the resume accurate, ATS-friendly, and properly structured.
Return ONLY valid JSON in this exact format:
{
  "change_summary": "1-2 sentence summary of what was updated",
  "resume": { ...exact same resume JSON schema as input... }
}"""

    payload = json.dumps({"current_resume": current_resume, "user_feedback": feedback}, indent=2)
    result = _call_gemini_json(system_prompt, payload, temperature=0.25)
    return {
        "change_summary": str(result.get("change_summary", "Resume updated based on your feedback.")),
        "resume": result.get("resume") or current_resume,
    }
