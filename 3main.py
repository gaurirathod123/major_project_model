from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import google.generativeai as genai
from fpdf import FPDF
import requests
from bs4 import BeautifulSoup
import os

# === CONFIG ===
genai.configure(api_key="AIzaSyATSbdXuZL_HnF2K16D1JP7SqytXTwgvgM")  # Replace with your Gemini API Key
model = genai.GenerativeModel("gemini-2.0-flash")

INDIAN_KANOON_TOKEN = "7e9ee726df246c94ed0a3864c9e95c7eb471369d"
INDIAN_KANOON_SEARCH_URL = "https://www.indiankanoon.org/search/"

# FastAPI app setup
app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

conversation_data = []
completed = False


def search_similar_cases(summary):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Authorization": f"Token {INDIAN_KANOON_TOKEN}"
    }
    params = {
        "formInput": summary,
        "doctypes": "judgments"
    }
    response = requests.get(INDIAN_KANOON_SEARCH_URL, params=params, headers=headers)
    soup = BeautifulSoup(response.content, 'html.parser')

    cases = []
    for result in soup.select(".result_title")[:3]:
        title = result.get_text(strip=True)
        link = "https://www.indiankanoon.org" + result.find("a")["href"]
        cases.append(f"{title} - {link}")
    return cases


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "conversation": conversation_data,
        "pdf_available": completed
    })


@app.post("/chat", response_class=HTMLResponse)
async def chat(request: Request, message: str = Form(...)):
    global conversation_data, completed
    conversation_data.append({"user": message})

    if completed:
        conversation_data.append({"bot": "Summary already complete. Please download the PDF or start a new session."})
        return templates.TemplateResponse("index.html", {
            "request": request,
            "conversation": conversation_data,
            "pdf_available": True
        })

    prompt = f"""
You are a legal assistant helping someone describe a legal incident.

Your task:
1. Ask ONLY ONE relevant follow-up question at a time.
2. Use the context so far to decide the most important missing fact or evidence.
3. Repeat this until you say: 'I have everything I need to prepare your report.'

Conversation so far:
{conversation_data}

User just said: \"{message}\"
Respond with ONE clear follow-up question only.
"""
    reply = model.generate_content(prompt).text.strip()
    conversation_data.append({"bot": reply})

    if "I have everything I need to prepare your report." in reply:
        prompt = f"Summarize this conversation legally and identify the relevant IPC sections if any:\n{conversation_data}"
        summary = model.generate_content(prompt).text.strip()

        ipc_prompt = f"Based on this case: {summary}, list 3 to 5 relevant Indian Penal Code sections only by number and title."
        ipc_results = model.generate_content(ipc_prompt).text.strip().split("\n")

        similar_cases = search_similar_cases(summary)

        evidence_prompt = f"From this summary: {summary}, and given similar past cases: {similar_cases}, what type of evidence was useful in those cases? List the evidence types."
        evidence_suggestions = model.generate_content(evidence_prompt).text.strip().split("\n")

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.multi_cell(0, 10, "Incident Summary:\n")
        for line in summary.split("\n"):
            pdf.multi_cell(0, 10, line)

        if ipc_results:
            pdf.multi_cell(0, 10, "\nRelevant IPC Sections Suggested:\n")
            for sec in ipc_results:
                pdf.multi_cell(0, 10, sec)

        if similar_cases:
            pdf.multi_cell(0, 10, "\nSimilar Past Cases:\n")
            for case in similar_cases:
                pdf.multi_cell(0, 10, case)

        if evidence_suggestions:
            pdf.multi_cell(0, 10, "\nSuggested Evidence Based on Past Cases:\n")
            for evidence in evidence_suggestions:
                pdf.multi_cell(0, 10, evidence)

        pdf_path = "incident_summary.pdf"
        pdf.output(pdf_path)

        completed = True
        conversation_data.append({"bot": "Summary complete. Click below to download the legal PDF report."})

        return templates.TemplateResponse("index.html", {
            "request": request,
            "conversation": conversation_data,
            "pdf_available": True
        })

    return templates.TemplateResponse("index.html", {
        "request": request,
        "conversation": conversation_data,
        "pdf_available": False
    })


@app.get("/download")
async def download_pdf():
    return FileResponse("incident_summary.pdf", filename="incident_summary.pdf", media_type="application/pdf")
