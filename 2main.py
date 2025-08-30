from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import google.generativeai as genai
from fpdf import FPDF
import os

# === CONFIG ===
genai.configure(api_key="AIzaSyATSbdXuZL_HnF2K16D1JP7SqytXTwgvgM")
model = genai.GenerativeModel("gemini-2.0-flash")

# FastAPI app setup
app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

conversation_data = []

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "conversation": conversation_data,
        "pdf_available": False
    })

@app.post("/chat", response_class=HTMLResponse)
async def chat(request: Request, message: str = Form(...)):
    global conversation_data
    conversation_data.append({"user": message})

    if len(conversation_data) < 6:
        prompt = f"""
User said: \"{message}\"
Conversation so far: {conversation_data}
You are a legal assistant. Ask one smart follow-up question to understand this incident better.
"""
        reply = model.generate_content(prompt).text.strip()
        conversation_data.append({"bot": reply})
        return templates.TemplateResponse("index.html", {
            "request": request,
            "conversation": conversation_data,
            "pdf_available": False
        })

    else:
        prompt = f"""Summarize this conversation legally and identify the relevant IPC sections if any:
{conversation_data}"""
        summary = model.generate_content(prompt).text.strip()

        ipc_prompt = f"""Based on this case: {summary}, list 3 to 5 relevant Indian Penal Code sections only by number and title."""
        ipc_results = model.generate_content(ipc_prompt).text.strip().split("\n")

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

        pdf_path = "incident_summary.pdf"
        pdf.output(pdf_path)

        conversation_data.append({"bot": "Summary complete. Click below to download the legal PDF report."})
        return templates.TemplateResponse("index.html", {
            "request": request,
            "conversation": conversation_data,
            "pdf_available": True
        })

@app.get("/download")
async def download_pdf():
    return FileResponse("incident_summary.pdf", filename="incident_summary.pdf", media_type="application/pdf")
