import io
import re
from pathlib import Path
import tempfile

import pytest
from PIL import Image

from app import app, db, Dormitory, Listing, SupportRequest


TEST_DB_PATH = Path(tempfile.gettempdir()) / "pososedstvu-tests.sqlite"


@pytest.fixture()
def client(tmp_path):
    upload_path = tmp_path / "uploads"
    upload_path.mkdir()
    app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret-key",
        UPLOAD_FOLDER=str(upload_path),
    )
    if not app.config.get("_test_database_configured"):
        app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{TEST_DB_PATH}"
        app.config["_test_database_configured"] = True
    with app.app_context():
        db.drop_all()
        db.create_all()
        d1 = Dormitory(code="test-1", name="Общежитие №1", university="МАИ", address="ул. Тестовая, д. 1")
        d2 = Dormitory(code="test-2", name="Общежитие №2", university="МАИ", address="ул. Тестовая, д. 2")
        db.session.add_all([d1, d2])
        db.session.commit()
        app.config["DATABASE_INITIALIZED"] = True
    yield app.test_client()
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def choose_dorm(client, dorm_id=1):
    return client.post("/choose-dorm", data={"dormitory_id": str(dorm_id)}, follow_redirects=True)


def make_png():
    image = Image.new("RGB", (40, 40), "yellow")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    stream.seek(0)
    return stream


def test_first_visit_asks_for_dormitory(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/choose-dorm" in response.headers["Location"]


def test_board_is_scoped_to_selected_dormitory(client):
    choose_dorm(client, 1)
    with app.app_context():
        dorm2 = Dormitory.query.filter_by(id=2).first()
        db.session.add(Listing(
            dormitory_id=dorm2.id, title="Вещь из другого корпуса", category="Инструменты",
            description="Не должна показываться", owner_name="Тест", contacts="@test",
            is_free=True, edit_token_hash="not-a-real-token",
        ))
        db.session.commit()
    response = client.get("/")
    assert response.status_code == 200
    assert "Вещь из другого корпуса" not in response.get_data(as_text=True)


def test_create_listing_and_edit_with_private_token(client):
    choose_dorm(client, 1)
    response = client.post("/listing/new", data={
        "title": "Дрель для теста",
        "category": "Инструменты",
        "description": "Рабочая дрель, почти новая.",
        "owner_name": "Студент",
        "contacts": "Telegram @test_user",
        "room_number": "412",
        "price_amount": "250",
        "price_unit": "day",
        "deposit_amount": "0",
        "photo": (make_png(), "drill.png"),
    }, content_type="multipart/form-data", follow_redirects=True)
    text = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Объявление опубликовано" in text
    token_match = re.search(r'<code id="created-token">([^<]+)</code>', text)
    assert token_match
    token = token_match.group(1)
    with app.app_context():
        item = Listing.query.filter_by(title="Дрель для теста").first()
        assert item is not None
        item_id = item.id
    api = client.get(f"/api/listing/{item_id}", headers={"X-Edit-Token": token})
    assert api.status_code == 200
    assert api.get_json()["item"]["title"] == "Дрель для теста"

    updated = client.post(f"/api/listing/{item_id}/update", data={
        "title": "Дрель после обновления",
        "category": "Инструменты",
        "description": "Добавил подробности и уточнил состояние.",
        "owner_name": "Студент",
        "contacts": "Telegram @new_test_user",
        "room_number": "413",
        "price_amount": "300",
        "price_unit": "day",
        "deposit_amount": "0",
    }, headers={"X-Edit-Token": token})
    assert updated.status_code == 200
    assert updated.get_json()["item"]["title"] == "Дрель после обновления"
    denied = client.get(f"/api/listing/{item_id}", headers={"X-Edit-Token": "wrong-token"})
    assert denied.status_code == 403


def test_support_request_is_saved(client):
    response = client.post("/support", data={
        "name": "Тест", "contact": "@test", "topic": "Вопрос",
        "message": "Проверка формы поддержки",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        assert SupportRequest.query.count() == 1


def test_listing_can_be_deleted_with_owner_token(client):
    choose_dorm(client, 1)
    response = client.post("/listing/new", data={
        "title": "Удаляемая дрель",
        "category": "Инструменты",
        "description": "Тестовое объявление.",
        "owner_name": "Студент",
        "contacts": "@test_user",
        "price_amount": "100",
        "price_unit": "day",
        "photo": (make_png(), "drill.png"),
    }, content_type="multipart/form-data", follow_redirects=True)
    text = response.get_data(as_text=True)
    token_match = re.search(r'<code id="created-token">([^<]+)</code>', text)
    assert token_match
    token = token_match.group(1)
    with app.app_context():
        item = Listing.query.filter_by(title="Удаляемая дрель").first()
        assert item is not None
        item_id = item.id
        image_path = Path(app.config["UPLOAD_FOLDER"]) / item.image_filename
        assert image_path.exists()
    denied = client.post(f"/api/listing/{item_id}/delete", headers={"X-Edit-Token": "wrong-token"})
    assert denied.status_code == 403
    deleted = client.post(f"/api/listing/{item_id}/delete", headers={"X-Edit-Token": token})
    assert deleted.status_code == 200
    assert deleted.get_json()["ok"] is True
    with app.app_context():
        assert db.session.get(Listing, item_id) is None
        assert not image_path.exists()
