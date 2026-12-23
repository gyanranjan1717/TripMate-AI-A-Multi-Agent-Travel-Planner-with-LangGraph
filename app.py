from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import traceback
import uvicorn

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from backend import run_travel_agent, stream_travel_agent

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="TripMate AI",
    description="LangGraph Multi-Agent Travel Planner with FastAPI Frontend",
    version="1.0.0"
)


app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)


templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)



class TravelRequest(BaseModel):
    message: str
    thread_id: str | None = None


class ExportIcsRequest(BaseModel):
    title: str = "TripMate AI Itinerary"
    start_date: str | None = None  # YYYY-MM-DD
    itinerary: str


def build_ics_calendar(title: str, itinerary: str, start_date: str | None = None) -> str:
    """Build a minimal RFC 5545 .ics calendar event from an itinerary."""
    if start_date:
        dt_start = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    else:
        dt_start = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    dt_end = dt_start + timedelta(days=1)
    escaped_desc = itinerary.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")
    escaped_title = title.replace(",", "\\,").replace(";", "\\;")
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    return "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//TripMate AI//Travel Planner//EN",
        "BEGIN:VEVENT",
        f"UID:tripmate-{now_stamp}@tripmate.local",
        f"DTSTAMP:{now_stamp}",
        f"DTSTART;VALUE=DATE:{dt_start.strftime('%Y%m%d')}",
        f"DTEND;VALUE=DATE:{dt_end.strftime('%Y%m%d')}",
        f"SUMMARY:{escaped_title}",
        f"DESCRIPTION:{escaped_desc}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ])


class ExportRequest(BaseModel):
    title: str = "TripMate AI Itinerary"
    content: str



@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={}
    )


@app.post("/api/travel")
async def travel_planner(request_data: TravelRequest):
    try:
        user_message = request_data.message.strip()

        if not user_message:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Message cannot be empty."
                }
            )

        result = run_travel_agent(
            user_input=user_message,
            thread_id=request_data.thread_id
        )

        return JSONResponse(
            content={
                "success": True,
                "thread_id": result["thread_id"],
                "answer": result["answer"],
                "flight_results": result["flight_results"],
                "hotel_results": result["hotel_results"],
                "itinerary": result["itinerary"],
                "llm_calls": result["llm_calls"],
            }
        )

    except Exception as e:
        print("ERROR:", e)
        traceback.print_exc()

        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": str(e)
            }
        )


@app.post("/api/travel/stream")
async def travel_planner_stream(request_data: TravelRequest):
    user_message = request_data.message.strip()
    if not user_message:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Message cannot be empty."},
        )

    def event_generator():
        try:
            for event in stream_travel_agent(
                user_input=user_message,
                thread_id=request_data.thread_id,
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'event': 'error', 'error': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/travel/export/ics")
async def export_itinerary_ics(payload: ExportIcsRequest):
    if not payload.itinerary.strip():
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Itinerary cannot be empty."},
        )
    try:
        ics_content = build_ics_calendar(
            title=payload.title.strip() or "TripMate AI Itinerary",
            itinerary=payload.itinerary,
            start_date=payload.start_date,
        )
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "start_date must be YYYY-MM-DD."},
        )

    return Response(
        content=ics_content,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="tripmate-itinerary.ics"'},
    )


@app.post("/api/travel/stream")
async def travel_planner_stream(request_data: TravelRequest):
    user_message = request_data.message.strip()
    if not user_message:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Message cannot be empty."},
        )

    def event_generator():
        try:
            for item in stream_travel_agent(
                user_input=user_message,
                thread_id=request_data.thread_id,
            ):
                yield f"event: {item['event']}\ndata: {json.dumps(item)}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'success': False, 'error': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/travel/export")
async def export_itinerary(request_data: ExportRequest):
    markdown = f"# {request_data.title.strip() or 'TripMate AI Itinerary'}\n\n{request_data.content.strip()}\n"
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="itinerary.md"'},
    )



@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "message": "AI Travel Planner API is running"
    }


@app.get("/favicon.ico")
async def favicon():
    return JSONResponse(content={})



if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )