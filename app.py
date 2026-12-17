from pathlib import Path
from functools import lru_cache

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

import accounts
from algorithms import FlightAlgorithms
from binary_search import analyze_thresholds
from bootstrap_service import bootstrap_ci
from lsh import FlightLSHIndex, make_profiles
from anomalies import detect_anomalies
from flight_repository import FlightRepository
from route_analysis import DAY_NAMES, FlightGraph, analyze_route, rank_airlines, worst_routes

BASE = Path(__file__).resolve().parent
app = FastAPI(title="Flight Analytics")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
repo = FlightRepository()
graph = FlightGraph(repo)
algorithms = FlightAlgorithms(repo.df)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {})


@app.post("/login", response_class=HTMLResponse)
def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    if accounts.check_credentials(username, password):
        token = accounts.create_session(username)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("session_id", token, httponly=True, samesite="lax")
        return response
    return templates.TemplateResponse(request, "login.html", {"message": "Неверное имя или пароль"})


@app.post("/logout")
def logout(request: Request):
    accounts.delete_session(request)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("session_id")
    return response


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    user = accounts.get_current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    data = {
        "user": user,                       # имя пользователя
        "overview": repo.overview(),        # общая статистика (сколько всего рейсов и т.д.)
        "airlines": repo.airline_stats(),   # статистика по авиакомпаниям (задержки, рейтинг)
        "weather": repo.delay_by_weather(), # сколько задержек было из-за погоды
        "reasons": repo.delay_by_reason(),  # причины задержек (технические, экипаж и т.д.)
        "worst": worst_routes(repo),        # список самых проблемных маршрутов
    }
    return templates.TemplateResponse(request, "dashboard.html", data)


@app.get("/route", response_class=HTMLResponse)
def route_page(request: Request):
    user = accounts.get_current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    data = {"user": user, "airports": repo.airports(), "days": DAY_NAMES}
    return templates.TemplateResponse(request, "route.html", data)


@app.post("/route", response_class=HTMLResponse)
def route_submit(request: Request, origin: str = Form(...), destination: str = Form(...)):
    user = accounts.get_current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    stats = analyze_route(repo, origin, destination)
    data = {
        "user": user,
        "airports": repo.airports(),
        "days": DAY_NAMES,
        "origin": origin,
        "destination": destination,
        "stats": stats,
        "ranking": rank_airlines(repo, origin, destination),
    }
    if stats is None:
        data["message"] = "Для этого маршрута нет данных"
    return templates.TemplateResponse(request, "route.html", data)


@app.post("/path", response_class=HTMLResponse)
def path_submit(
    request: Request,
    origin: str = Form(...),
    destination: str = Form(...),
    day: int = Form(...),
    time: str = Form(...),
):
    user = accounts.get_current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    try:
        hours, minutes = map(int, time.split(":"))
        if not (0 <= day <= 6 and 0 <= hours <= 23 and 0 <= minutes <= 59):
            raise ValueError
    except ValueError:
        return templates.TemplateResponse(request, "route.html", {"user": user, "airports": repo.airports(), "days": DAY_NAMES, "message": "Укажите корректные день и время."}, status_code=400)
    start_time = day * 1440 + hours * 60 + minutes

    path = graph.find_path(origin, destination, start_time)
    data = {
        "user": user,
        "airports": repo.airports(),
        "days": DAY_NAMES,
        "origin": origin,
        "destination": destination,
        "path": path,
    }
    if path is None:
        data["message"] = "Путь не найден"
    return templates.TemplateResponse(request, "route.html", data)

def lab(request, template_name, **context):
    user = accounts.get_current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request, template_name, {"user": user, **context})


def login_required(request):
    return accounts.get_current_user(request) is not None


@app.get("/flights", response_class=HTMLResponse)
def flights(request: Request, flight_id: str = "", page: int = 1, benchmark: bool = False):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    page_size = 20
    pages = (len(repo.df) + page_size - 1) // page_size
    page = max(1, min(page, pages))
    columns = ["Flight_ID", "Airline", "Origin_Airport", "Destination_Airport", "Flight_Duration_Min"]
    rows = repo.df.iloc[(page-1)*page_size:page*page_size][columns].to_dict("records")
    record = algorithms.find(flight_id) if flight_id.strip() else None
    message = "Рейс не найден." if flight_id.strip() and record is None else None
    return lab(request, "flights.html", rows=rows, page=page, pages=pages, flight_id=flight_id,
               record=record, message=message, benchmark=algorithms.hash_benchmark() if benchmark else None,
               n=len(repo.df), build_ms=algorithms.hash_build_ms)


