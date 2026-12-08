from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .database import SessionLocal
from .models import Category, Item


BASE_DIR = Path(__file__).resolve().parent
PRIORITIES = {
    "high": "Высокий",
    "medium": "Средний",
    "low": "Низкий",
}

app = FastAPI(title="Mini-Wishlist", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def go(path: str, message: str | None = None, error: str | None = None):
    if message:
        path += ("&" if "?" in path else "?") + "message=" + quote(message)
    if error:
        path += ("&" if "?" in path else "?") + "error=" + quote(error)
    return RedirectResponse(path, status_code=303)


def parse_optional_price(raw: str) -> Decimal | None:
    if not raw.strip():
        return None
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError("Цена должна быть числом") from exc
    if value < 0:
        raise ValueError("Цена не может быть отрицательной")
    return value.quantize(Decimal("0.01"))


def parse_quantity(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("Количество должно быть целым числом") from exc
    if value < 1:
        raise ValueError("Количество должно быть не меньше 1")
    return value


def parse_url(raw: str) -> str | None:
    value = raw.strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Ссылка должна начинаться с http:// или https://")
    return value


def parse_category(raw: str, db: Session) -> int | None:
    if not raw.strip():
        return None
    try:
        category_id = int(raw)
    except ValueError as exc:
        raise ValueError("Некорректная категория") from exc
    if db.get(Category, category_id) is None:
        raise ValueError("Выбранная категория не существует")
    return category_id


def apply_item_form(
    item: Item,
    db: Session,
    title: str,
    category_id: str,
    price: str,
    quantity: str,
    url: str,
    priority: str,
    notes: str | None = None,
) -> None:
    title = title.strip()
    if not title:
        raise ValueError("Укажите название товара")
    if len(title) > 200:
        raise ValueError("Название не должно превышать 200 символов")
    if priority not in PRIORITIES:
        raise ValueError("Некорректный приоритет")

    if notes is not None:
        notes = notes.strip()
        if len(notes) > 500:
            raise ValueError("Заметка не должна превышать 500 символов")
        item.notes = notes or None

    item.title = title
    item.category_id = parse_category(category_id, db)
    item.price = parse_optional_price(price)
    item.quantity = parse_quantity(quantity)
    item.url = parse_url(url)
    item.priority = priority


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "database": "connected"}


@app.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    category_id: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    items = db.scalars(
        select(Item)
        .options(selectinload(Item.category))
        .order_by(Item.is_completed, Item.created_at.desc())
    ).all()
    categories = db.scalars(select(Category).order_by(Category.name)).all()
    selected_category_id = category_id if any(category.id == category_id for category in categories) else 0
    total_count = len(items)
    completed_count = sum(1 for item in items if item.is_completed)
    planned_sum = sum(
        (item.price or Decimal("0")) * item.quantity
        for item in items
        if not item.is_completed
    )
    if selected_category_id:
        items = [item for item in items if item.category_id == selected_category_id]

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "items": items,
            "categories": categories,
            "selected_category_id": selected_category_id,
            "priorities": PRIORITIES,
            "total_count": total_count,
            "completed_count": completed_count,
            "planned_sum": planned_sum,
        },
    )


@app.post("/items")
def create_item(
    title: str = Form(...),
    category_id: str = Form(""),
    price: str = Form(""),
    quantity: str = Form("1"),
    url: str = Form(""),
    priority: str = Form("medium"),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
):
    item = Item()
    try:
        apply_item_form(item, db, title, category_id, price, quantity, url, priority, notes)
    except ValueError as exc:
        return go("/", error=str(exc))
    db.add(item)
    db.commit()
    return go("/", message="Товар добавлен")


@app.get("/items/{item_id}/edit", response_class=HTMLResponse)
def edit_item_page(item_id: int, request: Request, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    categories = db.scalars(select(Category).order_by(Category.name)).all()
    return templates.TemplateResponse(
        request,
        "edit.html",
        {"item": item, "categories": categories, "priorities": PRIORITIES},
    )


@app.post("/items/{item_id}/edit")
def update_item(
    item_id: int,
    title: str = Form(...),
    category_id: str = Form(""),
    price: str = Form(""),
    quantity: str = Form("1"),
    url: str = Form(""),
    priority: str = Form("medium"),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    try:
        apply_item_form(item, db, title, category_id, price, quantity, url, priority, notes)
    except ValueError as exc:
        return go(f"/items/{item_id}/edit", error=str(exc))
    db.commit()
    return go("/", message="Изменения сохранены")


@app.post("/items/{item_id}/toggle")
def toggle_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    item.is_completed = not item.is_completed
    db.commit()
    return go("/", message="Статус обновлён")


@app.post("/items/{item_id}/delete")
def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    db.delete(item)
    db.commit()
    return go("/", message="Товар удалён")


@app.get("/categories", response_class=HTMLResponse)
def categories_page(request: Request, db: Session = Depends(get_db)):
    categories = db.execute(
        select(Category, func.count(Item.id))
        .outerjoin(Item)
        .group_by(Category.id)
        .order_by(Category.name)
    ).all()
    return templates.TemplateResponse(
        request,
        "categories.html",
        {"categories_with_counts": categories},
    )


@app.post("/categories")
def create_category(name: str = Form(...), db: Session = Depends(get_db)):
    name = name.strip()
    if not name:
        return go("/categories", error="Укажите название категории")
    if len(name) > 80:
        return go("/categories", error="Название не должно превышать 80 символов")
    db.add(Category(name=name))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return go("/categories", error="Такая категория уже существует")
    return go("/categories", message="Категория добавлена")


@app.post("/categories/{category_id}/delete")
def delete_category(category_id: int, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Категория не найдена")
    db.delete(category)
    db.commit()
    return go("/categories", message="Категория удалена; товары сохранены без категории")

