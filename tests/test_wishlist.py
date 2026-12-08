from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine
from app.main import app, get_db
from app.models import Category, Item


@pytest.fixture
def db():
    if engine.dialect.name != "postgresql" or engine.url.database != "wishlist_test":
        pytest.fail("Use the isolated PostgreSQL database created by ci/run-tests.sh")
    with engine.connect() as connection, connection.begin() as transaction:
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app, follow_redirects=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db)


def new_category(client, db, name):
    assert client.post("/categories", data={"name": name}).status_code == 303
    return db.scalars(select(Category).where(Category.name == name)).one().id


def new_item(client, db, title, **fields):
    response = client.post("/items", data={"title": title, **fields})
    assert response.status_code == 303
    return db.scalars(select(Item).where(Item.title == title)).one().id


def test_health_and_migration(client, db):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
    actual = MigrationContext.configure(db.connection()).get_current_heads()
    expected = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    assert actual and set(actual) == set(expected)


def test_create_and_display_item(client, db):
    category_id = new_category(client, db, "Книги")
    item_id = new_item(
        client, db, "Атлас неба", category_id=str(category_id), price="12,50",
        quantity="2", url="https://example.org/atlas", priority="high",
    )
    item = db.get(Item, item_id)
    assert item.category_id == category_id
    assert (item.price, item.quantity) == (Decimal("12.50"), 2)
    assert item.url == "https://example.org/atlas"
    assert item.priority == "high"
    assert item.created_at is not None
    content = client.get("/").text
    for expected in ("Атлас неба", "Книги", "12.50", "2 шт.", "https://example.org/atlas", "Высокий"):
        assert expected in content


def test_edit_item(client, db):
    category_id = new_category(client, db, "Канцелярия")
    item_id = new_item(client, db, "Черновик")
    assert "Черновик" in client.get(f"/items/{item_id}/edit").text
    response = client.post(
        f"/items/{item_id}/edit",
        data={"title": "Блокнот", "category_id": str(category_id), "price": "95.50",
              "quantity": "3", "url": "https://example.org/notebook", "priority": "low"},
    )
    assert response.status_code == 303
    item = db.get(Item, item_id)
    assert (item.title, item.category_id, item.price, item.quantity) == (
        "Блокнот", category_id, Decimal("95.50"), 3,
    )
    assert (item.url, item.priority) == ("https://example.org/notebook", "low")
    content = client.get("/").text
    assert "Блокнот" in content and "Черновик" not in content


def test_toggle_purchased_status(client, db):
    item_id = new_item(client, db, "Батарейки")
    assert db.get(Item, item_id).is_completed is False
    for expected in (True, False):
        assert client.post(f"/items/{item_id}/toggle").status_code == 303
        assert db.get(Item, item_id).is_completed is expected


def test_delete_item(client, db):
    item_id = new_item(client, db, "Календарь")
    assert client.post(f"/items/{item_id}/delete").status_code == 303
    assert db.get(Item, item_id) is None
    assert "Календарь" not in client.get("/").text


def test_category_management(client, db):
    category_id = new_category(client, db, "Хобби")
    item_id = new_item(client, db, "Набор красок", category_id=str(category_id))
    assert "Хобби" in client.get("/categories").text
    duplicate = client.post("/categories", data={"name": "Хобби"})
    assert duplicate.status_code == 303
    assert "error" in parse_qs(urlsplit(duplicate.headers["location"]).query)
    assert client.post(f"/categories/{category_id}/delete").status_code == 303
    assert db.get(Category, category_id) is None
    db.expire_all()
    assert db.get(Item, item_id).category_id is None


def test_filter_by_category(client, db):
    books = new_category(client, db, "Книги")
    equipment = new_category(client, db, "Техника")
    empty = new_category(client, db, "Путешествия")
    new_item(client, db, "Атлас мира", category_id=str(books))
    new_item(client, db, "Механическая клавиатура", category_id=str(equipment))
    content = client.get("/", params={"category_id": books}).text
    assert "Атлас мира" in content
    assert "Механическая клавиатура" not in content
    assert "В этой категории пока нет товаров" in client.get(
        "/", params={"category_id": empty}
    ).text
    all_items = client.get("/").text
    assert "Атлас мира" in all_items and "Механическая клавиатура" in all_items


@pytest.mark.parametrize(
    ("field", "value"), [("price", "-5"), ("quantity", "0"), ("url", "ftp://example.org")],
)
def test_invalid_form_does_not_create_item(client, db, field, value):
    response = client.post("/items", data={"title": "Некорректная запись", field: value})
    assert response.status_code == 303
    assert "error" in parse_qs(urlsplit(response.headers["location"]).query)
    assert db.scalars(select(Item).where(Item.title == "Некорректная запись")).first() is None


def test_item_note_is_saved_edited_and_cleared(client, db):
    item_id = new_item(client, db, "Настольная лампа", notes="  Проверить размер  ")
    assert db.get(Item, item_id).notes == "Проверить размер"
    assert "Проверить размер" in client.get("/").text
    response = client.post(
        f"/items/{item_id}/edit", data={"title": "Настольная лампа", "notes": "Тёплый свет"}
    )
    assert response.status_code == 303
    assert db.get(Item, item_id).notes == "Тёплый свет"
    response = client.post(
        f"/items/{item_id}/edit", data={"title": "Настольная лампа", "notes": ""}
    )
    assert response.status_code == 303
    assert db.get(Item, item_id).notes is None


def test_reject_note_over_500_characters(client, db):
    response = client.post("/items", data={"title": "Длинная заметка", "notes": "я" * 501})
    assert response.status_code == 303
    assert "error" in parse_qs(urlsplit(response.headers["location"]).query)
    assert db.scalars(select(Item).where(Item.title == "Длинная заметка")).first() is None