@app.get("/segment", response_class=HTMLResponse)
def segment(request: Request, left: int = 1, right: int = 100, run: bool = False,
            benchmark: bool = False):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    result, message = None, None
    right = min(right, len(repo.df)) if not run else right
    try:
        if run:
            result = algorithms.range_query(left, right)
    except ValueError as exc:
        message = str(exc)
    return lab(request, "segment.html", n=len(repo.df), left=left, right=right, result=result,
               message=message, build_ms=algorithms.segment_build_ms,
               benchmark=algorithms.segment_benchmark() if benchmark else None)


@app.post("/segment/update", response_class=HTMLResponse)
def update_duration(request: Request, flight_id: str = Form(...), duration: int = Form(...)):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    try:
        updated = algorithms.update(flight_id, duration)
        return lab(request, "segment.html", n=len(repo.df), left=updated["position"], right=updated["position"],
                   updated=updated, result=algorithms.range_query(updated["position"], updated["position"]),
                   build_ms=algorithms.segment_build_ms)
    except ValueError as exc:
        return lab(request, "segment.html", n=len(repo.df), left=1, right=min(100, len(repo.df)),
                   message=str(exc), build_ms=algorithms.segment_build_ms)


@app.post("/segment/reset")
def reset_duration(request: Request):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    algorithms.reset()
    return RedirectResponse("/segment", status_code=303)


@app.get("/thresholds", response_class=HTMLResponse)
def thresholds(request: Request):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    return lab(request, "thresholds.html", results=analyze_thresholds(repo.df))


@app.get("/bootstrap", response_class=HTMLResponse)
def bootstrap_page(request: Request, airline: str = "", repeats: int = 1000,
                   stat: str = "mean", run: bool = False):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    airlines = sorted(repo.df["Airline"].unique())
    result, message = None, None
    if run:
        try:
            if airline and airline not in airlines:
                raise ValueError("Авиакомпания не найдена.")
            df = repo.df[repo.df["Airline"] == airline] if airline else repo.df
            result = bootstrap_ci(df["Flight_Duration_Min"], repeats, stat)
        except ValueError as exc:
            message = str(exc)
    return lab(request, "bootstrap.html", airlines=airlines, airline=airline, repeats=repeats,
               stat=stat, result=result, message=message)


@lru_cache(maxsize=2)
def profiles(mode):
    return make_profiles(repo.df, mode)


@lru_cache(maxsize=2)
def lsh_index(mode, num_perm, width):
    return FlightLSHIndex(profiles(mode), num_perm, width)


@app.get("/similar", response_class=HTMLResponse)
def similar_page(request: Request, mode: str = "number", name: str = "",
                 num_perm: int = 128, width: int = 4, run: bool = False):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    result, message = None, None
    try:
        available = profiles(mode)
        if run:
            if not name.strip():
                raise ValueError("Введите номер рейса или название авиакомпании.")
            result = lsh_index(mode, num_perm, width).similar(name.strip())
    except ValueError as exc:
        message = str(exc)
        available = {}
    return lab(request, "similar.html", mode=mode, name=name, num_perm=num_perm, width=width,
               examples=list(available)[:8], airlines=sorted(profiles("airline")), result=result,
               message=message)


@app.get("/anomalies", response_class=HTMLResponse)
def anomalies_page(request: Request, trees: int = 100, samples: int = 256,
                   contamination: float = 0.01, top: int = 10, run: bool = False):
    if not login_required(request):
        return RedirectResponse("/login", status_code=303)
    result, message = None, None
    if run:
        try:
            if not 1 <= top <= 50:
                raise ValueError("Выберите от 1 до 50 рейсов.")
            result = detect_anomalies(repo.df, trees, samples, contamination, top)
        except ValueError as exc:
            message = str(exc)
    return lab(request, "anomalies.html", trees=trees, samples=samples,
               contamination=contamination, top=top, result=result, message=message)
